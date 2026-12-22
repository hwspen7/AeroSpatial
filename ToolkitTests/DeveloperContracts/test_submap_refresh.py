"""Strict preview, drift rejection and atomic publication regressions."""
import contextlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

try:
    import cv2
    import numpy as np
except ImportError as exc:
    raise unittest.SkipTest('requires mapping extras') from exc

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.submap_catalog import SubmapCatalog, NoFeatureMatch
from aerospatial_tools.submap_refresh import refresh_snapshot, snapshot_token, _estimate


class SubmapRefreshTests(unittest.TestCase):
    def setUp(self):
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root=Path(area.name)
        self.db=self.root/'catalog.sqlite3'
        q=np.random.default_rng(3139)
        self.xyz=q.uniform(-.8,.8,(96,3))
        self.words=q.integers(0,256,(104,32),np.uint8)
        self.old=self.create('old',self.xyz,self.words[:96])
        with SubmapCatalog(self.db) as catalog:
            catalog.add(self.old,session_id='a',frame_id='f',calibration='rig')
        cv2.setNumThreads(1)

    def create(self,name,xyz,words,*,calibration='rig',reviewed=False):
        path=self.root/(name+'.sqlite3')
        ids=[str(i) for i in range(len(xyz))]
        with MetricMap(path,calibration) as m:
            for t in (1,2):
                m.observe(t,dict(zip(ids,xyz)),descriptors=dict(zip(ids,map(bytes,words))))
            if reviewed:
                # Use the actual reviewed-map path; an empty confirmed set must
                # not silently fall back to raw metric points.
                with m.db:
                    m.db.execute("INSERT INTO visual_review (time_ns,status) VALUES(2,'rejected')")
        return path

    def token(self,session='a'):
        with SubmapCatalog(self.db,read_only=True) as catalog:
            return snapshot_token(catalog,session)['snapshot']

    def changed(self):
        current=self.xyz.copy()
        current[0:5,0]+=.21
        current[5:8,0]+=.06
        return self.create('new',np.vstack([current[:-4],self.xyz[-8:]+[.1,.2,.3]]),
                           np.vstack([self.words[:92],self.words[96:]]))

    def activate(self,catalog,path,token,*,apply=True,frame='f'):
        return refresh_snapshot(catalog,path,session='a',frame=frame,expected_sha=token,apply=apply)

    def test_preview_change_counts_cas_and_query_after_reopen(self):
        token=self.token()
        path=self.changed()
        begin=self.db.read_bytes()
        original=path.read_bytes()
        with SubmapCatalog(self.db,read_only=True) as catalog:
            preview=self.activate(catalog,path,token,apply=False)
        self.assertFalse(preview.applied)
        self.assertEqual((preview.stable,preview.displaced,preview.indeterminate,
                          preview.previous_unmatched,preview.current_unmatched),(84,5,3,4,8))
        self.assertEqual(self.db.read_bytes(),begin)
        with SubmapCatalog(self.db) as catalog:
            result=self.activate(catalog,path,token)
            self.assertEqual(result.next_snapshot,preview.next_snapshot)
            self.assertEqual(result.stable,preview.stable)
            with self.assertRaisesRegex(ValueError,'stale'):
                self.activate(catalog,path,token)
        self.assertEqual(path.read_bytes(),original)
        path.unlink()
        with SubmapCatalog(self.db,read_only=True) as catalog:
            entry=snapshot_token(catalog,'a')
            self.assertEqual((entry['frame_id'],entry['snapshot'],entry['landmarks']),
                             ('f',result.next_snapshot,100))
            hit=catalog.query(5,self.xyz[14:40],self.words[14:40],calibration='rig')
            np.testing.assert_allclose(hit.pose.position,[0,0,0],atol=1e-11)

    def test_rejected_bad_frame_calibration_and_global_drift_leave_old_bytes(self):
        token=self.token()
        paths=[self.create('drift',self.xyz+[.03,0,0],self.words[:96]),
               self.create('rotated',self.xyz[:,[1,0,2]]*[1,-1,1],self.words[:96]),
               self.create('cal',self.xyz,self.words[:96],calibration='other'),
               self.create('unconfirmed',self.xyz,self.words[:96],reviewed=True),
               self.create('repeated',np.vstack([self.xyz,self.xyz[:12]+[.4,0,0]]),
                           np.vstack([self.words[:96],self.words[:12]]))]
        before=self.db.read_bytes()
        with SubmapCatalog(self.db) as catalog:
            for path in paths:
                with self.subTest(path=path.name), self.assertRaises(ValueError):
                    self.activate(catalog,path,token)
            with self.assertRaisesRegex(ValueError,'wrong coordinate frame'):
                self.activate(catalog,self.old,token,frame='other')
        self.assertEqual(self.db.read_bytes(),before)

    def test_same_frame_guard_detects_small_coherent_rotation(self):
        theta=.012
        r=np.array([[np.cos(theta),-np.sin(theta),0],[np.sin(theta),np.cos(theta),0],[0,0,1]])
        candidate=self.create('near-rotation',self.xyz@r.T,self.words[:96])
        token=self.token()
        with SubmapCatalog(self.db) as catalog:
            with self.assertRaisesRegex(NoFeatureMatch,'orientation'):
                self.activate(catalog,candidate,token)
        self.assertEqual(token,self.token())

    def test_sqlite_write_fault_preserves_old_snapshot_and_clears_for_retry(self):
        token=self.token()
        path=self.changed()
        with SubmapCatalog(self.db) as catalog:
            with catalog.db:
                catalog.db.execute("""CREATE TRIGGER reject_update BEFORE UPDATE ON map_session
                                    BEGIN SELECT RAISE(ABORT, 'test write failure'); END""")
            before=self.db.read_bytes()
            with self.assertRaisesRegex(sqlite3.Error,'test write failure'):
                self.activate(catalog,path,token)
            self.assertEqual(self.db.read_bytes(),before)
            with catalog.db:
                catalog.db.execute('DROP TRIGGER reject_update')
            result=self.activate(catalog,path,token)
        self.assertEqual(result.next_snapshot,self.token())

    def test_racing_writer_prevents_overwriting_newer_accepted_snapshot(self):
        token=self.token()
        path=self.changed()
        other=self.create('racer',self.xyz+[.001,0,0],self.words[:96])
        with SubmapCatalog(self.db) as catalog, SubmapCatalog(self.db) as writer:
            def race(*args):
                estimate=_estimate(*args)
                with patch('aerospatial_tools.submap_refresh._estimate',_estimate):
                    self.activate(writer,other,token)
                return estimate
            with patch('aerospatial_tools.submap_refresh._estimate',side_effect=race):
                with self.assertRaisesRegex(ValueError,'stale refresh'):
                    self.activate(catalog,path,token)
        self.assertNotEqual(token,self.token())
        with SubmapCatalog(self.db,read_only=True) as catalog:
            self.assertEqual(snapshot_token(catalog,'a')['landmarks'],96)

    def test_cli_inspect_preview_then_apply_same_digest(self):
        path=self.changed()
        base=[sys.executable,'-m','aerospatial_tools.submap_refresh']
        raw=subprocess.check_output(base+['inspect',str(self.db),'--session','a'],text=True,timeout=20)
        token=json.loads(raw)['snapshot']
        args=['refresh',str(self.db),str(path),'--session','a','--frame','f','--expected-sha',token]
        preview=json.loads(subprocess.check_output(base+args,text=True,timeout=20))
        self.assertEqual(token,self.token())
        mismatch=subprocess.run(base+args+['--apply','--expect-next-sha','0'*64],
                                text=True,capture_output=True,timeout=20)
        self.assertEqual(mismatch.returncode,2)
        self.assertIn('differs from the preview',mismatch.stderr)
        self.assertEqual(self.token(),token)
        result=json.loads(subprocess.check_output(base+args+['--apply','--expect-next-sha',preview['next_snapshot']],
                                                  text=True,timeout=20))
        self.assertTrue(result.pop('applied'))
        self.assertFalse(preview.pop('applied'))
        self.assertEqual(result,preview)
        self.assertEqual(result['next_snapshot'],self.token())

    def test_preview_and_apply_reject_budget_overflow_without_writing(self):
        path=self.changed()
        token=self.token()
        original=self.db.read_bytes()
        with patch('aerospatial_tools.submap_refresh._LANDMARKS',99):
            with SubmapCatalog(self.db,read_only=True) as catalog:
                with self.assertRaisesRegex(ValueError,'capacity'):
                    self.activate(catalog,path,token,apply=False)
            with SubmapCatalog(self.db) as catalog:
                with self.assertRaisesRegex(ValueError,'capacity'):
                    self.activate(catalog,path,token)
        self.assertEqual(self.db.read_bytes(),original)

    def test_confirmed_snapshot_cannot_be_downgraded_and_other_session_unaffected(self):
        token=self.token()
        reviewed=self.create('reviewed',self.xyz,self.words[:96],reviewed=True)
        with contextlib.closing(sqlite3.connect(reviewed)) as db, db:
            db.execute('INSERT INTO confirmed_points SELECT * FROM metric_points')
            db.execute("UPDATE visual_review SET status='confirmed'")
        with SubmapCatalog(self.db) as catalog:
            catalog.add(self.old,session_id='b',frame_id='fb',calibration='rig')
        preserved=self.token('b')
        with SubmapCatalog(self.db) as catalog:
            result=self.activate(catalog,reviewed,token)
            with self.assertRaisesRegex(ValueError,'unreviewed'):
                self.activate(catalog,self.changed(),result.next_snapshot)
        self.assertEqual(self.token('b'),preserved)
        self.assertEqual(self.token(),result.next_snapshot)

    def test_tiny_but_perfect_overlap_cannot_replace_full_snapshot(self):
        partial=self.create('partial',self.xyz[:26],self.words[:26])
        token=self.token()
        with SubmapCatalog(self.db) as catalog:
            with self.assertRaisesRegex(NoFeatureMatch,'insufficient shared geometry'):
                self.activate(catalog,partial,token)
        self.assertEqual(self.token(),token)
