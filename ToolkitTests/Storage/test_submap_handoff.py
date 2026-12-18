"""Candidate-only RGB-D handoff through the actual camera worker and catalog."""
import io
import json
from pathlib import Path
from time import perf_counter_ns
import unittest
from types import SimpleNamespace

import cv2
import numpy as np
from ToolkitTests.Spatial import test_p2_camera_checkpoint as camera_tests
from aerospatial_tools.camera_stream import serve
from aerospatial_tools.camera_checkpoint import CameraCheckpoint
from aerospatial_tools.landmark_search import rgbd_features
from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.submap_catalog import SubmapCatalog


class SubmapHandoffTests(unittest.TestCase):
    def setUp(self):
        fixture=camera_tests.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture=fixture
        self.root=fixture.root
        self.addCleanup(cv2.setNumThreads,cv2.getNumThreads())
        cv2.setNumThreads(1)
        self.catalog=self.root/'verified-submaps.sqlite3'
        self.image=fixture.image
        self.depth=np.full(self.image.shape,2.,np.float32)
        self.k=np.array([150.,150.,96.,64.])
        self.xyz,self.desc=rgbd_features(self.image,self.depth,self.k)
        self.assertTrue(len(self.xyz)>=24)
        self.add_map('saved',self.xyz)

    def add_map(self,name,points):
        db=self.root/(name+'.sqlite3')
        ids=[f'k{i:04d}' for i in range(len(points))]
        with MetricMap(db,'v1') as store:
            for n in (1,2):
                store.observe(n,dict(zip(ids,points)),descriptors=dict(zip(ids,map(bytes,self.desc))))
        with SubmapCatalog(self.catalog) as catalog:
            catalog.add(db,session_id=name,frame_id='frame-'+name,calibration='v1')

    def observation(self,name,*,stamp=None,cal='v1'):
        capture=perf_counter_ns()-30_000_000 if stamp is None else stamp
        np.savez(self.root/name,luma=self.image,depth_m=self.depth,intrinsics=self.k,
                 calibration=cal,clock_domain='host-monotonic',
                 exposure_ns=capture,receipt_ns=capture+1_000_000,uncertainty_ns=100_000)
        return capture

    def run_locate(self,lines):
        output=io.StringIO()
        with CameraCheckpoint(self.fixture.state) as checkpoint:
            if isinstance(lines,str):
                source=io.StringIO(lines)
            else:
                iterator=iter(lines(output))
                source=SimpleNamespace(readline=lambda _:next(iterator,''))
            serve(self.fixture.initial,self.root,source,output,checkpoint=checkpoint,
                  relocalization_catalog=self.catalog,relocalization_max_age_ns=2_000_000_000)
            final=checkpoint.load()
        return list(map(json.loads,output.getvalue().splitlines())),final

    def test_proposal_is_bound_to_verified_map_and_observation_without_reset(self):
        raw=self.catalog.read_bytes()
        capture=self.observation('probe.npz')
        (pose,proposal,next_pose),final=self.run_locate('one.npz\nlocate:probe.npz\ntwo.npz\n')
        self.assertEqual((pose['status'],proposal['status'],next_pose['status']),
                         ('accepted','relocalization-candidate','accepted'))
        self.assertEqual(proposal['segment'],1)
        self.assertEqual((proposal['session_id'],proposal['frame_id']),('saved','frame-saved'))
        self.assertEqual(proposal['exposure_ns'],str(capture))
        self.assertRegex(proposal['catalog_snapshot'],r'^[0-9a-f]{64}$')
        self.assertRegex(proposal['observation_sha256'],r'^[0-9a-f]{64}$')
        np.testing.assert_allclose(proposal['camera_position_m'],[0,0,0],atol=1e-8)
        self.assertEqual(final[0],2)
        self.assertEqual(final[2],next_pose)
        self.assertEqual(self.catalog.read_bytes(),raw)

    def test_stale_wrong_calibration_and_ambiguous_probes_never_publish_a_candidate(self):
        self.add_map('ambiguous',self.xyz+[1,0,0])
        self.observation('ambiguous.npz')
        self.observation('stale.npz',stamp=perf_counter_ns()-5_000_000_000)
        self.observation('wrong.npz',cal='unknown')
        result,final=self.run_locate('locate:stale.npz\nlocate:wrong.npz\nlocate:ambiguous.npz\n')
        self.assertEqual([r['status'] for r in result],['rejected']*3)
        self.assertRegex(result[0]['reason'],'stale')
        self.assertRegex(result[1]['reason'],'calibration')
        self.assertRegex(result[2]['reason'],'independent|ambiguous')
        self.assertIsNone(final)

    def test_exact_recheck_and_changed_observation_never_advance_checkpoint(self):
        capture=self.observation('probe.npz')
        def lines(out):
            yield 'locate:probe.npz\n'
            token=json.loads(out.getvalue().splitlines()[-1]).get('candidate_token','0'*64)
            request=f'verify-locate:{token}:probe.npz\n'
            yield request
            self.observation('probe.npz',stamp=capture+1)
            yield request
            yield 'one.npz\n'
        (proposal,verified,changed,next_batch),final=self.run_locate(lines)
        self.assertEqual(proposal['status'],'relocalization-candidate')
        self.assertEqual(verified['status'],'relocalization-candidate-verified')
        self.assertEqual(verified['candidate_token'],proposal['candidate_token'])
        self.assertEqual(changed['status'],'rejected')
        self.assertIn('changed',changed['reason'])
        self.assertEqual(final[0],1)
        self.assertEqual(final[2],next_batch)

    def test_added_ambiguous_map_invalidates_old_candidate(self):
        self.observation('probe.npz')
        def lines(out):
            yield 'locate:probe.npz\n'
            token=json.loads(out.getvalue().splitlines()[-1]).get('candidate_token','0'*64)
            self.add_map('conflicting',self.xyz+[2,0,0])
            yield f'verify-locate:{token}:probe.npz\n'
        (proposal,rejected),final=self.run_locate(lines)
        self.assertEqual(proposal['status'],'relocalization-candidate')
        self.assertEqual(rejected['status'],'rejected')
        self.assertRegex(rejected['reason'],'independent|ambiguous')
        self.assertIsNone(final)

    def test_unambiguous_catalog_expansion_also_invalidates_candidate(self):
        self.observation('probe.npz')
        def lines(out):
            yield 'locate:probe.npz\n'
            token=json.loads(out.getvalue().splitlines()[-1]).get('candidate_token','0'*64)
            rng=np.random.default_rng(123)
            self.add_map('nonmatching',rng.normal(size=self.xyz.shape))
            yield f'verify-locate:{token}:probe.npz\n'
            yield 'locate:probe.npz\n'
        (old,rejected,fresh),final=self.run_locate(lines)
        self.assertEqual(fresh['status'],'relocalization-candidate')
        self.assertEqual(fresh['session_id'],old['session_id'])
        self.assertNotEqual(fresh['catalog_snapshot'],old['catalog_snapshot'])
        self.assertEqual(rejected['status'],'rejected')
        self.assertIn('changed',rejected['reason'])
        self.assertIsNone(final)

    def test_missing_or_damaged_catalog_rejection_does_not_stop_the_worker(self):
        self.observation('probe.npz')
        def lines(out):
            yield 'locate:probe.npz\n'
            self.catalog.write_bytes(b'unreadable SQLite catalog')
            yield 'locate:probe.npz\n'
            self.catalog.unlink()
            yield 'locate:probe.npz\n'
            yield 'one.npz\n'
        (proposal,damaged,missing,next_batch),final=self.run_locate(lines)
        self.assertEqual(proposal['status'],'relocalization-candidate')
        self.assertEqual([damaged['status'],missing['status']],['rejected']*2)
        self.assertIn('catalog',damaged['reason'])
        self.assertEqual(next_batch['status'],'accepted')
        self.assertEqual(final[0],1)
