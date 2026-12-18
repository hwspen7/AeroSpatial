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
