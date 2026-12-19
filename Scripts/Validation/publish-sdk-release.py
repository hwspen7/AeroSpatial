#!/usr/bin/env python3
"""Preflight or execute an exact, deliberately requested SDK release on GitHub."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

REPO='hwspen7/AeroSpatial'
BRANCH='refs/heads/refactor/organized-source-layout'
REQUEST_FILE='.github/sdk-publication-request.json'
OLD_REVISION='a0929f934da5e2a516437254f87556d68eeb62e2'
SHA=re.compile(r'[0-9a-f]{40}')
DIGEST=re.compile(r'[0-9a-f]{64}')
RUNNERS={'ubuntu-22.04':'Linux','windows-latest':'Windows','macos-latest':'Darwin'}
GATES={'foundation':'core-tests.yml','simulator':'ios-manual.yml','dji':'dji-sdk-compile.yml',
       'packaging':'sdk-release-assets.yml'}
LIMIT=512*1024**2
JSON_LIMIT=2*1024**2


def require(condition,message):
    if not condition:
        raise ValueError(message)


def trigger(env,event,parent=None):
    require(env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')==BRANCH
            and env.get('GITHUB_EVENT_NAME')=='push','untrusted SDK release trigger')
    require(event.get('after')==env.get('GITHUB_SHA') and event.get('forced') is False
            and SHA.fullmatch(event.get('before','')) and SHA.fullmatch(event.get('after','')),
            'invalid SDK release push')
    if parent is not None:
        require(event['before']==parent,'release request must be one commit on the exact predecessor')


def publication_path(doc):
    mode=doc.get('publication_path','references')
    require(mode in ('references','draft-prerelease'),'unrecognized SDK publication path')
    require(mode!='draft-prerelease' or doc.get('prerelease') is True,
            'draft publication path requires prerelease visibility')
    return mode


def load_request(doc,previous):
    require(isinstance(doc,dict) and doc.get('schema')=='aerospatial.sdk-publication-request/1'
            and doc.get('candidate')==previous and SHA.fullmatch(previous)
            and type(doc.get('prerelease')) is bool,'invalid publication request or predecessor')
    publication_path(doc)
    require(isinstance(doc.get('runs'),dict) and set(doc['runs'])==set(GATES)
            and all(type(x) is int and 0<x<2**63 for x in doc['runs'].values())
            and len(set(doc['runs'].values()))==4,'invalid required workflow runs')
    require(isinstance(doc.get('tags'),dict) and set(doc['tags'])=={'old','new'},'invalid release tags')
    tags=doc['tags']
    require(all(isinstance(tag,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',tag)
                and '..' not in tag and not tag.endswith(('.', '.lock')) for tag in tags.values())
            and tags['old']!=tags['new'],'invalid release tags')
    require(isinstance(doc.get('platforms'),dict) and set(doc['platforms'])==set(RUNNERS),
            'invalid release platform matrix')
    for platform,info in doc['platforms'].items():
        require(isinstance(info,dict) and type(info.get('artifact_id')) is int
                and 0<info['artifact_id']<2**63 and DIGEST.fullmatch(info.get('zip_sha256',''))
                and info.get('architecture') in ('x86_64','arm64'),'invalid expected workflow artifact')
        for role in ('old','new'):
            pin=info.get(role)
            require(isinstance(pin,dict) and set(pin)=={'manifest_sha256','archive_sha256','library_sha256'}
                    and all(isinstance(x,str) and DIGEST.fullmatch(x) for x in pin.values()),
                    'invalid platform manifest, archive or library pin')
    require(len({p['artifact_id'] for p in doc['platforms'].values()})==3,'duplicate workflow artifact ID')
    return doc


def check_run(run,workflow,candidate):
    require(run.get('status')=='completed' and run.get('conclusion')=='success'
            and run.get('head_sha')==candidate and run.get('event')=='pull_request'
            and run.get('repository',{}).get('full_name')==REPO
            and run.get('head_repository',{}).get('full_name')==REPO
            and run.get('path','').split('@',1)[0]==f'.github/workflows/{workflow}',
            'required workflow status, source revision, origin or path is invalid')


def require_jobs(payload,wanted=None,minimum=1):
    jobs=payload.get('jobs',[])
    require(len(jobs)==payload.get('total_count') and minimum<=len(jobs)<=100
            and len({job.get('name') for job in jobs})==len(jobs)
            and all(job.get('status')=='completed' and job.get('conclusion')=='success' for job in jobs),
            'required job listing is incomplete, duplicated or unsuccessful')
    by_name={job['name']:job for job in jobs}
    for name,steps in (wanted or []):
        require(name in by_name,f'required job missing: {name}')
        for step in steps:
            matches=[x for x in by_name[name].get('steps',[]) if x.get('name')==step]
            require(len(matches)==1 and matches[0].get('conclusion')=='success'
                    and matches[0].get('status')=='completed',f'required job step did not run successfully: {step}')


class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        from urllib.parse import urlsplit
        target=urlsplit(newurl)
        allowed={'api.github.com','objects.githubusercontent.com',
                 'release-assets.githubusercontent.com','results-receiver.actions.githubusercontent.com'}
        hostname=target.hostname or ''
        storage=re.fullmatch(r'productionresultssa[0-9]{1,3}\.blob\.core\.windows\.net',hostname)
        require(req.get_method()=='GET' and target.scheme=='https' and target.port in (None,443)
                and (hostname in allowed or storage) and not target.username and not target.password,
                'unexpected GitHub API redirect')
        redirected=super().redirect_request(req,fp,code,msg,headers,newurl)
        if target.hostname!='api.github.com':
            redirected.remove_header('Authorization')
        return redirected


class GitHubDenied(ValueError):
    def __init__(self,diagnostic):
        self.diagnostic=diagnostic
        super().__init__(json.dumps(diagnostic,sort_keys=True,ensure_ascii=True))


def http_diagnostic(error,method,path,token):
    def clean(value):
        if isinstance(value,str):
            if token:
                value=value.replace(token,'[redacted]')
            return re.sub(r'(?i)(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]+','[redacted]',value)[:1000]
        if isinstance(value,list):
            return [clean(x) for x in value[:10]]
        if isinstance(value,dict):
            return {k:clean(value[k]) for k in ('message','resource','field','code','errors','documentation_url','status') if k in value}
        return value if type(value) in (int,bool) else None

    data=error.read(16*1024+1)
    try:
        body=json.loads(data) if len(data)<=16*1024 else {'message':'API error body exceeded diagnostic limit'}
    except (ValueError,RecursionError):
        # Do not print HTML, arbitrary proxy content or unreviewed headers.
        body={'message':'API error body was not valid bounded JSON'}
    return dict(method=method,path=path.split('?',1)[0],http_status=error.code,body=clean(body),
                accepted_permissions=clean(error.headers.get('X-Accepted-GitHub-Permissions','')),
                request_id=clean(error.headers.get('X-GitHub-Request-Id','')),
                retry_after=clean(error.headers.get('Retry-After','')))


class GitHub:
    def __init__(self,token):
        require(bool(token),'GitHub Actions token is unavailable')
        self.token=token
        self.http=build_opener(Redirect())
        self.mutating=False

    def call(self,path,method='GET',payload=None,*,output=None,missing=False,raw=None):
        require(method=='GET' or self.mutating,'unexpected publication write in preflight')
        if raw is not None:
            url='https://uploads.github.com'+path
            data=raw.read_bytes()
            content_type='application/octet-stream'
        else:
            url=f'https://api.github.com/repos/{REPO}'+path
            data=None if payload is None else json.dumps(payload).encode()
            content_type='application/json'
        request=Request(url,data=data,method=method,headers={'Authorization':f'Bearer {self.token}',
                        'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28',
                        'User-Agent':'AeroSpatial-controlled-SDK-release','Content-Type':content_type})
        try:
            with self.http.open(request,timeout=60) as response:
                if output is None:
                    blob=response.read(JSON_LIMIT+1)
                    require(len(blob)<=JSON_LIMIT,'GitHub API metadata exceeds limit')
                    return json.loads(blob)
                with output.open('xb') as sink:
                    total=0
                    for chunk in iter(lambda:response.read(1024*1024),b''):
                        total+=len(chunk)
                        require(total<=LIMIT,'GitHub artifact exceeds size limit')
                        sink.write(chunk)
        except HTTPError as error:
            if missing and error.code==404:
                return None
            raise GitHubDenied(http_diagnostic(error,method,path,self.token)) from None


def digest(path):
    with path.open('rb') as stream:
        digest=hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024*1024),b''):
            digest.update(chunk)
        return digest.hexdigest()


def asset_names(system,architecture):
    key=f'sdk-{system.lower()}-{architecture}'
    return key+'.tar.gz',key+'.json'


def verify_workflows(api,request):
    candidate=request['candidate']
    jobs={
        'foundation': [('Local map editor and read-only export',('Exercise desktop and mobile map flows',))],
        'simulator': [('build-simulation',('Run application integration tests on an installed iPhone simulator',))],
        'dji': [('dji-sdk-ios',('Compile the DJI-linked application without signing',))],
        'packaging': [(f'SDK release assets on {runner}',('Build SDK assets and test the exact release bundles',
                          'Upload verified inputs or public download evidence')) for runner in RUNNERS],
    }
    for kind,run_id in request['runs'].items():
        run=api.call(f'/actions/runs/{run_id}')
        require(run.get('id')==run_id,'workflow run ID mismatch')
        check_run(run,GATES[kind],candidate)
        require_jobs(api.call(f'/actions/runs/{run_id}/jobs?per_page=100&filter=latest'),jobs[kind],
                     minimum=16 if kind=='foundation' else 1)


def verified_payloads(api,request,work):
    files={'old':[],'new':[]}
    library_paths={'Linux':'lib/libaerospatial_sdk.so','Darwin':'lib/libaerospatial_sdk.dylib',
                   'Windows':'bin/aerospatial_sdk.dll'}
    qualifier=Path(__file__).with_name('qualify-sdk-release.py')
    spec=importlib.util.spec_from_file_location('qualify_sdk_release',qualifier)
    verifier=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    for runner,system in RUNNERS.items():
        info=request['platforms'][runner]
        aid=info['artifact_id']
        expected_zip=info['zip_sha256']
        artifact=api.call(f'/actions/artifacts/{aid}')
        require(artifact.get('id')==aid and artifact.get('expired') is False
                and artifact.get('name')==f"sdk-release-evidence-{runner}-{request['candidate']}"
                and artifact.get('digest')==f'sha256:{expected_zip}'
                and artifact.get('workflow_run',{}).get('id')==request['runs']['packaging']
                and artifact.get('workflow_run',{}).get('head_sha')==request['candidate'],
                'workflow artifact provenance or digest disagrees with request')
        folder=work/runner
        folder.mkdir()
        blob=folder/'transport.zip'
        api.call(f'/actions/artifacts/{aid}/zip',output=blob)
        require(digest(blob)==expected_zip,'downloaded workflow artifact digest mismatch')
        archive_name,manifest_name=asset_names(system,info['architecture'])
        selected={f'{role}/{name}' for role in ('old','new') for name in (archive_name,manifest_name)}
        with zipfile.ZipFile(blob) as package:
            items=package.infolist()
            require(len(items)<=12 and len({i.filename for i in items})==len(items)
                    and sum(i.file_size for i in items)<=LIMIT and selected<={i.filename for i in items},
                    'workflow artifact files are incomplete, duplicated or too large')
            for name in selected:
                path=PurePosixPath(name)
                subject=folder.joinpath(*path.parts)
                subject.parent.mkdir(exist_ok=True)
                with package.open(name) as source,subject.open('xb') as destination:
                    for chunk in iter(lambda:source.read(1024*1024),b''):
                        destination.write(chunk)
        for role in ('old','new'):
            manifest,archive=folder/role/manifest_name,folder/role/archive_name
            pins=info[role]
            require(0<manifest.stat().st_size<=16*1024 and 0<archive.stat().st_size<=256*1024**2
                    and digest(manifest)==pins['manifest_sha256'] and digest(archive)==pins['archive_sha256'],
                    'requested manifest or archive digest mismatch')
            payload=json.loads(manifest.read_bytes())
            revision=OLD_REVISION if role=='old' else request['candidate']
            require(payload.get('schema')=='aerospatial.sdk-release-asset/1'
                    and payload.get('release_tag')==request['tags'][role] and payload.get('revision')==revision
                    and payload.get('abi_minor')==(4 if role=='old' else 6)
                    and payload.get('archive')==archive_name and payload.get('platform')==system
                    and payload.get('architecture')==info['architecture']
                    and all(payload.get(key)==pins[key] for key in ('archive_sha256','library_sha256')),
                    'release manifest identity differs from request')
            unpacked=folder/f'unpacked-{role}'
            verifier.extract(archive,unpacked)
            verifier.check_project_license(unpacked,revision,payload.get('project_license'))
            actual=(unpacked/library_paths[system]).resolve(strict=True)
            require(actual.is_relative_to(unpacked) and digest(actual)==pins['library_sha256'],
                    'SDK library digest mismatch before publication')
            files[role].extend((archive,manifest))
    return files


def diagnose_repository(api,request,*,requested_contents):
    """Record authenticated read-side permissions and rule evidence; no write probes."""
    from urllib.parse import quote

    def evidence(path,clean):
        try:
            return dict(http_status=200,result=clean(api.call(path)))
        except GitHubDenied as exc:
            return exc.diagnostic

    meta=evidence('',lambda x:{'default_branch':x['default_branch']})
    default=meta.get('result',{}).get('default_branch')
    settings=evidence('/actions/permissions/workflow',lambda x:{
        'default_workflow_permissions':x['default_workflow_permissions']})
    rules=evidence('/rulesets?targets=branch%2Ctag%2Cpush&includes_parents=true&per_page=100',
        lambda x:[{k:r.get(k) for k in ('id','name','target','enforcement','source_type')} for r in x])
    details=[]
    for row in rules.get('result',[]):
        if row['target']=='tag' and type(row['id']) is int:
            detail=evidence(f"/rulesets/{row['id']}",lambda x:{
                'name':x.get('name'),'conditions':x.get('conditions',{}).get('ref_name'),
                'rule_types':[r.get('type') for r in x.get('rules',[])]})
            details.append(detail)
    branches={}
    for branch in sorted({BRANCH.removeprefix('refs/heads/'), default}-{None}):
        branches[branch]=evidence('/branches/'+quote(branch,safe='')+'/protection',
            lambda x:{key:bool(value) for key,value in x.items() if key!='url'})
    workflow_changes={}
    if default:
        for role,revision in (('old',OLD_REVISION),('new',request['candidate'])):
            # Exact Git trees, not the first page of compare commit changes.
            def only_workflows(items):
                require(isinstance(items,list) and len(items)<1000,'unbounded GitHub workflow listing')
                return {x['name']:x['sha'] for x in items if x.get('type')=='file'}
            left=evidence('/contents/.github/workflows?ref='+quote(default,safe=''),only_workflows)
            right=evidence('/contents/.github/workflows?ref='+revision,only_workflows)
            if left['http_status']==right['http_status']==200:
                workflow_changes[role]=sorted(k for k in set(left['result'])|set(right['result'])
                                             if left['result'].get(k)!=right['result'].get(k))
            else:
                workflow_changes[role]={'default':left,'target':right}
    return dict(repository=meta,workflow_permission_defaults=settings,
                requested_job_contents=requested_contents,rulesets=rules,tag_ruleset_details=details,
                branch_protection=branches,workflow_tree_differences=workflow_changes)


def require_unclaimed(api,tags):
    # A draft can be invisible to a by-tag lookup. Check release listings as
    # well, in a bounded walk. The publishing job repeats this with its token
    # before reserving either ref.
    for page in range(1,11):
        releases=api.call(f'/releases?per_page=100&page={page}')
        require(isinstance(releases,list) and len(releases)<=100,'invalid GitHub release listing')
        require(not any(x.get('tag_name') in tags.values() for x in releases),
                'refusing to replace an existing SDK release or draft')
        if len(releases)<100:
            break
    else:
        raise ValueError('GitHub release listing exceeds reviewed search limit')
    for tag in tags.values():
        require(api.call(f'/git/ref/tags/{tag}',missing=True) is None
                and api.call(f'/releases/tags/{tag}',missing=True) is None,
                'refusing to replace an existing SDK tag or release')


def publish(api,request,payloads):
    from urllib.parse import urlencode
    api.mutating=True
    drafts={}
    # Reserve both exact refs with create-only operations. Do not delete or
    # overwrite anything if GitHub reports an existing object or a later error.
    for role,tag in request['tags'].items():
        revision=OLD_REVISION if role=='old' else request['candidate']
        created=api.call('/git/refs','POST',dict(ref=f'refs/tags/{tag}',sha=revision))
        require(created.get('ref')==f'refs/tags/{tag}' and created.get('object',{}).get('sha')==revision,
                'GitHub did not create the exact pinned SDK tag')
    for role,tag in request['tags'].items():
        revision=OLD_REVISION if role=='old' else request['candidate']
        release=api.call('/releases','POST',dict(tag_name=tag,target_commitish=revision,name=tag,
            body='Native SDK with independently digest-pinned downloadable assets.',
            draft=True,prerelease=request['prerelease'],make_latest='false'))
        release_id=release.get('id')
        require(type(release_id) is int and release.get('draft') is True and release.get('tag_name')==tag,
                'GitHub did not create the exact SDK draft')
        drafts[role]=release_id
        for path in payloads[role]:
            asset=api.call(f'/repos/{REPO}/releases/{release_id}/assets?'+urlencode({'name':path.name}),
                           'POST',raw=path)
            require(asset.get('name')==path.name and asset.get('state')=='uploaded'
                    and asset.get('size')==path.stat().st_size and asset.get('digest')=='sha256:'+digest(path),
                    'uploaded release asset differs from checked payload')
    for role,release_id in drafts.items():
        release=api.call(f'/releases/{release_id}','PATCH',dict(draft=False,
                         prerelease=request['prerelease'],make_latest='false'))
        require(release.get('draft') is False and release.get('published_at')
                and release.get('tag_name')==request['tags'][role]
                and release.get('prerelease') is request['prerelease'],
                'GitHub did not confirm requested publication state')


def _request_revision(request,role):
    return OLD_REVISION if role=='old' else request['candidate']


def _draft_binding(request,role):
    pin=hashlib.sha256(json.dumps(request,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return f'Native SDK prerelease with verified binary inputs.\n\nRequest SHA-256: {pin}; role: {role}.'


def _exact_commit_ref(ref,tag,revision):
    return (ref is not None and ref.get('ref')==f'refs/tags/{tag}'
            and ref.get('object',{}).get('type')=='commit' and ref.get('object',{}).get('sha')==revision)


def _bound_prerelease(release,request,role):
    return (isinstance(release,dict) and type(release.get('id')) is int and release['id']>0
            and release.get('tag_name')==request['tags'][role] and release.get('prerelease') is True
            and type(release.get('draft')) is bool and release.get('body')==_draft_binding(request,role)
            and release.get('target_commitish')==_request_revision(request,role))


def prerelease_state(api,request):
    wanted=request['tags']
    releases={}
    for number in range(1,11):
        page=api.call(f'/releases?per_page=100&page={number}')
        require(isinstance(page,list) and len(page)<=100,'invalid GitHub release listing')
        for item in page:
            key=item.get('tag_name')
            if key in wanted.values():
                require(key not in releases,'existing SDK release or draft is duplicated')
                releases[key]=item
        if len(page)<100:
            break
    else:
        raise ValueError('GitHub release listing exceeds reviewed search limit')
    result={}
    for role,tag in wanted.items():
        ref=api.call(f'/git/ref/tags/{tag}',missing=True)
        release=releases.get(tag)
        if ref is not None:
            require(_exact_commit_ref(ref,tag,_request_revision(request,role)),
                    'existing prerelease tag does not point to exact requested revision')
        if release is not None:
            require(_bound_prerelease(release,request,role),'refusing to replace an unrelated tag release or draft')
            require(release['draft'] or ref is not None,'public prerelease lost its exact Git tag')
        else:
            require(ref is None,'refusing to claim an unrelated existing Git ref')
        result[role]=release
    return result


def _check_asset(asset,path):
    return (asset.get('name')==path.name and asset.get('state')=='uploaded'
            and asset.get('size')==path.stat().st_size and asset.get('digest')=='sha256:'+digest(path))


def publish_draft_prereleases(api,request,payloads):
    """Use normal Releases API and its permission/rule gates, without alternate credentials."""
    from urllib.parse import urlencode

    require(publication_path(request)=='draft-prerelease','request is not an authorized draft prerelease')
    prior=prerelease_state(api,request)
    api.mutating=True
    for role,tag in request['tags'].items():
        release=prior[role]
        if release is None:
            release=api.call('/releases','POST',dict(tag_name=tag,target_commitish=_request_revision(request,role),
                name=tag,body=_draft_binding(request,role),draft=True,prerelease=True,make_latest='false'))
            require(_bound_prerelease(release,request,role) and release['draft'],
                    'GitHub did not create the exact bound prerelease draft')
        rid=release['id']
        received={}
        assets=api.call(f'/releases/{rid}/assets?per_page=100')
        expected={p.name:p for p in payloads[role]}
        require(isinstance(assets,list) and len(assets)<=len(expected),'unexpected prerelease assets')
        for asset in assets:
            name=asset.get('name')
            require(name in expected and name not in received and _check_asset(asset,expected[name]),
                    'existing prerelease asset differs from exact packaged input')
            received[name]=asset
        if not release['draft']:
            require(set(received)==set(expected),'published prerelease does not contain all verified assets')
            continue
        for name in sorted(set(expected)-set(received)):
            path=expected[name]
            asset=api.call(f'/repos/{REPO}/releases/{rid}/assets?'+urlencode({'name':name}), 'POST',raw=path)
            require(_check_asset(asset,path),'uploaded prerelease asset differs from checked payload')
        prior[role]=release
    # Both generations must have a complete upload before any draft publication.
    for role,release in prior.items():
        if release['draft']:
            current=api.call(f"/releases/{release['id']}",'PATCH',dict(draft=False,prerelease=True,make_latest='false'))
            require(_bound_prerelease(current,request,role) and current['draft'] is False and current.get('published_at'),
                    'GitHub did not confirm the exact public prerelease')
        tag=request['tags'][role]
        ref=api.call(f'/git/ref/tags/{tag}')
        require(_exact_commit_ref(ref,tag,_request_revision(request,role)),
                'public prerelease tag disagrees with pinned commit')


def command(*args):
    return subprocess.check_output(args,text=True,timeout=30).strip()


def public_request(env,head,git=None):
    """Resolve a request as data in trusted canonical history; never check it out."""
    if git is None:
        git=lambda *args:command('git',*args)
    require(env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')==BRANCH
            and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and head==env.get('GITHUB_SHA')
            and SHA.fullmatch(head),'public verification must run the exact canonical workflow commit')
    request_sha=env.get('SDK_VERIFY_REQUEST','')
    require(isinstance(request_sha,str) and SHA.fullmatch(request_sha),'invalid exact publication request SHA')
    try:
        ancestor=git('merge-base',head,request_sha)
    except subprocess.SubprocessError:
        raise ValueError('publication request is not in canonical history') from None
    require(ancestor==request_sha,'publication request is outside canonical history')
    parents=git('rev-list','--parents','-n','1',request_sha).split()
    require(len(parents)==2 and parents[0]==request_sha and SHA.fullmatch(parents[1]),
            'publication request must have exactly one parent')
    require(git('diff-tree','--no-commit-id','--name-only','-r',request_sha)==REQUEST_FILE,
            'publication request must change only the reviewed manifest')
    rows=git('ls-tree',request_sha,'--',REQUEST_FILE).split()
    require(len(rows)==4 and rows[:2]==['100644','blob'] and SHA.fullmatch(rows[2]) and rows[3]==REQUEST_FILE,
            'reviewed request is not a regular tracked JSON file')
    size=int(git('cat-file','-s',rows[2]))
    require(0<size<=64*1024,'publication request exceeds byte limit')
    text=git('show',f'{request_sha}:{REQUEST_FILE}')
    parent=parents[1]
    return request_sha,parent,load_request(json.loads(text),parent)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('preflight','publish','verify-public-preflight','read-approved-request'))
    args=parser.parse_args()
    try:
        env=os.environ
        head=command('git','rev-parse','HEAD')
        public=args.operation in ('verify-public-preflight','read-approved-request')
        if public:
            request_sha,parent,req=public_request(env,head)
        else:
            parent=command('git','rev-parse','HEAD^')
            changed=command('git','diff-tree','--no-commit-id','--name-only','-r',head)
            require(changed==REQUEST_FILE,'release request push must change only the reviewed manifest')
            event=json.loads(Path(env['GITHUB_EVENT_PATH']).read_bytes())
            trigger(env,event,parent)
            require(head==env['GITHUB_SHA'],'release checkout differs from trusted push revision')
            request_sha=head
            req=load_request(json.loads(Path(REQUEST_FILE).read_bytes()),parent)
        if args.operation=='read-approved-request':
            print(json.dumps(req,sort_keys=True))
            return
        api=GitHub(env.get('GH_TOKEN'))
        if args.operation!='preflight':
            diagnostic=diagnose_repository(api,req,requested_contents='write' if args.operation=='publish' else 'read')
            print(json.dumps({'sdk_publication_diagnostic':diagnostic},sort_keys=True),flush=True)
        verify_workflows(api,req)
        if args.operation!='verify-public-preflight':
            if publication_path(req)=='draft-prerelease':
                prerelease_state(api,req)
            else:
                require_unclaimed(api,req['tags'])
            with tempfile.TemporaryDirectory(prefix='approved-sdk-release-') as folder:
                payloads=verified_payloads(api,req,Path(folder))
                if args.operation=='publish':
                    if publication_path(req)=='draft-prerelease':
                        publish_draft_prereleases(api,req,payloads)
                    else:
                        publish(api,req,payloads)
        print(json.dumps(dict(status=args.operation+'-passed',request=request_sha,candidate=parent,
                              tags=req['tags'],publication_path=publication_path(req))))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,zipfile.BadZipFile,subprocess.SubprocessError) as error:
        parser.exit(1,f'SDK publication gate: {error}\n')


if __name__=='__main__':
    if sys.version_info < (3,10):
        print("SDK publication requires Python 3.10 or later.",file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main())
