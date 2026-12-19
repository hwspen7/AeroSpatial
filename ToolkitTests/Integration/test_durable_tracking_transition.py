"""Reopen an independently registered passive camera tracker without a reset."""
from hashlib import sha256
import io
import json
from types import SimpleNamespace
import sqlite3
import unittest

import numpy as np

from ToolkitTests.Storage.test_submap_handoff import SubmapHandoffTests
from aerospatial_tools.camera_checkpoint import CameraCheckpoint
from aerospatial_tools.camera_stream import serve


class DurableTrackingTransitionTests(unittest.TestCase):
    def setUp(self):
        fixture=SubmapHandoffTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture=fixture
        self.rig=fixture.fixture
        self.rotation,self.origin=fixture.anchor_batch()

    def read(self,output):
        return json.loads(output.getvalue().splitlines()[-1])

    def control(self,proposal,accepted,*,bias=None,velocity=None,gravity=None,perturb_holdout=False):
        references=[]
        for i,exposure in enumerate(accepted['exposure_ns']):
            pose=np.eye(4)
            pose[:3,:3]=self.rotation
            pose[:3,3]=self.origin+np.array([0.,(i-1)*.04,0.])
            if perturb_holdout and i==0:
                pose[0,3]+=.3
            references.append(dict(exposure_ns=exposure,body_to_map=pose.tolist()))
        proof=dict(schema='aerospatial.independent-tracking-state/1',units='meters-seconds-radians',
                   clock_domain='host-monotonic',calibration=proposal['calibration'],
                   session_id=proposal['session_id'],frame_id=proposal['frame_id'],
                   catalog_snapshot=proposal['catalog_snapshot'],anchor_token=proposal['anchor_token'],
                   gravity_map_m_s2=gravity or [0,0,-9.80665],velocity_map_m_s=velocity or [0,.4,0],
                   body_imu_bias=bias or [0,0,0,0,0,0],references=references)
        raw=json.dumps(proof,separators=(',',':')).encode()
        path=self.rig.root/'survey-state.json'
        path.write_bytes(raw)
        return 'apply-map-handoff:'+sha256(raw).hexdigest()+':'+path.name+'\n'

    def run_stream(self,feed,**options):
        output=io.StringIO()
        with CameraCheckpoint(self.rig.state) as checkpoint:
            iterator=iter(feed(output))
            source=SimpleNamespace(readline=lambda *_:next(iterator,''))
            serve(self.rig.initial,self.rig.root,source,output,checkpoint=checkpoint,
                  relocalization_catalog=self.fixture.catalog,relocalization_max_age_ns=10_000_000_000,
                  allow_map_handoff=True,**options)
            record=checkpoint.load_versioned()
        return output,record

    def test_accepted_state_is_durable_and_following_motion_uses_target_frame(self):
        def handoff(output):
            yield 'one.npz\n'
            accepted=self.read(output)
            yield 'map-anchor\n'
            proposal=self.read(output)
            request=self.control(proposal,accepted)
            yield request
            self.assertEqual(self.read(output)['transition'],'verified-map-state')
            yield request  # Replay is refused before generation or frame changes.
            self.assertEqual(self.read(output)['status'],'rejected')
        _,transition=self.run_stream(handoff)
        self.assertEqual((transition[0],transition[2]['frame']),(2,'frame-accepted-anchor'))

        output,recovered=self.run_stream(lambda _:iter(('two.npz\n',)),ready_event=True)
        ready,later=map(json.loads,output.getvalue().splitlines())
        self.assertEqual(ready['tracking_context']['frame_id'],'frame-accepted-anchor')
        self.assertEqual((later['status'],later['frame'],recovered[0]),('accepted','frame-accepted-anchor',3))
        self.assertEqual(recovered[2]['tracking_context'],transition[2]['tracking_context'])
        np.testing.assert_allclose(np.asarray(later['pose_matrices'])[0,:3,3],
                                   self.origin+[0,.04,0],atol=.003)

    def test_contradictory_external_velocity_keeps_original_tracker_and_checkpoint(self):
        def handoff(output):
            yield 'one.npz\n'
            accepted=self.read(output)
            yield 'map-anchor\n'
            proposal=self.read(output)
            yield self.control(proposal,accepted,velocity=[0,5,0])
            self.assertRegex(self.read(output)['reason'],'velocity')
            yield 'two.npz\n'
        output,record=self.run_stream(handoff)
        self.assertNotIn('tracking_context',record[2])
        self.assertEqual((self.read(output)['frame'],record[0]),('first-sensor-meters',2))

    def test_gravity_heldout_and_storage_permission_faults_allow_exact_retry(self):
        def handoff(output):
            yield 'one.npz\n'
            accepted=self.read(output)
            yield 'map-anchor\n'
            proposal=self.read(output)
            for evidence,reason in [(dict(gravity=[0,.5,-9.8]),'gravity'),
                                    (dict(bias=[.6,0,0,0,0,0]),'bias'),
                                    (dict(perturb_holdout=True),'held-out')]:
                yield self.control(proposal,accepted,**evidence)
                self.assertRegex(self.read(output)['reason'],reason)
                with CameraCheckpoint(self.rig.state,read_only=True) as frozen:
                    self.assertEqual(frozen.load_versioned()[0],1)
            request=self.control(proposal,accepted)
            gate=sqlite3.connect(self.rig.state)
            try:
                gate.execute("""CREATE TRIGGER handoff_storage_denied BEFORE INSERT ON camera_state
                                BEGIN SELECT RAISE(ABORT,'verified state storage denied'); END""")
                yield request
                self.assertIn('checkpoint commit failed',self.read(output)['reason'])
                self.assertEqual(gate.execute('SELECT generation FROM camera_state').fetchone(),(1,))
                gate.execute('DROP TRIGGER handoff_storage_denied')
            finally:
                gate.close()
            yield request
            self.assertEqual(self.read(output)['transition'],'verified-map-state')
        _,record=self.run_stream(handoff)
        self.assertEqual(record[0],2)
