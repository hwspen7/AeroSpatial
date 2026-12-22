"""Apple collection input validation, including real platform refusal on this host."""
import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT=Path(__file__).resolve().parents[2]/'Scripts'/'Validation'/'collect-apple-accelerator.py'
spec=importlib.util.spec_from_file_location('apple_accelerator_collection',SCRIPT)
collector=importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)


def thermal(sequence):
    return b''.join(json.dumps({'monotonic_ns':str(t),'state':state}).encode('ascii')+b'\n'
                    for t,state in sequence)


class AppleAcceleratorCollectionTests(unittest.TestCase):
    def test_parse_real_format_requires_independent_chronology_and_reports_peak(self):
        values=thermal([(1,'nominal'),(200_000_001,'fair'),(400_000_001,'serious')])
        report=collector.thermal_summary(values,min_duration=.4,max_gap=.25)
        self.assertEqual(report,{'seconds':.4,'samples':3,'peak_thermal_state':'serious'})

    def test_reject_tampered_sample_duplicates_interruption_and_unknown_state(self):
        invalid=(b'{"monotonic_ns":"1","monotonic_ns":"2","state":"fair"}\n',
                 thermal([(1,'nominal'),(1,'fair')]),
                 thermal([(1,'nominal'),(600_000_001,'fair')]),
                 thermal([(1,'nominal'),(220_000_001,'low')]),
                 thermal([(1,'nominal'),(220_000_001,'nominal')])[:-1])
        for raw in invalid:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                collector.thermal_summary(raw,min_duration=.2,max_gap=.25)

    def test_toc_reports_exported_structure_without_calling_it_hardware_placement(self):
        raw=(b'<?xml version="1.0" ?><trace-toc><run number="1"><data>'
             b'<table schema="coreml-operations"/><table schema="time-profile"/>'
             b'</data></run></trace-toc>')
        self.assertEqual(collector.instrument_schemas(raw),('coreml-operations','time-profile'))
        for invalid in (b'<!DOCTYPE x [<!ENTITY a "abc">]><trace-toc>&a;</trace-toc>',
                        b'<trace-toc><run><data/></run></trace-toc>',
                        b'{"execution_device":"ANE"}'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                collector.instrument_schemas(invalid)

    def test_driver_and_platform_are_checked_before_creating_output(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            path=root/'thermal'
            args=['--seconds','1','--interval','.2','--output',str(path)]
            # Test always exercises a real subprocess, including negative
            # platform detection on cloud and early parameter checks on Apple.
            if platform.system()=='Darwin' and platform.machine()=='arm64':
                args[1]='0'
            run=subprocess.run([sys.executable,str(SCRIPT),'thermal',*args],cwd=root,
                               capture_output=True,text=True,timeout=10)
            self.assertEqual(run.returncode,2,run.stderr)
            self.assertRegex(run.stderr,'physical Apple Silicon|required duration')
            self.assertFalse(path.exists())

    def test_real_trace_inventory_refuses_symlink_and_detects_metadata_change(self):
        with TemporaryDirectory() as work:
            root=Path(work)/'candidate.trace'
            root.mkdir()
            data=root/'instrument-data'
            data.write_bytes(b'private measurement')
            first=collector._trace_members(root)
            data.write_bytes(b'another private measurement')
            self.assertNotEqual(first,collector._trace_members(root))
            # A hard-linked file is rejected even on systems where making a
            # symlink needs an elevated developer privilege.
            import os
            os.link(data,root/'linked')
            with self.assertRaisesRegex(ValueError,'alias'):
                collector._trace_members(root)
