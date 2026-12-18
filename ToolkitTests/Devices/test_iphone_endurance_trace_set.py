"""Real archive/binding workflow with explicitly software-only trace fixtures."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[2]
NS=1_000_000_000


def encoded(value):
    return json.dumps(value,separators=(',',':')).encode()+b'\n'


def fixture():
    files=[]
    manifest=dict(schema='aerospatial.iphone-clock-review/1',clock_id='survey-monotonic',
                  measurement='independent-reference',segments=[],boundaries=[])
    for i,(offset,events) in enumerate(((100*NS,[('start',1),('sample',2*NS),('sample',28*NS)]),
                                       (140*NS,[('start',1),('sample',2*NS),('sample',32*NS),('stop',33*NS)]))):
        blob=b''
        for event,t in events:
            row=dict(event=event,time_ns=str(t),schema='aerospatial.iphone-resource-trace/1',source='ios-process')
            if event=='sample':
                row.update(thermal_state='fair',battery_percent=97-i,charging=False,rss_mib=200,free_bytes=2**32,
                           durable_records=(710 if i==0 else 8)+(0 if t==2*NS else 40))
            blob+=encoded(row)
        files.append(blob)
        manifest['segments'].append(dict(trace_sha256=sha256(blob).hexdigest(),
            anchors=[dict(event=event,elapsed_ns=str(t),reference_ns=str(offset+t),uncertainty_ns=1000)
                     for event,t in (events[0],events[1],events[-1])]))
    recorded=dict(kind='process-relaunch',start_ns=str(130*NS),recovered_ns=str(145*NS),
                  before_sha256='f'*64,recovered_sha256='f'*64,fresh_resume=True,duplicates=0,
                  uncommitted_published=0)
    manifest['boundaries'].append(dict(recorded,before_trace_sha256=manifest['segments'][0]['trace_sha256'],
                                       after_trace_sha256=manifest['segments'][1]['trace_sha256']))
    review=dict(observations=[],interruptions=[recorded])
    return files,manifest,review


class IPhoneEnduranceTraceSet(unittest.TestCase):
    def test_constructor_preserves_bytes_and_binder_projects_only_observed_counts(self):
        from aerospatial_tools.iphone_trace_bundle import build_trace_set
        from aerospatial_tools.PhysicalEvidence.passive_device_evidence import bind_iphone_trace_set
        traces,clock,review=fixture()
        raw,observations=build_trace_set(traces,encoded(clock))
        review['observations']=observations
        self.assertEqual([x['durable_records'] for x in observations],[0,40,40,80])
        self.assertEqual([int(x['time_ns']) for x in observations],[102*NS,128*NS,142*NS,172*NS])
        self.assertEqual(bind_iphone_trace_set(raw,review)['exact_app_resource_rows'],4)
        import io
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(archive.read('trace-000.jsonl'),traces[0])
            self.assertEqual(archive.read('trace-001.jsonl'),traces[1])
            self.assertEqual(archive.read('clock-review.json'),encoded(clock))

    def test_reject_lost_anchors_simulated_inputs_and_unbound_relaunch(self):
        from aerospatial_tools.iphone_trace_bundle import build_trace_set
        from aerospatial_tools.PhysicalEvidence.passive_device_evidence import bind_iphone_trace_set
        traces,clock,review=fixture()
        wrong=deepcopy(clock)
        wrong['segments'][1]['anchors'][1]['reference_ns']=str(180*NS)
        with self.assertRaisesRegex(ValueError,'clock anchors'):
            build_trace_set(traces,encoded(wrong))
        wrong=deepcopy(clock)
        wrong['boundaries'][0]['fresh_resume']=False
        with self.assertRaisesRegex(ValueError,'relaunch'):
            build_trace_set(traces,encoded(wrong))
        simulated=traces[:]
        simulated[1]=simulated[1].replace(b'ios-process',b'simulator')
        wrong=deepcopy(clock)
        wrong['segments'][1]['trace_sha256']=sha256(simulated[1]).hexdigest()
        wrong['boundaries'][0]['after_trace_sha256']=wrong['segments'][1]['trace_sha256']
        with self.assertRaisesRegex(ValueError,'not simulator'):
            build_trace_set(simulated,encoded(wrong))
        raw,review['observations']=build_trace_set(traces,encoded(clock))
        review['interruptions'][0]['start_ns']=str(131*NS)
        with self.assertRaisesRegex(ValueError,'relaunch'):
            bind_iphone_trace_set(raw,review)

    def test_cli_runs_actual_original_file_copy_in_exclusive_destination(self):
        traces,clock,_=fixture()
        with TemporaryDirectory() as temp:
            dir=Path(temp)
            files=[dir/f'export-{index}.jsonl' for index in range(len(traces))]
            for file,content in zip(files,traces):
                file.write_bytes(content)
            clocks=dir/'captured-clock.json'
            clocks.write_bytes(encoded(clock))
            output=dir/'archive.zip'
            observations=dir/'projected.json'
            args=[sys.executable,'-m','aerospatial_tools.iphone_trace_bundle','--clock-review',clocks,
                  '--output',output,'--observations-output',observations,*files]
            good=subprocess.run(args,cwd=ROOT,text=True,capture_output=True,timeout=15)
            self.assertEqual(good.returncode,0,good.stderr)
            before=output.read_bytes()
            self.assertEqual(json.loads(good.stdout)['archive_sha256'],sha256(before).hexdigest())
            self.assertEqual([f.read_bytes() for f in files],traces)
            repeated=subprocess.run(args,cwd=ROOT,text=True,capture_output=True,timeout=15)
            self.assertNotEqual(repeated.returncode,0)
            self.assertEqual(output.read_bytes(),before)

    def test_complete_one_hour_numeric_fixture_uses_real_checker_but_not_physical_status(self):
        from aerospatial_tools.iphone_trace_bundle import build_trace_set
        from ToolkitTests.Storage.test_passive_device_evidence import IPhoneEnduranceAcceptance
        traces=[]
        clock=dict(schema='aerospatial.iphone-clock-review/1',clock_id='independent-review-clock',
                   measurement='independent-reference',segments=[],boundaries=[])
        for index,base in enumerate((100*NS,1920*NS)):
            timeline=[('start',1)]+[('sample',NS+i*60*NS) for i in range(31)]
            if index==1:
                timeline.append(('stop',1802*NS))
            raw=b''
            count=0
            for event,t in timeline:
                row=dict(event=event,time_ns=str(t),schema='aerospatial.iphone-resource-trace/1',source='ios-process')
                if event=='sample':
                    row.update(thermal_state='fair',battery_percent=97-index,charging=False,rss_mib=240,
                               free_bytes=2**32,durable_records=(123 if index==0 else 3)+count)
                    count+=12
                raw+=encoded(row)
            traces.append(raw)
            clock['segments'].append(dict(trace_sha256=sha256(raw).hexdigest(),
                anchors=[dict(event=event,elapsed_ns=str(t),reference_ns=str(base+t),uncertainty_ns=1000)
                         for event,t in (timeline[0],timeline[10],timeline[-1])]))
        relaunch=dict(kind='process-relaunch',start_ns=str(1903*NS),recovered_ns=str(1926*NS),
                      before_sha256='f'*64,recovered_sha256='f'*64,fresh_resume=True,duplicates=0,
                      uncommitted_published=0)
        clock['boundaries'].append(dict(relaunch,before_trace_sha256=clock['segments'][0]['trace_sha256'],
                                       after_trace_sha256=clock['segments'][1]['trace_sha256']))
        archive,rows=build_trace_set(traces,encoded(clock))
        review=IPhoneEnduranceAcceptance().fixture()
        review.update(raw_log_format='aerospatial.iphone-resource-trace-set/1',raw_log_sha256=sha256(archive).hexdigest(),
                      observations=rows,interruptions=[
                          dict(relaunch,kind='background-return',start_ns=str(600*NS),recovered_ns=str(608*NS)),
                          relaunch,
                          dict(relaunch,kind='storage-denial',start_ns=str(2500*NS),recovered_ns=str(2508*NS)),
                      ])
        with TemporaryDirectory() as temp:
            dir=Path(temp)
            trace=dir/'trace-set.zip'
            trace.write_bytes(archive)
            reported=dir/'review.json'
            reported.write_bytes(encoded(review))
            direct=[sys.executable,str(ROOT/'Scripts'/'qualification-passive-device.py'),'iphone-endurance',
                    str(reported),str(trace)]
            trial=subprocess.run(direct,cwd=ROOT,text=True,capture_output=True,timeout=15)
            self.assertEqual(trial.returncode,0,trial.stderr+trial.stdout)
            data=json.loads(trial.stdout)
            self.assertEqual((data['exact_app_resource_rows'],data['app_trace_files'],data['bound_relaunches']),(62,2,1))
            self.assertGreaterEqual(data['observed_minimum_duration_ns'],3600*NS)
            self.assertEqual(data['fresh_durable_records'],720)
            self.assertIs(data['attestation'],False)
            config=dir/'configuration.json'
            config.write_bytes(encoded(dict(schema='aerospatial.device-kit-input/1',profile='iphone-endurance',
                source='fixture',commit=review['app_commit'],capture_id='c'*32,
                inputs={role:dict(path=path.name,sha256=sha256(path.read_bytes()).hexdigest())
                        for role,path in (('trace',trace),('observations',reported))})))
            host=[sys.executable,'-m','aerospatial_tools.device_kit','run','iphone-endurance',
                  '--config',str(config),'--output',str(dir/'stage')]
            guarded=subprocess.run(host,cwd=ROOT,text=True,capture_output=True,timeout=15)
            self.assertEqual((guarded.returncode,guarded.stdout),(1,'0\n'),guarded.stderr)
            self.assertIn('physical result is 0',guarded.stderr)
            del review['raw_log_format']
            reported.write_bytes(encoded(review))
            missing=subprocess.run(direct,cwd=ROOT,text=True,capture_output=True,timeout=15)
            self.assertEqual(missing.returncode,2,missing.stdout)
            self.assertIn('explicit app trace-set format',missing.stdout)
