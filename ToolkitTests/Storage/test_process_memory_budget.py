"""Real process RSS admission, not an inferred buffer total or peak."""
import io
import json
import mmap
import subprocess
import unittest

from aerospatial_tools.process_memory import ResidentMemoryGuard, ResidentMemoryLimit, current_rss_bytes


class ResidentMemoryTests(unittest.TestCase):
    def test_real_touched_pages_exceed_admission_limit(self):
        import sys
        from textwrap import dedent
        # The process guard measures kernel residency, not bytearray size.
        # A fresh mapping in a fresh interpreter cannot borrow resident
        # allocator pages from prior tests or their unloading libraries.
        child = subprocess.run([sys.executable, "-c", dedent("""
            import mmap
            from aerospatial_tools.process_memory import (
                ResidentMemoryGuard, ResidentMemoryLimit, current_rss_bytes,
            )
            base = current_rss_bytes()
            assert base > 0
            limit = base + 8*1024**2
            guard = ResidentMemoryGuard(limit)
            assert guard.check() <= limit
            with mmap.mmap(-1, 32*1024**2) as data:
                for offset in range(0, len(data), mmap.PAGESIZE):
                    data[offset] = 37
                observed = current_rss_bytes()
                assert observed > limit, (base, limit, observed)
                try:
                    guard.check()
                except ResidentMemoryLimit as exc:
                    assert 'resident' in str(exc)
                else:
                    raise AssertionError('touched pages were admitted past the resident limit')
                assert data[0] == 37
        """)], capture_output=True, text=True, timeout=30)
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)

    def test_peak_policy_records_released_pages_on_host(self):
        import sys
        from textwrap import dedent
        child=subprocess.run([sys.executable,'-c',dedent("""
            import mmap,sys
            from aerospatial_tools.process_memory import (current_rss_bytes,peak_rss_bytes,
                                                           ResidentMemoryGuard,ResidentMemoryLimit)
            if not sys.platform.startswith('linux') and sys.platform not in ('darwin','win32'):
                try:
                    peak_rss_bytes()
                except OSError:
                    sys.exit(0)   # Explicit refusal on an unsupported operating system.
                raise AssertionError('unsupported system silently accepted')
            before=max(peak_rss_bytes(),current_rss_bytes())
            limit=before+32*1024**2
            guard=ResidentMemoryGuard(limit,scope='process-peak')
            assert guard.check()<=limit
            with mmap.mmap(-1,96*1024**2) as touched:
                for offset in range(0,len(touched),mmap.PAGESIZE):
                    touched[offset]=11
                assert current_rss_bytes()>limit
                measured=peak_rss_bytes()
                assert limit<measured<before+192*1024**2,measured
            after=peak_rss_bytes()
            assert limit<after<before+192*1024**2 and current_rss_bytes()<limit,after
            try:
                guard.check()
            except ResidentMemoryLimit as error:
                assert 'process-peak' in str(error)
            else:
                raise AssertionError('released pages no longer accounted for')
        """)],capture_output=True,text=True,timeout=30)
        self.assertEqual(child.returncode,0,child.stderr)

    def test_camera_peak_policy_detects_pages_released_between_admissions(self):
        import sys
        from textwrap import dedent
        if not (sys.platform.startswith('linux') or sys.platform in ('darwin','win32')):
            with self.assertRaisesRegex(OSError,'unsupported'):
                ResidentMemoryGuard(2**62,scope='process-peak').check()
            return
        child=subprocess.run([sys.executable,'-c',dedent(r"""
            import io, json, mmap, sys
            from pathlib import Path
            from ToolkitTests.Spatial.test_camera_checkpoint import CameraCheckpointTests
            from aerospatial_tools.camera_checkpoint import CameraCheckpoint
            from aerospatial_tools.camera_stream import serve
            from aerospatial_tools.process_memory import current_rss_bytes,ResidentMemoryGuard

            fixture=CameraCheckpointTests()
            fixture.setUp()
            try:
                def kernel_peak():
                    if sys.platform=='darwin':
                        from resource import getrusage,RUSAGE_SELF
                        return getrusage(RUSAGE_SELF).ru_maxrss
                    if sys.platform=='win32':
                        import psutil
                        return psutil.Process().memory_info().peak_wset
                    rows=Path('/proc/self/status').read_text().splitlines()
                    return int(next(s for s in rows if s.startswith('VmHWM:')).split()[1])*1024
                limit=max(current_rss_bytes(),kernel_peak())+48*1024**2
                output=io.StringIO()
                class Feed(io.StringIO):
                    calls=0
                    def readline(self,*args):
                        self.calls+=1
                        if self.calls==2:
                            with mmap.mmap(-1,128*1024**2) as temporary:
                                for i in range(0,len(temporary),mmap.PAGESIZE):
                                    temporary[i]=61
                                assert current_rss_bytes()>limit
                            assert kernel_peak()>limit
                            assert ResidentMemoryGuard(limit).check()<=limit
                        return super().readline(*args)
                with CameraCheckpoint(fixture.state) as checkpoint:
                    serve(fixture.initial,fixture.root,Feed('one.npz\ntwo.npz\n'),output,
                          checkpoint=checkpoint,max_rss_bytes=limit,rss_scope='process-peak')
                    accepted,rejected=map(json.loads,output.getvalue().splitlines())
                    assert accepted['status']=='accepted',accepted
                    assert rejected['status']=='rejected' and 'process-peak' in rejected['reason'],rejected
                    assert checkpoint.load()[0]==1
                    assert checkpoint.load()[2]==accepted
            finally:
                fixture.doCleanups()
        """)],capture_output=True,text=True,timeout=30)
        self.assertEqual(child.returncode,0,child.stderr)

    def test_peak_policy_is_explicit_and_mapping_worker_checks_before_decode(self):
        import sys
        from aerospatial_tools.camera_stream import serve
        with self.assertRaisesRegex(ValueError,'limit'):
            serve(None,None,None,None,rss_scope='process-peak')
        child=subprocess.run([sys.executable,'-c',
            "from aerospatial_tools.metric_slam import _solve_image; "
            "_solve_image(b'unreadable',.08,max_rss_bytes=1,rss_scope='process-peak')"],
            capture_output=True,text=True,timeout=20)
        self.assertNotEqual(child.returncode,0)
        self.assertIn('process-peak',child.stderr)
        self.assertNotIn('malformed',child.stderr)

    def test_invalid_limit_is_never_treated_as_unbounded(self):
        for value in (False,0,-1,1.5,2**64):
            with self.assertRaises(ValueError):
                ResidentMemoryGuard(value)

    @staticmethod
    def pressure():
        buffer=mmap.mmap(-1,128*1024**2)
        for offset in range(0,len(buffer),4096):
            buffer[offset]=1
        return buffer

    def test_camera_rejects_staged_write_under_real_pressure_and_retries_same_batch(self):
        from ToolkitTests.Spatial import test_camera_checkpoint as fixtures
        from aerospatial_tools.camera_checkpoint import CameraCheckpoint
        from aerospatial_tools.camera_stream import serve

        fixture=fixtures.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        limit=current_rss_bytes()+64*1024**2
        pressure=[]
        with CameraCheckpoint(fixture.state) as state:
            def trigger(sql):
                if sql.startswith('INSERT OR REPLACE') and not pressure:
                    pressure.append(self.pressure())

            outer=self
            class Feed(io.StringIO):
                calls=0
                def readline(inner,*args):
                    inner.calls+=1
                    if inner.calls==2:
                        outer.assertEqual(len(pressure),1)
                        outer.assertGreater(current_rss_bytes(),limit)
                        outer.assertIsNone(state.load())
                        state._db.set_trace_callback(None)
                        pressure.pop().close()
                    return super().readline(*args)
            state._db.set_trace_callback(trigger)
            output=io.StringIO()
            try:
                serve(fixture.initial,fixture.root,Feed('one.npz\none.npz\n'),output,
                      checkpoint=state,max_rss_bytes=limit)
            finally:
                for buffer in pressure:
                    buffer.close()
            rejected,accepted=map(json.loads,output.getvalue().splitlines())
            self.assertEqual(rejected['status'],'rejected')
            self.assertIn('resident memory',rejected['reason'])
            self.assertEqual(accepted['status'],'accepted')
            self.assertEqual(state.load()[0],1)

    def test_pressure_after_commit_decision_keeps_durable_reply_and_rejects_next_request(self):
        from ToolkitTests.Spatial import test_camera_checkpoint as fixtures
        from aerospatial_tools.camera_checkpoint import CameraCheckpoint
        from aerospatial_tools.camera_stream import serve

        fixture=fixtures.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        limit=current_rss_bytes()+64*1024**2
        pressure=[]
        with CameraCheckpoint(fixture.state) as state:
            def trigger(sql):
                if sql=='COMMIT' and not pressure and state._db.in_transaction:
                    # load() also commits a read transaction; admit explicit
                    # pressure only after the INSERT was observed.
                    if marks:
                        pressure.append(self.pressure())
                if sql.startswith('INSERT OR REPLACE'):
                    marks.append(sql)
            marks=[]
            state._db.set_trace_callback(trigger)
            output=io.StringIO()
            try:
                serve(fixture.initial,fixture.root,io.StringIO('one.npz\ntwo.npz\n'),output,
                      checkpoint=state,max_rss_bytes=limit)
                self.assertEqual(len(pressure),1)
                self.assertGreater(current_rss_bytes(),limit)
            finally:
                state._db.set_trace_callback(None)
                for buffer in pressure:
                    buffer.close()
            accepted,rejected=map(json.loads,output.getvalue().splitlines())
            self.assertEqual(accepted['status'],'accepted')
            self.assertEqual(rejected['status'],'rejected')
            self.assertIn('resident memory',rejected['reason'])
            self.assertEqual(state.load()[0],1)
            self.assertEqual(state.load()[2],accepted)

    def test_cli_startup_over_budget_never_creates_checkpoint(self):
        from ToolkitTests.Spatial import test_camera_checkpoint as fixtures

        fixture=fixtures.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        run=subprocess.run(fixture.cli('--checkpoint',fixture.state,'--max-rss-mib','1'),
                           text=True,capture_output=True,input='',timeout=20)
        self.assertNotEqual(run.returncode,0)
        self.assertEqual(run.stdout,'')
        self.assertIn('resident memory',run.stderr)
        self.assertFalse(fixture.state.exists())

    def test_metric_map_rolls_back_all_tables_and_retries_under_real_sql_pressure(self):
        from aerospatial_tools.metric_slam import MetricMap
        from pathlib import Path
        from tempfile import TemporaryDirectory

        cloud={'a':[0,0,1], 'b':[1,0,1], 'c':[0,1,1], 'd':[0,0,2]}
        with TemporaryDirectory() as folder:
            path=Path(folder)/'map.sqlite3'
            limit=current_rss_bytes()+64*1024**2
            pressure=[]
            with MetricMap(path,'rss-fixture',max_rss_bytes=limit) as store:
                def trigger(sql):
                    if sql.startswith('INSERT INTO metric_poses') and not pressure:
                        pressure.append(self.pressure())
                store.db.set_trace_callback(trigger)
                try:
                    with self.assertRaisesRegex(ResidentMemoryLimit,'resident memory'):
                        store.observe(1,cloud,descriptors={'a':b'x'*32})
                    self.assertEqual(len(pressure),1)
                    self.assertGreater(current_rss_bytes(),limit)
                    for table in ('metric_points','metric_poses','metric_tracks','track_features'):
                        self.assertEqual(store.db.execute(f'SELECT count(*) FROM {table}').fetchone()[0],0)
                finally:
                    store.db.set_trace_callback(None)
                    for buffer in pressure:
                        buffer.close()
                out=store.observe(1,cloud,descriptors={'a':b'x'*32})
                self.assertEqual(out.timestamp_ns,1)
                self.assertEqual(store.db.execute('SELECT count(*) FROM metric_poses').fetchone()[0],1)

    def test_map_solve_worker_reports_real_rss_before_deserializing_snapshot(self):
        import sys
        result=subprocess.run([sys.executable,'-c',
            "from aerospatial_tools.metric_slam import _solve_image; "
            "_solve_image(b'invalid bytes that must not be opened',.08,max_rss_bytes=1)"],
            capture_output=True,text=True,timeout=20)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('resident memory',result.stderr)
        self.assertNotIn('malformed',result.stderr)

    def test_real_video_decoder_rejects_pressure_between_frames_and_reopens(self):
        import cv2
        import numpy as np
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from aerospatial_tools.video_source import VideoFileSource

        cv2.setNumThreads(1)
        with TemporaryDirectory() as folder:
            clip=Path(folder)/'rss_mjpg.avi'
            writer=cv2.VideoWriter(str(clip),cv2.VideoWriter_fourcc(*'MJPG'),10,(96,64))
            self.assertTrue(writer.isOpened(),'real MJPEG writer is required')
            for v in (32,65,128):
                writer.write(np.full((64,96,3),v,dtype=np.uint8))
            writer.release()
            limit=current_rss_bytes()+64*1024**2
            source=VideoFileSource(clip,max_rss_bytes=limit)
            frames=source.frames()
            self.assertEqual(next(frames).index,0)
            with self.pressure():
                with self.assertRaisesRegex(ResidentMemoryLimit,'resident memory'):
                    next(frames)
            retried=list(source.frames())
            self.assertEqual([f.index for f in retried],[0,1,2])
            self.assertTrue(all(f.estimated_clock for f in retried))

    def test_real_cpu_inference_retries_without_publish_under_pressure(self):
        import numpy as np
        from ToolkitTests.Integration import test_onnx_inference as fixtures
        from aerospatial_tools.onnx_inference import VerifiedONNXRunner

        fixture=fixtures.ONNXIntegrationTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        limit=current_rss_bytes()+64*1024**2
        instance=VerifiedONNXRunner(fixture.catalog,fixture.artifact,channels=1,width=2,height=2,
                                    max_rss_bytes=limit)
        data=np.array([[0,64],[128,255]],dtype=np.uint8)
        baseline,digest=instance.infer(data)
        with self.pressure():
            with self.assertRaisesRegex(ResidentMemoryLimit,'resident memory'):
                instance.infer(data)
        current,evidence=instance.infer(data)
        np.testing.assert_array_equal(current,baseline)
        self.assertEqual(evidence.output_sha256,digest.output_sha256)

    def test_real_descendant_pressure_is_visible_and_legacy_self_budget_is_not_a_tree(self):
        from contextlib import closing
        from textwrap import dedent
        import subprocess
        import sys

        limit=current_rss_bytes()+64*1024**2
        script=dedent("""
            import mmap, sys
            child=mmap.mmap(-1,128*1024**2)
            for offset in range(0,len(child),4096):
                child[offset]=1
            print('ready',flush=True)
            sys.stdin.readline()
        """)
        child=subprocess.Popen([sys.executable,'-c',script],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        self.addCleanup(child.wait,10)
        self.addCleanup(child.terminate)
        with closing(child.stdin),closing(child.stdout):
            self.assertEqual(child.stdout.readline().strip(),'ready')
            self.assertLess(ResidentMemoryGuard(limit).check(),limit)
            with self.assertRaisesRegex(ResidentMemoryLimit,'process-tree'):
                ResidentMemoryGuard(limit,scope='tree').check()
            child.stdin.write('\n');child.stdin.flush()
        self.assertEqual(child.wait(timeout=10),0)
        self.assertLess(ResidentMemoryGuard(limit,scope='tree').check(),limit)

    def test_tree_policy_rejects_invalid_or_orphaned_configuration(self):
        from aerospatial_tools.camera_stream import serve
        with self.assertRaisesRegex(ValueError,'scope'):
            ResidentMemoryGuard(42,scope='ignored')
        with self.assertRaisesRegex(ValueError,'limit'):
            serve(None,None,None,None,rss_scope='tree')

    def test_camera_tree_pressure_rejects_then_retries_the_exact_batch(self):
        import subprocess
        import sys
        from ToolkitTests.Spatial import test_camera_checkpoint as fixtures
        from aerospatial_tools.camera_checkpoint import CameraCheckpoint
        from aerospatial_tools.camera_stream import serve

        fixture=fixtures.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        process=None
        threshold=current_rss_bytes()+64*1024**2
        code=("import mmap,sys\n"
              "m=mmap.mmap(-1,128*1024**2)\n"
              "for i in range(0,len(m),4096): m[i]=1\n"
              "print('ready',flush=True)\n"
              "sys.stdin.readline()\n")
        with CameraCheckpoint(fixture.state) as checkpoint:
            parent=self
            class Feed(io.StringIO):
                calls=0
                def readline(inner,*args):
                    nonlocal process
                    inner.calls+=1
                    if inner.calls==1:
                        process=subprocess.Popen([sys.executable,'-c',code],
                                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
                        parent.assertEqual(process.stdout.readline().strip(),'ready')
                    if inner.calls==2:
                        parent.assertIsNone(checkpoint.load())
                        process.stdin.write('\n')
                        process.stdin.flush()
                        parent.assertEqual(process.wait(timeout=10),0)
                    return super().readline(*args)
            output=io.StringIO()
            try:
                serve(fixture.initial,fixture.root,Feed('one.npz\none.npz\n'),output,
                      checkpoint=checkpoint,max_rss_bytes=threshold,rss_scope='tree')
            finally:
                if process is not None:
                    process.terminate()
                    process.wait(timeout=10)
                    process.stdin.close()
                    process.stdout.close()
            rejected,accepted=map(json.loads,output.getvalue().splitlines())
            self.assertEqual(rejected['status'],'rejected')
            self.assertIn('process-tree',rejected['reason'])
            self.assertEqual(accepted['status'],'accepted')
            self.assertEqual(checkpoint.load()[0],1)
