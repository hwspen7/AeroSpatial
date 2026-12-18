"""Publication controls fail closed without changing release state."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location('publish_sdk',ROOT/'Scripts/Validation/publish-sdk-release.py')


class SDKPublicationTests(unittest.TestCase):
    def setUp(self):
        self.gate=importlib.util.module_from_spec(SPEC)
        SPEC.loader.exec_module(self.gate)

    def test_untrusted_repository_wrong_branch_and_multi_commit_requests_fail(self):
        good=dict(GITHUB_REPOSITORY='hwspen7/AeroSpatial',GITHUB_EVENT_NAME='push',
                  GITHUB_REF='refs/heads/refactor/organized-source-layout',GITHUB_SHA='a'*40)
        for replacement in (dict(GITHUB_REPOSITORY='fork/AeroSpatial'),
                            dict(GITHUB_EVENT_NAME='pull_request'),dict(GITHUB_REF='refs/heads/main')):
            with self.assertRaisesRegex(ValueError,'untrusted'):
                self.gate.trigger(dict(good,**replacement),{'before':'b'*40,'after':'a'*40,'forced':False})
        with self.assertRaisesRegex(ValueError,'exact predecessor'):
            self.gate.trigger(good,{'before':'c'*40,'after':'a'*40,'forced':False},parent='b'*40)

    def test_failed_wrong_workflow_or_wrong_revision_reject_api_transport_data(self):
        base=dict(status='completed',conclusion='success',head_sha='a'*40,
                  path='.github/workflows/core-tests.yml',event='pull_request',
                  repository={'full_name':'hwspen7/AeroSpatial'},
                  head_repository={'full_name':'hwspen7/AeroSpatial'})
        self.gate.check_run(base,'core-tests.yml','a'*40)
        for replacement in (dict(conclusion='cancelled'),dict(head_sha='b'*40),
                            dict(path='.github/workflows/something-else.yml'),
                            dict(head_repository={'full_name':'attacker/AeroSpatial'})):
            with self.assertRaisesRegex(ValueError,'workflow'):
                self.gate.check_run(dict(base,**replacement),'core-tests.yml','a'*40)

    def test_dedup_and_incomplete_job_sets_reject(self):
        wanted=[('simulator',('actual tests',))]
        good=dict(name='simulator',status='completed',conclusion='success',
                  steps=[{'name':'actual tests','status':'completed','conclusion':'success'}])
        self.gate.require_jobs({'total_count':1,'jobs':[good]},wanted)
        for bad in (dict(total_count=2,jobs=[good,good]),dict(total_count=0,jobs=[]),
                    dict(total_count=1,jobs=[dict(good,steps=[dict(good['steps'][0],conclusion='skipped')])])):
            with self.assertRaisesRegex(ValueError,'job|step'):
                self.gate.require_jobs(bad,wanted)

    def test_existing_draft_stops_before_any_write(self):
        class ExistingDraft:
            def call(self,path,method='GET',**_):
                if method!='GET' or not path.startswith('/releases?'):
                    raise AssertionError('publisher proceeded past draft collision')
                return [{'tag_name':'candidate','draft':True}]
        with self.assertRaisesRegex(ValueError,'existing SDK release or draft'):
            self.gate.require_unclaimed(ExistingDraft(),{'old':'history','new':'candidate'})

    def test_read_only_api_never_accepts_a_mutation(self):
        api=self.gate.GitHub('unit-token-never-sent')
        with self.assertRaisesRegex(ValueError,'unexpected publication write'):
            api.call('/releases','POST',{'draft':True})

    def test_nonmatching_manifest_predecessor_is_rejected(self):
        data=dict(schema='aerospatial.sdk-publication-request/1',candidate='a'*40,prerelease=True)
        with self.assertRaisesRegex(ValueError,'predecessor'):
            self.gate.load_request(data,'b'*40)

    def test_draft_prerelease_request_does_not_change_formal_default_or_allow_formal_draft(self):
        self.assertEqual(self.gate.publication_path({'prerelease':False}),'references')
        self.assertEqual(self.gate.publication_path({'publication_path':'draft-prerelease','prerelease':True}),
                         'draft-prerelease')
        with self.assertRaisesRegex(ValueError,'prerelease'):
            self.gate.publication_path({'publication_path':'draft-prerelease','prerelease':False})

    def test_error_records_response_without_authentication_secrets(self):
        import io
        from urllib.error import HTTPError
        from email.message import Message
        secret='unit-gate-secret'
        headers=Message();headers['X-Accepted-GitHub-Permissions']='contents=write, workflows=write'
        headers['X-GitHub-Request-Id']='AB12:340E'
        error=HTTPError('https://api.github.com/redacted',403,'Forbidden',headers,
                        io.BytesIO(('{"message":"Resource not accessible by integration",'
                                    '"errors":[{"message":"Ignore '+secret+'"}]}').encode()))
        info=self.gate.http_diagnostic(error,'POST','/releases',secret)
        self.assertEqual(info['http_status'],403)
        self.assertEqual(info['body']['message'],'Resource not accessible by integration')
        self.assertIn('workflows=write',info['accepted_permissions'])
        self.assertEqual(info['request_id'],'AB12:340E')
        self.assertNotIn(secret,str(info))

    def test_draft_path_rejects_existing_unrelated_tag_and_foreign_draft(self):
        req=dict(prerelease=True,publication_path='draft-prerelease',candidate='b'*40,
                 tags={'old':'legacy','new':'candidate'})
        class Collision:
            def __init__(self,other): self.other=other
            def call(self,path,method='GET',**kwargs):
                if method!='GET': raise AssertionError('offline collision discovered after a write')
                if path.startswith('/git/ref/tags/'):
                    if self.other=='tag':
                        return dict(ref='refs/tags/legacy',object=dict(type='commit',sha='a'*40))
                    return None
                if path.startswith('/releases?'):
                    return [] if self.other=='tag' else [dict(id=9,tag_name='legacy',draft=True,prerelease=True,
                            target_commitish=self.old,body='request not accepted')]
                raise AssertionError(path)
        for other in ('tag','draft'):
            api=Collision(other);api.old=self.gate.OLD_REVISION
            with self.assertRaisesRegex(ValueError,'exact|unrelated'):
                self.gate.prerelease_state(api,req)

    def test_alternate_recovers_only_the_remaining_exact_draft(self):
        from tempfile import TemporaryDirectory
        request=dict(candidate='b'*40,prerelease=True,publication_path='draft-prerelease',
                     tags=dict(old='legacy',new='candidate'))
        gate=self.gate
        with TemporaryDirectory() as tmp:
            roles={role:[Path(tmp)/(role+'.asset')] for role in ('old','new')}
            for files in roles.values():
                files[0].write_bytes(b'pinned-binary')
            releases={tag:dict(id=index+1,tag_name=tag,draft=role=='new',prerelease=True,
                               target_commitish=gate._request_revision(request,role),
                               body=gate._draft_binding(request,role),published_at='signed-time')
                      for index,(role,tag) in enumerate(request['tags'].items())}
            class Transport:
                mutating=False
                writes=[]
                def call(self,path,method='GET',payload=None,**kwargs):
                    if method!='GET': self.writes.append((method,path))
                    if path.startswith('/releases?'): return list(releases.values())
                    if path.startswith('/git/ref/tags/'):
                        tag=path.split('/')[-1]; rec=releases[tag]
                        return None if rec['draft'] else dict(ref=f'refs/tags/{tag}',
                            object=dict(type='commit',sha=rec['target_commitish']))
                    if '/assets?' in path:
                        role='old' if '/1/' in path else 'new'; dest=roles[role][0]
                        return [dict(name=dest.name,state='uploaded',size=dest.stat().st_size,digest='sha256:'+gate.digest(dest))]
                    if (method,path)==('PATCH','/releases/2'):
                        item=releases['candidate']; item['draft']=False
                        return item
                    raise AssertionError((method,path))
            transport=Transport()
            gate.publish_draft_prereleases(transport,request,roles)
            self.assertEqual(transport.writes,[('PATCH','/releases/2')])

    def test_resume_reads_request_blob_from_ancestry_without_running_its_tree(self):
        import json
        import os
        import subprocess
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as work:
            root=Path(work)
            env=dict(os.environ,GIT_AUTHOR_NAME='Test',GIT_AUTHOR_EMAIL='test@example.com',
                     GIT_COMMITTER_NAME='Test',GIT_COMMITTER_EMAIL='test@example.com')
            def git(*args):
                return subprocess.check_output(('git',*args),text=True,cwd=root,env=env,stderr=subprocess.PIPE).strip()
            git('init')
            (root/'script.py').write_text('trusted source baseline')
            git('add','script.py');git('commit','-m','initial')
            source=git('rev-parse','HEAD')
            request=dict(schema='aerospatial.sdk-publication-request/1',candidate=source,prerelease=True,
                runs=dict(foundation=1,simulator=2,dji=3,packaging=4),tags=dict(old='legacy',new='current'),
                platforms={runner:dict(artifact_id=i+1,zip_sha256='a'*64,architecture='x86_64',
                    **{role:{key:'b'*64 for key in ('manifest_sha256','archive_sha256','library_sha256')}
                       for role in ('old','new')}) for i,runner in enumerate(self.gate.RUNNERS)})
            manifest=root/self.gate.REQUEST_FILE
            manifest.parent.mkdir()
            manifest.write_text(json.dumps(request))
            git('add',self.gate.REQUEST_FILE);git('commit','-m','exact request')
            request_sha=git('rev-parse','HEAD')
            (root/'script.py').write_text('new trusted canonical source')
            git('add','script.py');git('commit','-m','canonical implementation')
            head=git('rev-parse','HEAD')
            metadata=dict(GITHUB_REPOSITORY=self.gate.REPO,GITHUB_REF=self.gate.BRANCH,
                          GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_SHA=head,SDK_VERIFY_REQUEST=request_sha)
            self.assertEqual(self.gate.public_request(metadata,head,git),(request_sha,source,request))
            self.assertEqual((root/'script.py').read_text(),'new trusted canonical source')
            self.assertEqual(git('rev-parse','HEAD'),head)
            with self.assertRaisesRegex(ValueError,'reviewed manifest'):
                self.gate.public_request(dict(metadata,SDK_VERIFY_REQUEST=head),head,git)
            with self.assertRaisesRegex(ValueError,'SHA'):
                self.gate.public_request(dict(metadata,SDK_VERIFY_REQUEST='--help'),head,git)
            git('checkout','--detach',source)
            (root/'outside.txt').write_text('parallel branch')
            git('add','outside.txt');git('commit','-m','untrusted sibling')
            outside=git('rev-parse','HEAD')
            git('checkout','--detach',head)
            with self.assertRaisesRegex(ValueError,'outside canonical'):
                self.gate.public_request(dict(metadata,SDK_VERIFY_REQUEST=outside),head,git)
