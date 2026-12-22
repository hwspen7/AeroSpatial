import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from aerospatial_tools.Observation.offline_sparse_bundle import (
    State, projection, initialize, observations, rays, solve, training_set)
from aerospatial_tools.Observation.offline_global_map import transfer_original, run, write_points
from aerospatial_tools.Observation.offline_global_loops import verify, pair_geometry, epipolar
from aerospatial_tools.Observation.offline_global_review import (
    heldout, graph_count, related_position, rotation_check, adaptive_checks, local_checks)


class GlobalFlightTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(433)
        self.xyz = self.rng.uniform([-3, -2, 6], [3, 2, 10], (180, 3))
        self.c = np.zeros((7, 3))
        self.c[:, 0] = np.linspace(-.9, .9, 7)
        self.r = np.tile(np.eye(3), (7, 1, 1))
        self.state = State(self.r, self.c, np.array([480., .015, -.01]), np.array([320., 240.]))
        self.rows = []
        for i in range(7):
            uv, _ = projection(self.state, np.full(180, i), self.xyz)
            self.rows.append(np.c_[np.arange(180), uv])
        self.mask = np.arange(7) % 3 != 0

    def test_projection_jacobian_and_rays(self):
        i = np.arange(7)
        uv, depth, jc, jp = projection(self.state, i, self.xyz[:7], True)
        d = rays(self.state, i, uv)
        expected = self.xyz[:7]-self.c
        np.testing.assert_allclose(d, expected/np.linalg.norm(expected, axis=1)[:,None], atol=1e-8)
        for j, delta in enumerate(np.eye(12)*1e-7):
            r = Rotation.from_rotvec(delta[:3]).as_matrix()@self.r
            s = State(r, self.c+delta[3:6], self.state.lens+delta[6:9], self.state.principal)
            actual, _ = projection(s, i, self.xyz[:7]+delta[9:])
            np.testing.assert_allclose((actual-uv)/1e-7, np.concatenate((jc,jp),2)[:,:,j], atol=.0001)

    def test_joint_solution_descends_and_preserves_depth(self):
        i, j, uv = observations(self.rows)
        x = initialize(self.state, i, j, uv)
        np.testing.assert_allclose(x, self.xyz, atol=1e-6)
        guess = State(self.r, self.c+self.rng.normal(0,.01,self.c.shape),
                      np.array([480.,0,0]),self.state.principal)
        out, pts, score = solve(guess, x, i, j, uv, (self.r,self.c,480.), self.mask)
        self.assertLess(score[-1], score[0]*.01)
        self.assertTrue(np.all(np.diff(score) < 0))
        self.assertTrue(np.all(projection(out, i, pts[j])[1] > 0))

    def test_impossible_start_and_unobserved_points(self):
        i, j, uv = observations(self.rows)
        for xyz in (-self.xyz, np.vstack((self.xyz,self.xyz[:1]))):
            with self.assertRaises(ValueError):
                solve(self.state, xyz, i,j,uv,(self.r,self.c,480.), self.mask)

    def test_test_id_mutation_never_changes_fit(self):
        before = training_set(self.state,self.rows,1,4)
        self.assertEqual(heldout(self.state,self.rows)['passed'],1)
        self.rows[3][::3,1] += 20
        after = training_set(self.state,self.rows,1,4)
        for a,b in zip(before,after):
            np.testing.assert_array_equal(a,b)
        self.assertEqual(heldout(self.state,self.rows)['passed'],0)

    def test_temporal_holdout_and_connectivity(self):
        q = local_checks(self.state,self.rows,(480,640),[])
        self.assertEqual(q['components'],1)
        self.assertEqual(q['passed'],5)
        self.assertEqual(graph_count(5,[(0,1),(2,3)]),3)
        a = adaptive_checks(self.state,self.rows,(480,640),np.arange(7)*.2)
        self.assertEqual(a['passed'],5)

    def test_pure_rotation_cannot_create_scale(self):
        s = State(self.r,np.zeros_like(self.c),self.state.lens,self.state.principal)
        same = [self.rows[3]]*7
        self.assertEqual(heldout(s,same)['passed'],0)
        row = rotation_check(s,same,0,(480,640))
        self.assertTrue(row['accepted'])
        self.assertEqual(row['translation_observed'],0)

    def test_bad_loop_rolls_back_whole_batch(self):
        x = self.rows[0][:,1:]
        y = self.rows[-1][:,1:].copy()
        _, errors, valid = pair_geometry(self.state, 0,6,x,y)
        self.assertTrue(valid.all())
        self.assertLess(errors.max(),1e-5)
        link = (dict(a=0,b=6),x,y.copy(),None)
        self.assertTrue(verify(self.state,[link]))
        y[::3,1] += 20
        self.assertFalse(verify(self.state,[link,(dict(a=0,b=6),x,y,None)]))
        self.assertEqual(link[0]['reason'],'batch-rollback')

    def test_telemetry_screen_is_never_independent(self):
        q = related_position(self.state,self.mask,self.c)
        self.assertEqual((q['passed'],q['independent']),(1,0))
        biased = self.c.copy()
        biased[~self.mask,2] += .6
        self.assertEqual(related_position(self.state,self.mask,biased)['passed'],0)

    def test_legacy_evidence_keeps_single_view_and_rejects_mismatch(self):
        poses = [dict(frame=i,landmark_ids=[0],pixels=[self.rows[i][0,1:].tolist()]) for i in range(2)]
        poses[0]['landmark_ids'].append(1)
        poses[0]['pixels'].append([10.,10.])
        src = dict(source_sha256='flight',components=[dict(landmarks=[[],[]],poses=poses)])
        data = dict(digest='flight',frames=[0,1])
        result = transfer_original(self.state,data,src)
        self.assertEqual(result[0]['reason'],'provisional')
        self.assertEqual(result[1]['reason'],'insufficient-views')
        with self.assertRaises(ValueError):
            transfer_original(self.state,dict(data,digest='other'),src)
        poses[1]['landmark_ids'] = [0,0]
        with self.assertRaises(ValueError):
            transfer_original(self.state,data,src)

    def test_refuse_overwrite_or_corrupt_output(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            with self.assertRaises(FileExistsError):
                run(p,p)
            with self.assertRaises(ValueError):
                write_points(p/'bad.ply',np.array([[np.nan,0,0]]),np.ones((1,3)))
            self.assertFalse((p/'bad.ply').exists())

    def test_restore_measured_source_not_projected_guess(self):
        from aerospatial_tools.Observation.offline_global_map import validate_restoration
        from copy import deepcopy
        k = np.array([[480.,0.,320.],[0.,480.,240.],[0.,0.,1.]])
        old = dict(source_sha256='recording',components=[dict(landmarks=[[0.,0.,6.]],poses=[
            dict(frame=0,rotation=np.eye(3).tolist(),translation=[0.,0.,0.],pixels=[],landmark_ids=[]),
            dict(frame=5,rotation=np.eye(3).tolist(),translation=[-1.,0.,0.],
                 pixels=[[240.,240.]],landmark_ids=[0])])])
        new = deepcopy(old)
        new['components'][0]['poses'][0].update(pixels=[[320.,240.]],landmark_ids=[0])
        self.assertEqual(validate_restoration(old,new,k),1)
        new['components'][0]['poses'][0]['pixels'][0][0] += 2.
        with self.assertRaisesRegex(ValueError,'reproduce'):
            validate_restoration(old,new,k)
        new['components'][0]['poses'][1]['frame'] += 1
        with self.assertRaises(ValueError):
            validate_restoration(old,new,k)

    def test_extension_stores_both_pixels_without_mutating_the_patch(self):
        from unittest.mock import patch
        from aerospatial_tools.Observation import offline_multiview_map as mv
        k = np.array([[480.,0.,320.],[0.,480.,240.],[0.,0.,1.]])
        pts = self.xyz[:90]
        u = 480*pts[:,:2]/pts[:,2:]+[320,240]
        v = u-[480,0]/pts[:,2:]
        w = v-[480,0]/pts[:,2:]
        row = dict(first_frame=0,second_frame=1,status='relative',
                   nominal_relative_rotation=np.eye(3).tolist(),translation_unit_direction=[-1,0,0])
        archive = dict(points=pts[:60].tolist(),accepted=60,first_pixels=u[:60].tolist(),
                       second_pixels=v[:60].tolist())
        comp = mv.seed_component(row,archive)
        with patch.object(mv,'carry_tracks',return_value=(v[:60],w[:60])), \
             patch.object(mv,'_flow',return_value=(v[60:],w[60:],30)), \
             patch.object(mv,'checked_resection',return_value=(
                 np.eye(3),np.array([-2.,0,0]),np.ones(60,bool),0.)):
            self.assertTrue(mv.extend(comp,None,None,2,k))
        self.assertEqual(len(archive['second_pixels']),60)
        self.assertGreater(len(comp['landmarks']),60)
        self.assertEqual(comp['poses'][1]['landmark_ids'],comp['poses'][2]['landmark_ids'])
        np.testing.assert_allclose(comp['poses'][1]['pixels'][60],v[60])
        np.testing.assert_allclose(comp['poses'][2]['pixels'][60],w[60])

    def test_reject_improper_camera_rotation(self):
        i,j,uv = observations(self.rows)
        bad = State(-self.r,self.c,self.state.lens,self.state.principal)
        with self.assertRaisesRegex(ValueError,'invalid cameras'):
            solve(bad,self.xyz,i,j,uv,(self.r,self.c,480.),self.mask)

    def test_epipolar_error_both_directions(self):
        a = self.rows[0][:,1:]
        b = a.copy()
        b[:,0] += 7
        F = np.array([[0.,0.,0.],[0.,0.,1.],[0.,-1.,0.]])
        np.testing.assert_allclose(epipolar(a,b,F),0)
        b[:,1] += 3
        np.testing.assert_allclose(epipolar(a,b,F),3)

    def test_extended_tracks_require_new_endpoints_and_all_interior_views(self):
        from aerospatial_tools.Observation.offline_global_extension import review
        tracks = [[(i,self.rows[i][j,1:].copy()) for i in range(7)] for j in range(3)]
        tracks[1] = tracks[1][1:]
        tracks[2][3][1][0] += 5.
        items = review(self.state,tracks,1,5)
        self.assertEqual([x['reason'] for x in items],
                         ['extended','missing-sided-support','interior-transfer'])
        np.testing.assert_allclose(items[0]['xyz'],self.xyz[0],atol=1e-6)
