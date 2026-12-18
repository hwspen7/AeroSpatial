"""Native phone clock bridge tested against generated, explicitly synthetic inputs."""
import hashlib
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
import unittest

import numpy as np


class PhoneCaptureBridgeTests(unittest.TestCase):
    def setUp(self):
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root=Path(area.name)
        self.native=self.root/'fixture.clockcap'
        self.calibration=self.root/'calibration.json'
        self.output=self.root/'bridge'
        self.receipts=[8_006_000_000,8_021_000_000,8_040_000_000]
        self.sources=[1_000_000_000,1_010_000_000,1_020_000_000]
        self.hosts=[x+7_000_000_000 for x in self.sources]
        self.luma=bytes(range(256))
        self.native.write_bytes(b''.join(
            struct.pack('<8sQQQQQ',b'ASLCLOCK',receipt,source,i,16,16)+self.luma
            for i,(receipt,source) in enumerate(zip(self.receipts,self.sources),1)))
        point=lambda s,err=0:dict(source_ns=str(s),host_ns=str(s+7_000_000_000+err),uncertainty_ns=200)
        self.cal=dict(native_sha256=hashlib.sha256(self.native.read_bytes()).hexdigest(),
            schema='aerospatial.phone-capture-calibration/1',calibration='fixture-optics',
            source_clock='arkit-frame-clock',capture_id='fixture-capture',generation=2,drift_bound_ppm=10,
            timing_anchors=[point(990_000_000),point(1_030_000_000)],holdout=[point(1_005_000_000,65)])
        self.calibration.write_text(json.dumps(self.cal),encoding='utf-8')

    def run_bridge(self,check=True):
        return subprocess.run([sys.executable,'-m','aerospatial_tools.phone_capture_bridge',
            str(self.native),str(self.calibration),str(self.output)],check=check,text=True,
            capture_output=True,timeout=15)

    def test_independent_mapping_produces_exact_legacy_clip_and_receipt_is_not_exposure(self):
        self.run_bridge()
        from aerospatial_tools.camera_replay import _validate_capture_clock,read_clip
        output=self.output/'clip.asluma'
        frames=read_clip(output)
        self.assertEqual([frame[0] for frame in frames],self.receipts)
        self.assertEqual(frames[0][1].tobytes(),self.luma)
        with np.load(self.output/'timing.npz',allow_pickle=False) as timing:
            self.assertEqual(timing['exposure_ns'].tolist(),self.hosts)
            proof=json.loads((self.output/'clock.json').read_text())
            accepted,_=_validate_capture_clock(proof,clip_digest=hashlib.sha256(output.read_bytes()).hexdigest(),
                receipts=timing['receipt_ns'],exposures=timing['exposure_ns'],errors=timing['uncertainty_ns'],
                calibration='fixture-optics')
        self.assertFalse(accepted['hardware_attested'])

    def test_digest_and_holdout_corruption_do_not_publish_outputs(self):
        self.cal['holdout'][0]['host_ns']=str(int(self.cal['holdout'][0]['host_ns'])+2_000_000)
        self.calibration.write_text(json.dumps(self.cal),encoding='utf-8')
        rejected=self.run_bridge(check=False)
        self.assertNotEqual(rejected.returncode,0)
        self.assertIn('held-out',rejected.stderr)
        self.assertFalse(self.output.exists())
        self.native.write_bytes(self.native.read_bytes()+b'incomplete')
        rejected=self.run_bridge(check=False)
        self.assertNotEqual(rejected.returncode,0)
        self.assertFalse(self.output.exists())
