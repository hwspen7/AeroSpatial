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
RUNNERS={'ubuntu-latest':'Linux','windows-latest':'Windows','macos-latest':'Darwin'}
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


def load_request(doc,previous):
    require(isinstance(doc,dict) and doc.get('schema')=='aerospatial.sdk-publication-request/1'
            and doc.get('candidate')==previous and SHA.fullmatch(previous)
            and type(doc.get('prerelease')) is bool,'invalid publication request or predecessor')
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
            raise ValueError(f'GitHub API {method} failed with HTTP {error.code}') from None


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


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
            actual=(unpacked/library_paths[system]).resolve(strict=True)
            require(actual.is_relative_to(unpacked) and digest(actual)==pins['library_sha256'],
                    'SDK library digest mismatch before publication')
            files[role].extend((archive,manifest))
    return files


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


def command(*args):
    return subprocess.check_output(args,text=True,timeout=30).strip()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('preflight','publish'))
    args=parser.parse_args()
    try:
        event=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())
        trigger(os.environ,event)
        head=command('git','rev-parse','HEAD')
        parent=command('git','rev-parse','HEAD^')
        require(head==os.environ['GITHUB_SHA'] and
                command('git','diff-tree','--no-commit-id','--name-only','-r',head)==REQUEST_FILE,
                'release request push must change only the reviewed manifest')
        trigger(os.environ,event,parent)
        req=load_request(json.loads(Path(REQUEST_FILE).read_bytes()),parent)
        api=GitHub(os.environ.get('GH_TOKEN'))
        verify_workflows(api,req)
        require_unclaimed(api,req['tags'])
        with tempfile.TemporaryDirectory(prefix='approved-sdk-release-') as folder:
            payloads=verified_payloads(api,req,Path(folder))
            if args.operation=='publish':
                publish(api,req,payloads)
        print(json.dumps(dict(status=args.operation+'-passed',request=head,candidate=parent,tags=req['tags'])))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,zipfile.BadZipFile,subprocess.SubprocessError) as error:
        parser.exit(1,f'SDK publication gate: {error}\n')


if __name__=='__main__':
    raise SystemExit(main())
