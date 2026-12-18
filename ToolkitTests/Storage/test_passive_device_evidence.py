"""H-04 offline test fixtures; no real hardware is exercised."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('passive_device_qualification',
    Path(__file__).resolve().parents[2]/'Scripts'/'qualification-passive-device.py')
kit=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(kit)


class AirPodsAcceptance(unittest.TestCase):
    def fixture(self):
        hold=[dict(time_ns=str(2**53+i*1_000_000_000),yaw_deg=-179 if i%2 else 179,
                   reference_yaw_deg=180,pitch_deg=2,reference_pitch_deg=1,
                   roll_deg=0,reference_roll_deg=0,physical_sample=True) for i in range(121)]
        start=int(hold[-1]['time_ns'])+1_000_000_000
        reconnect=[]
        for i in range(3):
            t=start+i*20_000_000_000
            reconnect.append(dict(loss_ns=str(t),mute_ns=str(t+500_000_000),
                reconnect_ns=str(t+3_000_000_000),fresh_orientation_ns=str(t+4_000_000_000),
                first_cue_ns=str(t+4_100_000_000),stale_cues=0))
        cues=[dict(expected=k,reported=k) for k in ('left','right','front','back','above','below') for _ in range(3)]
        return dict(schema='aerospatial.passive-airpods/1',physical_device=True,simulated=False,
            device_model='fixture only',app_commit='a'*40,raw_log_sha256='b'*64,
            independent_review='fixture is not hardware',blinded_listener=True,
            independent_orientation=True,stationary_hold=hold,reconnects=reconnect,direction_trials=cues)

    def test_wraparound_and_complete_coverage_do_not_attest_hardware(self):
        result=kit.audit_airpods(self.fixture())
        self.assertEqual(result['decision'],'observation-gates-met')
        self.assertFalse(result['attestation'])
        self.assertEqual(result['worst_drift_deg'],1)
        self.assertEqual(result['reconnect_trials'],3)

    def test_staleness_drift_gap_and_height_direction_fail_closed(self):
        for path,value in [
            (('reconnects',0,'stale_cues'),1),
            (('reconnects',0,'first_cue_ns'),str(2**53)),
            (('stationary_hold',50,'yaw_deg'),140),
            (('stationary_hold',40,'physical_sample'),False),
            (('direction_trials',12,'reported'),'below'),
        ]:
            doc=deepcopy(self.fixture())
            doc[path[0]][path[1]][path[2]]=value
            with self.subTest(path=path):
                self.assertNotEqual(kit.audit_airpods(doc)['decision'],'observation-gates-met')
        doc=self.fixture()
        del doc['stationary_hold'][20:26]
        self.assertNotEqual(kit.audit_airpods(doc)['decision'],'observation-gates-met')
        self.assertNotEqual(kit.audit_airpods(dict(self.fixture(),simulated=True))['decision'],'observation-gates-met')
