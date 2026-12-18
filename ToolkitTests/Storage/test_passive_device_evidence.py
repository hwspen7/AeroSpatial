"""AirPods spatial audio offline test fixtures; no real hardware is exercised."""
from copy import deepcopy
import importlib.util
import json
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


class PassiveCameraOrientation(unittest.TestCase):
    def fixture(self):
        base=2**53
        metadata=[dict(time_ns=str(base+i*1_000_000_000//2),reported_deg=3,reference_deg=2,
                       physical_sample=True) for i in range(61)]
        return dict(schema='aerospatial.passive-camera-orientation/1',physical_device=True,simulated=False,
            device_model='fixture only',app_commit='c'*40,raw_log_sha256='d'*64,
            independent_review='fixture is not physical evidence',standard_output_disabled=True,
            independently_observed=True,output_events=0,stale_updates=0,observations=metadata)

    def test_passive_consistency_never_reports_powered_acceptance(self):
        report=kit.audit_passive_camera(self.fixture())
        self.assertEqual(report['decision'],'observation-gates-met')
        self.assertEqual(report['worst_static_error_deg'],1)
        self.assertFalse(report['attestation'])
        self.assertIsNone(report['powered_performance'])

    def test_any_output_stale_or_inconsistent_metadata_blocks_acceptance(self):
        for fields in (dict(standard_output_disabled=False),dict(output_events=1),dict(stale_updates=1),
                       dict(independently_observed=False)):
            self.assertNotEqual(kit.audit_passive_camera(dict(self.fixture(),**fields))['decision'],
                                'observation-gates-met')
        doc=self.fixture()
        doc['observations'][30]['reported_deg']=22
        self.assertNotEqual(kit.audit_passive_camera(doc)['decision'],'observation-gates-met')
        doc=self.fixture()
        del doc['observations'][20:26]
        self.assertNotEqual(kit.audit_passive_camera(doc)['decision'],'observation-gates-met')


class IPhoneEnduranceAcceptance(unittest.TestCase):
    def fixture(self):
        begin=2**53
        observations=[]
        for i in range(61):
            observations.append(dict(time_ns=str(begin+i*60_000_000_000),thermal_state='fair',
                battery_percent=95-i//4,charging=False,rss_mib=400,free_bytes=2**32,
                durable_records=i*12))
        trials=[]
        for i,kind in enumerate(('background-return','process-relaunch','storage-denial')):
            t=begin+(i+1)*600_000_000_000
            trials.append(dict(kind=kind,start_ns=str(t),recovered_ns=str(t+8_000_000_000),
                before_sha256='b'*64,recovered_sha256='b'*64,fresh_resume=True,
                duplicates=0,uncommitted_published=0))
        return dict(schema='aerospatial.iphone-endurance/1',physical_device=True,simulated=False,
                    device_model='fixture only',app_commit='e'*40,raw_log_sha256='f'*64,
                    independent_review='fixture is not actual hardware',os_version='unit-fixture',
                    sustained_local_capture=True,project_battery_budget_points=25,project_rss_limit_mib=640,
                    unexpected_exits=0,durable_corruptions=0,observations=observations,interruptions=trials)

    def test_endurance_fixture_represents_only_evidence_gate(self):
        report=kit.audit_iphone_endurance(self.fixture())
        self.assertEqual(report['decision'],'observation-gates-met')
        self.assertFalse(report['attestation'])
        self.assertEqual(report['duration_seconds'],3600)
        self.assertEqual(report['fresh_durable_records'],720)

    def test_rejects_thermal_battery_storage_and_checkpoint_discontinuities(self):
        cases=[
            ('observations',30,'thermal_state','serious'),
            ('observations',30,'charging',True),
            ('observations',45,'rss_mib',800),
            ('observations',40,'free_bytes',0),
            ('observations',60,'battery_percent',55),
            ('interruptions',0,'recovered_sha256','a'*64),
            ('interruptions',1,'duplicates',1),
            ('interruptions',2,'uncommitted_published',1),
            ('interruptions',1,'kind','background-return'),
        ]
        for collection,index,key,value in cases:
            doc=self.fixture()
            doc[collection][index][key]=value
            with self.subTest(key=key):
                self.assertNotEqual(kit.audit_iphone_endurance(doc)['decision'],'observation-gates-met')
        doc=self.fixture()
        del doc['observations'][20:24]
        self.assertNotEqual(kit.audit_iphone_endurance(doc)['decision'],'observation-gates-met')

    def test_app_trace_checks_exact_rows_and_refuses_simulator_or_partial_file(self):
        doc=self.fixture()
        schema='aerospatial.iphone-resource-trace/1'
        first=int(doc['observations'][0]['time_ns'])
        last=int(doc['observations'][-1]['time_ns'])
        rows=[dict(event='start',time_ns=str(first-1))]
        rows.extend(dict(row,event='sample') for row in doc['observations'])
        rows.append(dict(event='stop',time_ns=str(last+1)))
        def raw(source='ios-process',lines=rows):
            return b''.join(json.dumps(dict(row,schema=schema,source=source)).encode()+b'\n'
                            for row in lines)
        self.assertEqual(kit.bind_iphone_app_trace(raw(),doc),61)
        for value in (raw('simulator'),raw()[:-1],raw(lines=rows[:-1]),
                      raw(lines=[*rows[:32], rows[30], *rows[32:]]),
                      raw().replace(b'"event": "start"',b'"event":"start","event":"start"',1)):
            with self.assertRaises(ValueError):
                kit.bind_iphone_app_trace(value,doc)
        changed=deepcopy(doc)
        changed['observations'][6]['rss_mib']-=1
        with self.assertRaisesRegex(ValueError,'observations differ'):
            kit.bind_iphone_app_trace(raw(),changed)
