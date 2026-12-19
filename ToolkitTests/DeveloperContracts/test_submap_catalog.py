"""Qualification of automatic submaps, session separation and durable retrieval."""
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
    from scipy.spatial.transform import Rotation
except ImportError as exc:
    raise unittest.SkipTest('requires mapping extras') from exc

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.submap_catalog import AmbiguousSubmap, NoFeatureMatch, SubmapCatalog, solve_features


class SubmapTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root=Path(root.name)
        self.catalog=self.root/'catalog.sqlite3'
        self.rng=np.random.default_rng(112845)
        self.xyz=self.rng.uniform([-1.5,-.8,1.4],[1.5,.8,2.7],(96,3))
        self.words=self.rng.integers(0,256,(96,32),np.uint8)
        cv2.setNumThreads(1)

    def seed(self,name,xyz=None,words=None, *, calibration='rig-v1', visits=2, reject=False):
        points=self.xyz if xyz is None else xyz
        features=self.words if words is None else words
        ids=[f'i{i:04}' for i in range(len(points))]
        path=self.root/(name+'.sqlite3')
        with MetricMap(path,calibration) as store:
            for t in range(1,visits+1):
                store.observe(t,dict(zip(ids,points)),descriptors=dict(zip(ids,map(bytes,features))))
            if reject:
                with store.db:
                    store.db.execute("INSERT INTO visual_review (time_ns,status) VALUES(2,'rejected')")
        return path

    def add(self,store,path,name,*,cell_m=2.,calibration='rig-v1'):
        return store.add(path,session_id=name,frame_id='first-frame-'+name,calibration=calibration,cell_m=cell_m)

    def test_persistent_cross_session_search_auto_partitions_and_recovers_only_correct_map(self):
        a=self.seed('a')
        b=self.seed('b',xyz=self.xyz+[10,0,0],words=self.rng.integers(0,256,(96,32),np.uint8))
        initial=a.read_bytes()
        with SubmapCatalog(self.catalog) as store:
            count,total=self.add(store,a,'a',cell_m=1.)
            self.assertEqual(count,96)
            self.assertGreater(total,1)
            self.add(store,b,'b',cell_m=1.)
        self.assertEqual(a.read_bytes(),initial)
        a.unlink()   # Imported sessions do not depend on an original DB path.
        before=self.catalog.read_bytes()
        with SubmapCatalog(self.catalog,read_only=True) as store:
            for seed in range(12):
                q=np.random.default_rng(seed)
                rotation=Rotation.random(random_state=q).as_matrix()
                position=q.uniform(-2,2,3)
                xyz=(self.xyz-position)@rotation+q.normal(0,.001,self.xyz.shape)
                result=store.query(20+seed,xyz,self.words,calibration='rig-v1')
                self.assertEqual((result.session_id,result.frame_id),('a','first-frame-a'))
                np.testing.assert_allclose(result.pose.position,position,atol=.004)
                self.assertLess(Rotation.from_matrix(result.pose.rotation@rotation.T).magnitude(),.005)
                self.assertGreaterEqual(result.agreeing_windows,1)
        self.assertEqual(self.catalog.read_bytes(),before)

    def test_two_independent_sessions_with_the_same_scene_never_choose_by_score(self):
        a=self.seed('a')
        b=self.seed('b',xyz=self.xyz+[8,1,0])
        with SubmapCatalog(self.catalog) as store:
            self.add(store,a,'a')
            self.add(store,b,'b')
            with self.assertRaisesRegex(AmbiguousSubmap,'multiple independent'):
                store.query(20,self.xyz,self.words,calibration='rig-v1')
            with self.assertRaisesRegex(NoFeatureMatch,'no catalog session'):
                store.query(20,self.xyz,self.words,calibration='another-rig')

    def test_alias_in_separated_cells_of_the_same_coordinate_frame_is_ambiguous(self):
        source=self.seed('two',xyz=np.vstack([self.xyz,self.xyz+[20,0,0]]),
                         words=np.vstack([self.words,self.words]))
        with SubmapCatalog(self.catalog) as store:
            self.add(store,source,'two')
            with self.assertRaises(AmbiguousSubmap):
                store.query(20,self.xyz,self.words,calibration='rig-v1')

    def test_alias_filtered_inside_another_session_still_blocks_a_winner(self):
        a=self.seed('a')
        b=self.seed('b',xyz=np.vstack([self.xyz,self.xyz+[.4,0,0]]),
                    words=np.vstack([self.words,self.words]))
        with SubmapCatalog(self.catalog) as store:
            self.add(store,a,'a',cell_m=4.)
            self.add(store,b,'b',cell_m=4.)
            with self.assertRaisesRegex(AmbiguousSubmap,'unresolved'):
                store.query(20,self.xyz,self.words,calibration='rig-v1')

    def test_partial_boundary_windows_can_agree_on_one_pose(self):
        # Query overlaps several cell halos. No coordinate rebase is allowed.
        a=self.seed('boundary')
        with SubmapCatalog(self.catalog) as store:
            self.add(store,a,'boundary',cell_m=1.25)
            result=store.query(20,self.xyz,self.words,calibration='rig-v1')
            self.assertGreater(result.agreeing_windows,1)
            np.testing.assert_allclose(result.pose.position,[0,0,0],atol=1e-8)

    def test_read_only_catalog_rejects_wrong_calibration_unverified_maps_and_repeat_ids(self):
        a=self.seed('a')
        unverified=self.seed('pending',reject=True)
        one_visit=self.seed('single',visits=1)
        with SubmapCatalog(self.catalog) as store:
            for candidate in (unverified,one_visit):
                with self.assertRaisesRegex(ValueError,'landmark count'):
                    self.add(store,candidate,'unsafe')
            with self.assertRaisesRegex(ValueError,'calibration mismatch'):
                self.add(store,a,'bad',calibration='bad')
            self.add(store,a,'a')
            with self.assertRaisesRegex(ValueError,'already registered'):
                self.add(store,a,'a')
            self.assertEqual(store.db.execute('SELECT count(*) FROM map_session').fetchone()[0],1)

    def test_corruption_and_database_change_never_expose_pose(self):
        a=self.seed('a')
        with SubmapCatalog(self.catalog) as store:
            self.add(store,a,'a')
        changed=False
        def switch_catalog(*args):
            nonlocal changed
            if not changed:
                # Touch metadata with a second connection during verification.
                with contextlib.closing(sqlite3.connect(self.catalog)) as writer, writer:
                    writer.execute('UPDATE map_session SET reviewed=1')
                changed=True
            return solve_features(*args)
        with SubmapCatalog(self.catalog,read_only=True) as store:
            with patch('aerospatial_tools.submap_catalog.solve_features',switch_catalog):
                with self.assertRaisesRegex(ValueError,'changed during query'):
                    store.query(20,self.xyz,self.words,calibration='rig-v1')
            with self.assertRaisesRegex(ValueError,'checksum'):
                store.query(20,self.xyz,self.words,calibration='rig-v1')

    def test_combined_budget_is_enforced_on_import_without_partial_session(self):
        a=self.seed('a')
        b=self.seed('b')
        with SubmapCatalog(self.catalog) as store:
            self.add(store,a,'a',cell_m=100.)
            with patch('aerospatial_tools.submap_catalog._LANDMARKS',len(self.xyz)+10):
                with self.assertRaisesRegex(ValueError,'catalog capacity'):
                    self.add(store,b,'b',cell_m=100.)
            self.assertEqual(store.db.execute('SELECT id FROM map_session').fetchall(),[('a',)])
            with patch('aerospatial_tools.submap_catalog._CELLS',1):
                with self.assertRaisesRegex(ValueError,'window count|combined catalog work'):
                    self.add(store,b,'b',cell_m=100.)
            self.assertEqual(store.db.execute('SELECT id FROM map_session').fetchall(),[('a',)])

    def test_end_to_end_cli_with_metrics_and_read_only_catalog(self):
        image=self.rng.integers(0,256,(144,196),np.uint8)
        depth=np.full(image.shape,2.,np.float32)
        intrinsics=[160.,160.,98.,72.]
        path=self.root/'rgbd.sqlite3'
        with MetricMap(path,'rig-v1') as m:
            m.rgbd(1,image,depth,intrinsics)
            m.rgbd(2,image,depth,intrinsics)
        frame=self.root/'obs.npz'
        np.savez(frame,luma=image,depth_m=depth,intrinsics=intrinsics)
        cli=[sys.executable,'-m','aerospatial_tools.submap_catalog']
        def run(*args):
            child=subprocess.run([*cli,*map(str,args)],capture_output=True,text=True,timeout=15,check=True)
            return json.loads(child.stdout)
        added=run('add',self.catalog,path,'--session','rgbd','--frame','independent-origin','--calibration','rig-v1')
        self.assertGreater(added['landmarks'],30)
        before=self.catalog.read_bytes()
        candidate=run('query',self.catalog,frame,'--calibration','rig-v1','--time-ns','9007199254740999')
        self.assertEqual(candidate['frame_id'],'independent-origin')
        self.assertEqual(candidate['time_ns'],'9007199254740999')
        np.testing.assert_allclose(candidate['position_m'],[0,0,0],atol=1e-8)
        self.assertEqual(self.catalog.read_bytes(),before)
