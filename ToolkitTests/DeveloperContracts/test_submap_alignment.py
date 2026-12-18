"""End-to-end alignment, scope validation, and independent adverse cases."""
import json
from pathlib import Path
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
from aerospatial_tools.submap_catalog import AmbiguousSubmap, NoFeatureMatch, SubmapCatalog
from aerospatial_tools.submap_alignment import align_sessions, _estimate


class SessionAlignmentTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root=Path(root.name)
        self.catalog=self.root/'frames.sqlite3'
        self.rng=np.random.default_rng(43211)
        self.xyz=self.rng.uniform(-.85,.85,(96,3))
        self.features=self.rng.integers(0,256,(96,32),np.uint8)
        cv2.setNumThreads(1)

    def populate(self,name,xyz,features,cal='rig-v4'):
        path=self.root/(name+'.db')
        ids=list(map(str,range(len(xyz))))
        with MetricMap(path,cal) as store:
            for stamp in (1,2):
                store.observe(stamp,dict(zip(ids,xyz)),descriptors=dict(zip(ids,map(bytes,features))))
        with SubmapCatalog(self.catalog) as store:
            store.add(path,session_id=name,frame_id='frame-'+name,calibration=cal,cell_m=5.)
        path.unlink()

    def test_shuffled_noisy_partial_overlap_rigid_se3_reversible_and_read_only(self):
        self.populate('source',self.xyz,self.features)
        for seed in range(8):
            rng=np.random.default_rng(seed)
            r=Rotation.random(random_state=rng).as_matrix()
            t=rng.uniform(-3,3,3)
            overlap=rng.choice(96,70,replace=False)
            common=self.xyz[overlap]@r.T+t+rng.normal(0,.001,(70,3))
            words=self.features[overlap].copy()
            words[:,0]^=3
            pts=np.vstack([common,rng.uniform(-1,1,(20,3))+t])
            desc=np.vstack([words,rng.integers(0,256,(20,32),np.uint8)])
            order=rng.permutation(len(pts))
            self.populate(f't{seed}',pts[order],desc[order])
            raw=self.catalog.read_bytes()
            with SubmapCatalog(self.catalog,read_only=True) as store:
                a=align_sessions(store,'source',f't{seed}')
                b=align_sessions(store,f't{seed}','source')
            self.assertEqual((a.source_frame,a.target_frame,a.calibration),('frame-source',f'frame-t{seed}','rig-v4'))
            self.assertEqual((a.source_snapshot,a.target_snapshot),(b.target_snapshot,b.source_snapshot))
            self.assertEqual((a.matches,a.inliers),(70,70))
            self.assertGreaterEqual(a.holdout_inliers,20)
            self.assertLess(a.holdout_rms_m,.003)
            mat=np.asarray(a.target_from_source)
            np.testing.assert_allclose(mat[:3,3],t,atol=.001)
            self.assertLess(Rotation.from_matrix(mat[:3,:3]@r.T).magnitude(),.003)
            np.testing.assert_allclose(mat@np.asarray(b.target_from_source),np.eye(4),atol=.0001)
            self.assertEqual(self.catalog.read_bytes(),raw)

    def test_mixed_consensus_scale_mirror_and_wrong_geometry(self):
        self.populate('source',self.xyz,self.features)
        for name,xyz in [('scale',self.xyz*1.25),('mirror',self.xyz*[-1,1,1]),
                         ('shuffle',self.xyz[::-1]),
                         ('alternate',self.xyz+np.repeat([[0,0,0],[.7,.2,.1]],48,axis=0))]:
            self.populate(name,xyz,self.features)
            with self.subTest(name=name), SubmapCatalog(self.catalog,read_only=True) as store:
                with self.assertRaises(NoFeatureMatch):
                    align_sessions(store,'source',name)

    def test_good_training_fit_does_not_overrule_failed_holdout(self):
        self.populate('source',self.xyz,self.features)
        order=sorted(range(96),key=lambda i: bytes(self.features[i]))
        poisoned=self.xyz.copy()
        poisoned[order[::3]] += [.45,.12,.18]
        self.populate('target',poisoned,self.features)
        with SubmapCatalog(self.catalog,read_only=True) as store:
            with self.assertRaisesRegex(NoFeatureMatch,'consensus'):
                align_sessions(store,'source','target')

    def test_repeated_descriptors_reject_in_both_directions_even_with_good_matches(self):
        self.populate('source',self.xyz,self.features)
        self.populate('duplicate',np.vstack([self.xyz,self.xyz[:20]+[.4,0,0]]),
                      np.vstack([self.features,self.features[:20]]))
        with SubmapCatalog(self.catalog,read_only=True) as store:
            for src,dst in [('source','duplicate'),('duplicate','source')]:
                with self.assertRaisesRegex(AmbiguousSubmap,'alternate'):
                    align_sessions(store,src,dst)

    def test_insufficient_spread_or_no_overlap(self):
        pts=self.xyz.copy()
        pts[:,1:]*=.002
        self.populate('line',pts,self.features)
        self.populate('line2',pts+[1,0,0],self.features)
        self.populate('other',self.xyz,self.rng.integers(0,256,(96,32),np.uint8))
        with SubmapCatalog(self.catalog,read_only=True) as store:
            for target in ('line2','other'):
                with self.assertRaises(NoFeatureMatch):
                    align_sessions(store,'line',target)

    def test_rejects_changed_snapshot_checksum_and_wrong_calibration(self):
        self.populate('source',self.xyz,self.features)
        self.populate('target',self.xyz,self.features)
        self.populate('wrong',self.xyz,self.features,'rig-v5')
        def mutate(*args):
            result=_estimate(*args)
            with SubmapCatalog(self.catalog) as writer, writer.db:
                writer.db.execute("UPDATE map_session SET digest=zeroblob(32) WHERE id='target'")
            return result
        with SubmapCatalog(self.catalog,read_only=True) as store:
            for dst,tolerance in [('source',.05),('missing',.05),('wrong',.05),('target',.17)]:
                with self.assertRaises(ValueError):
                    align_sessions(store,'source',dst,tolerance_m=tolerance)
            with patch('aerospatial_tools.submap_alignment._estimate',side_effect=mutate):
                with self.assertRaisesRegex(ValueError,'changed during'):
                    align_sessions(store,'source','target')
            with self.assertRaisesRegex(ValueError,'checksum'):
                align_sessions(store,'source','target')

    def test_cli_direction_and_repeatable_bytes(self):
        self.populate('one',self.xyz,self.features)
        self.populate('two',self.xyz+[.5,-.2,1.3],self.features)
        cmd=[sys.executable,'-m','aerospatial_tools.submap_alignment',str(self.catalog),
             '--source','one','--target','two']
        stdout=subprocess.check_output(cmd,text=True,timeout=20)
        self.assertEqual(stdout,subprocess.check_output(cmd,text=True,timeout=20))
        out=json.loads(stdout)
        np.testing.assert_allclose(np.asarray(out['target_from_source'])[:3,3],[.5,-.2,1.3],atol=1e-10)
        self.assertEqual((out['source_frame'],out['target_frame']),('frame-one','frame-two'))

    def test_sparse_false_correspondences_do_not_bias_proper_transform(self):
        r=Rotation.from_rotvec([.3,-.4,.2]).as_matrix()
        t=np.array([2.,1.,-.5])
        target=self.xyz@r.T+t
        order=sorted(range(96),key=lambda i: bytes(self.features[i]))
        target[np.array(order[:12])] += [.9,-.3,.5]  # 4 held and 8 fitting failures.
        self.populate('one',self.xyz,self.features)
        self.populate('two',target,self.features)
        with SubmapCatalog(self.catalog,read_only=True) as store:
            out=align_sessions(store,'one','two')
        self.assertEqual((out.matches,out.inliers,out.holdout_inliers),(96,84,28))
        mat=np.asarray(out.target_from_source)
        np.testing.assert_allclose(mat[:3,:3],r,atol=1e-10)
        np.testing.assert_allclose(mat[:3,3],t,atol=1e-10)

    def test_alignment_does_not_override_ambiguous_global_relocalization(self):
        self.populate('one',self.xyz,self.features)
        self.populate('two',self.xyz+[1.,.5,.2],self.features)
        with SubmapCatalog(self.catalog,read_only=True) as store:
            align_sessions(store,'one','two')
            with self.assertRaises(AmbiguousSubmap):
                store.query(30,self.xyz,self.features,calibration='rig-v4')

    def test_verified_aligned_union_preserves_target_points_and_distinct_nearby_landmarks(self):
        from aerospatial_tools.submap_alignment import aligned_map_view

        r=Rotation.from_rotvec([.31,-.42,.17]).as_matrix()
        t=np.array([2.,-.75,1.3])
        # A nonmatching descriptor at almost the same position must not get collapsed.
        self.populate('source',self.xyz,self.features)
        near=(self.xyz[90]@r.T+t)+[.0003,0,0]
        pts=np.vstack([self.xyz[:80]@r.T+t,near])
        features=np.vstack([self.features[:80],self.rng.integers(0,256,(1,32),np.uint8)])
        self.populate('target',pts,features)
        raw=self.catalog.read_bytes()
        with SubmapCatalog(self.catalog,read_only=True) as store:
            aligned=align_sessions(store,'source','target')
            out=aligned_map_view(store,'source','target',expected_source_snapshot=aligned.source_snapshot,
                                 expected_target_snapshot=aligned.target_snapshot)
        self.assertEqual(out['schema'],'aerospatial.aligned-map-view/1')
        self.assertEqual(out['frame_id'],'frame-target')
        self.assertFalse(out['tracking_authorized'])
        self.assertEqual(out['source_snapshot'],aligned.source_snapshot)
        self.assertEqual(out['target_snapshot'],aligned.target_snapshot)
        original=[row for row in out['points'] if row['target_index'] is not None]
        additions=[row for row in out['points'] if row['target_index'] is None]
        self.assertEqual((len(original),len(additions),out['duplicate_pairs']),(81,16,80))
        self.assertEqual(len({row['id'] for row in out['points']}),97)
        all_coords=np.array([row['xyz'] for row in out['points']])
        self.assertEqual(int((np.linalg.norm(all_coords-near,axis=1)<.001).sum()),2)
        self.assertEqual(sum(row['source_index'] is not None for row in original),80)
        command=[sys.executable,'-m','aerospatial_tools.submap_alignment',str(self.catalog),
                 '--source','source','--target','target','--aligned-view',
                 '--source-snapshot',aligned.source_snapshot,'--target-snapshot',aligned.target_snapshot]
        result=json.loads(subprocess.check_output(command,text=True,timeout=20))
        self.assertEqual(result['duplicate_pairs'],80)
        self.assertFalse(result['tracking_authorized'])
        rejected=subprocess.run([*command[:-1],'0'*64],capture_output=True,text=True,timeout=20)
        self.assertNotEqual(rejected.returncode,0)
        self.assertEqual(rejected.stdout,'')
        self.assertEqual(self.catalog.read_bytes(),raw)

    def test_aligned_map_view_rejects_stale_tokens_and_geometric_duplicate_conflicts(self):
        from aerospatial_tools.submap_alignment import aligned_map_view
        self.populate('source',self.xyz,self.features)
        target=self.xyz+[2.,.4,-.4]
        target[9]+=[.2,0,0]  # Reject a contradictory, mutually matching descriptor even when global fit succeeds.
        self.populate('target',target,self.features)
        raw=self.catalog.read_bytes()
        with SubmapCatalog(self.catalog,read_only=True) as store:
            out=align_sessions(store,'source','target')
            self.assertEqual(out.inliers,95)
            with self.assertRaisesRegex(ValueError,'snapshot changed'):
                aligned_map_view(store,'source','target',expected_source_snapshot='0'*64,
                                 expected_target_snapshot=out.target_snapshot)
            with self.assertRaisesRegex(ValueError,'conflicting'):
                aligned_map_view(store,'source','target',expected_source_snapshot=out.source_snapshot,
                                 expected_target_snapshot=out.target_snapshot)
        self.assertEqual(self.catalog.read_bytes(),raw)
