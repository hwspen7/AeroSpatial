"""Local, cross-language test against a separately installed SDK."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from aerospatial_tools.graph_sdk import Graph, GraphError, Port, Stamp


MANIFEST = ('AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\n'
            'node first ingress 1 0 0\nnode second relay 2 0 1 first\n')
PORT = Port(6,3,6,17,1)
BINDINGS = [('ingress',1,1,PORT),('relay',2,2,PORT)]


def stamp(sequence):
    time=10000+sequence
    return Stamp(1,2,sequence,time,time,time+100,1)


def _probe_release(*args):
    root=Path(__file__).resolve().parents[2]
    return subprocess.run([sys.executable,str(root/'Scripts/qualify-sdk-abi.py'),*map(str,args)],
                          cwd=root,env={**os.environ,'PYTHONPATH':str(root)},
                          capture_output=True,text=True,timeout=30)


class SDKArtifactDigestTests(unittest.TestCase):
    def test_candidate_package_captures_exact_inputs_and_refuses_untrusted_alias(self):
        import tarfile
        root=Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as folder:
            box=Path(folder)
            prefix=box/'installed'
            prefix.mkdir()
            target=prefix/'sdk-data'
            target.write_bytes(b'known SDK test bytes')
            out=box/'out'
            command=[sys.executable,str(root/'Scripts/stage-sdk-candidate.py'),
                     str(prefix),str(out),'a'*40]
            result=subprocess.run(command,text=True,capture_output=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr)
            recipe=json.loads((out/'candidate.json').read_text())
            self.assertEqual(recipe['revision'],'a'*40)
            self.assertFalse(recipe['production_release'])
            archive=out/'sdk.tar.gz'
            self.assertEqual(recipe['archive_sha256'],hashlib.sha256(archive.read_bytes()).hexdigest())
            with tarfile.open(archive,'r:gz') as packed:
                self.assertEqual(packed.extractfile('sdk-data').read(),target.read_bytes())
            again=subprocess.run(command,text=True,capture_output=True,timeout=15)
            self.assertNotEqual(again.returncode,0)
            self.assertEqual(recipe['archive_sha256'],hashlib.sha256(archive.read_bytes()).hexdigest())
            if sys.platform!='win32':
                (prefix/'unexpected').symlink_to(box/'outside-sdk')
                escaped=subprocess.run([*command[:-2],str(box/'other'),'a'*40],
                                       text=True,capture_output=True,timeout=15)
                self.assertNotEqual(escaped.returncode,0)
                self.assertIn('outside',escaped.stderr)
                self.assertFalse((box/'other').exists())

    def test_wrong_release_digest_is_refused_before_native_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'not-a-library.so'
            path.write_bytes(b'not a shared library')
            original=hashlib.sha256(path.read_bytes()).hexdigest()
            for check,error in (('0'*64,'digest mismatch'),('unknown','invalid expected')):
                result=_probe_release('--pinned-artifact',6,check,path)
                self.assertEqual(result.returncode,1,result.stderr)
                status,=json.loads(result.stdout)
                self.assertEqual(status['status'],'failed')
                self.assertIn(error,status['error'])
            # Matching bytes are not evidence of a working ABI.
            result=_probe_release('--pinned-artifact',6,original,path)
            self.assertEqual(result.returncode,1)
            self.assertNotIn('digest mismatch',json.loads(result.stdout)[0]['error'])


class HostContractExportTests(unittest.TestCase):
    def test_metadata_is_canonical_inert_and_keeps_ordered_type_contracts(self):
        import json
        from aerospatial_tools.graph_sdk import HostModule, export_host_contract
        second=replace(PORT,frame_id=23)
        def must_not_run(*_):
            self.fail('metadata export executed a host callback')
        root=HostModule('entry',1,'source',(PORT,),second,must_not_run)
        merge=HostModule('merge',2,'parents',(second,PORT),PORT,must_not_run)
        contract=export_host_contract([merge,root])
        self.assertEqual(contract,export_host_contract([root,merge]))
        self.assertEqual(contract['modules'][1]['inputs'],[[6,3,6,23,1],[6,3,6,17,1]])
        self.assertNotIn('process',json.dumps(contract))
        for registry in ((root,root),(replace(root,version=0),),
                         (replace(root,output=replace(PORT,unit=3)),),
                         (replace(root,inputs=(PORT,PORT)),)):
            with self.assertRaises(ValueError):
                export_host_contract(registry)


@unittest.skipUnless(os.environ.get('AEROSPATIAL_SDK'), 'requires installed shared SDK')
class GraphBridgeTests(unittest.TestCase):
    def graph(self, manifest=MANIFEST, bindings=BINDINGS):
        return Graph(os.environ['AEROSPATIAL_SDK'],manifest,bindings,deadline_ns=10**9)

    def test_exact_contract_historical_separation_and_retry(self):
        with self.graph() as graph:
            self.assertIsNone(graph.read('second'))
            graph.push(stamp(1),PORT,[10,20,30])
            self.assertEqual(graph.read('second'),(stamp(1),PORT,(10,20,30),stamp(1).mapped_ns))
            for bad in (replace(PORT,frame_id=18),replace(PORT,unit=3),replace(PORT,version=2)):
                with self.assertRaises(GraphError):
                    graph.push(stamp(2),bad,[1,2,3])
                self.assertIsNone(graph.read('second'))
                self.assertEqual(graph.read('second',historical=True)[0].sequence,1)
            with self.assertRaises(GraphError):
                graph.push(stamp(2),PORT,[1,float('nan'),3])
            graph.push(stamp(2),PORT,[1,2,3])
            self.assertEqual(graph.read('second')[0],stamp(2))
            with self.assertRaises(ValueError):
                graph.push(replace(stamp(3),sequence=2**64),PORT,[1,2,3])
        graph.close()
        with self.assertRaisesRegex(RuntimeError,'closed'):
            graph.read('second')

    def test_trusted_expected_digest_still_tests_actual_installed_binary(self):
        artifact=Path(os.environ['AEROSPATIAL_SDK']).resolve(strict=True)
        expected=hashlib.sha256(artifact.read_bytes()).hexdigest()
        proc=_probe_release('--pinned-artifact',6,expected,artifact)
        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
        result,=json.loads(proc.stdout)
        self.assertEqual(result['sha256'],expected)
        self.assertEqual(result['expected_sha256'],expected)
        self.assertIn('ABI-1.6-graph-profile-executed',result['checks'])

    def test_native_profiles_are_attempt_metrics_and_not_outputs(self):
        with self.graph() as graph:
            self.assertEqual(graph.profile('second')['samples'],0)
            for sequence in range(1,13):
                graph.push(stamp(sequence),PORT,[1,2,3])
            for node in ('first','second'):
                metrics=graph.profile(node)
                self.assertEqual(metrics['samples'],12)
                self.assertGreater(metrics['maximum_ns'],0)
                self.assertLessEqual(metrics['p95_upper_ns'],metrics['p99_upper_ns'])
                self.assertLessEqual(metrics['breaches'],metrics['samples'])
            with self.assertRaises(GraphError):
                graph.profile('missing')
            report=graph.profile_report(('second','first'))
            self.assertEqual(report['schema'],'aerospatial.graph-profile/1')
            self.assertEqual([row['name'] for row in report['nodes']],['second','first'])
            self.assertEqual(report['nodes'][0]['samples'],'12')
            self.assertEqual(graph.read('second')[2],(1,2,3))
        with self.assertRaisesRegex(RuntimeError,'closed'):
            graph.profile('second')

    def test_contract_does_not_convert_or_load_unregistered_implementation(self):
        for manifest,registry in ((MANIFEST+'\0',BINDINGS),
                                  (MANIFEST.replace('relay 2','relay 3'),BINDINGS),
                                  (MANIFEST,[*BINDINGS,BINDINGS[0]]),
                                  (MANIFEST,[BINDINGS[0],('relay',2,2,replace(PORT,frame_id=19))]),
                                  (MANIFEST,[BINDINGS[0],('relay',2,9,PORT)])):
            with self.subTest(registry=registry), self.assertRaises(GraphError):
                self.graph(manifest,registry)

    def test_four_simultaneous_independent_instances(self):
        def replay(i):
            with self.graph() as graph:
                for n in range(1,129):
                    graph.push(stamp(n),PORT,[i,n,i+n])
                    self.assertEqual(graph.read('second')[2],(i,n,i+n))
                return graph.read('second')[0].sequence
        with ThreadPoolExecutor(max_workers=4) as tasks:
            self.assertEqual(list(tasks.map(replay,range(4))),[128]*4)


@unittest.skipUnless(os.environ.get('AEROSPATIAL_SDK'), 'requires installed shared SDK')
class HostGraphBridgeTests(unittest.TestCase):
    def test_callbacks_execute_ordered_parent_inputs_and_reject_unsafe_reentry(self):
        from aerospatial_tools.graph_sdk import HostModule
        manifest=(
            'AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\n'
            'node a double 1 0 0\nnode b triple 1 0 0\nnode z delta 1 0 2 b a\n'
        )
        def delta(left,right):
            if left[0]==-3:
                raise ValueError('callback refused')
            if left[0]==-6:
                return (float('nan'),0,0)
            if left[0]==-9:
                graph.read('a')  # must fail immediately rather than deadlock the caller
            if left[0]==-12:
                return (0,0)  # incomplete outputs must not publish
            return tuple(l-r for l,r in zip(left,right))
        modules=[
            HostModule('double',1,'source',(PORT,),PORT,lambda src:tuple(2*v for v in src)),
            HostModule('triple',1,'source',(PORT,),PORT,lambda src:tuple(3*v for v in src)),
            HostModule('delta',1,'parents',(PORT,PORT),PORT,delta),
        ]
        with Graph.from_host(os.environ['AEROSPATIAL_SDK'],manifest,modules,deadline_ns=10**9) as graph:
            graph.push(stamp(1),PORT,(1,4,-2))
            self.assertEqual(graph.read('z')[2],(1,4,-2))
            for n,failure in enumerate((-1,-2,-3,-4),2):
                with self.assertRaises(GraphError):
                    graph.push(stamp(n),PORT,(failure,0,0))
                self.assertIsNone(graph.read('z'))
                self.assertEqual(graph.read('z',historical=True)[0],stamp(1))
            graph.push(stamp(6),PORT,(6,12,18))
            self.assertEqual(graph.read('z')[2],(6,12,18))
        bad=replace(modules[-1],inputs=(PORT,replace(PORT,frame_id=19)))
        with self.assertRaises(GraphError):
            Graph.from_host(os.environ['AEROSPATIAL_SDK'],manifest,[*modules[:-1],bad])

    def test_timed_out_native_worker_retains_callback_across_public_close(self):
        from threading import Event
        from time import monotonic, sleep
        import gc
        import weakref
        from aerospatial_tools.graph_sdk import HostModule

        entered,unblock,finished=Event(),Event(),Event()
        class Blocked:
            def __call__(self,src):
                entered.set()
                if not unblock.wait(5):
                    raise AssertionError('test failed to release worker')
                finished.set()
                return src
        fn=Blocked()
        ref=weakref.ref(fn)
        graph=Graph.from_host(os.environ['AEROSPATIAL_SDK'],
                              'AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode a blocked 1 0 0\n',
                              [HostModule('blocked',1,'source',(PORT,),PORT,fn)],deadline_ns=250_000_000)
        del fn
        try:
            with self.assertRaises(GraphError) as caught:
                graph.push(stamp(1),PORT,(2,4,6))
            self.assertEqual(caught.exception.code,6)
            self.assertTrue(entered.is_set())
            graph.close()
            gc.collect()
            self.assertIsNotNone(ref())
        finally:
            unblock.set()
            graph.close()
        self.assertTrue(finished.wait(2))
        until=monotonic()+2
        while ref() is not None and monotonic()<until:
            gc.collect()
            sleep(.01)
        self.assertIsNone(ref())


@unittest.skipUnless(os.environ.get('AEROSPATIAL_SDK'), 'requires installed shared SDK')
class IMUBracketBridgeTests(unittest.TestCase):
    def test_integer_epoch_and_no_unproven_brackets(self):
        from aerospatial_tools.graph_sdk import IMUBracket, IMUEndpoint
        imu=Port(1,6,2,17,1)
        epoch=2**53
        lo=IMUEndpoint(Stamp(2,2,7,100,epoch+1,epoch+12,1),imu,9,(2,4,6,8,10,12))
        hi=IMUEndpoint(Stamp(2,2,8,112,epoch+13,epoch+14,1),imu,9,(14,16,18,20,22,24))
        sdk=IMUBracket(os.environ['AEROSPATIAL_SDK'])
        def calculate(lower=lo,upper=hi,**options):
            return sdk.evaluate(lower,upper,**dict(dict(mapped_ns=epoch+5,uncertainty_ns=1,
                                watermark_ns=epoch+25,window_ns=20,reference_clock=9),**options))
        self.assertEqual(calculate(),(6,8,10,12,14,16))
        for rejected in (
            dict(upper=replace(hi,reference_clock=8)),
            dict(upper=replace(hi,stamp=replace(hi.stamp,sequence=9))),
            dict(upper=replace(hi,port=replace(imu,frame_id=18))),
            dict(upper=replace(hi,values=(float('inf'),0,0,0,0,0))),
            dict(mapped_ns=epoch+1),dict(mapped_ns=epoch+14),dict(uncertainty_ns=4),
            dict(watermark_ns=epoch+24)
        ):
            with self.subTest(rejected=rejected), self.assertRaises(GraphError):
                calculate(**rejected)
