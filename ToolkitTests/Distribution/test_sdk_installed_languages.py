"""Modern release consumers may only run on digest-pinned install trees."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/'Scripts'/'qualify-sdk-abi.py'


class SDKInstalledLanguages(unittest.TestCase):
    def invoke(self,*args):
        return subprocess.run([sys.executable,SCRIPT,*args,'--installed-languages'],
                              cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},text=True,
                              capture_output=True,timeout=10)

    def test_pin_mismatch_prevents_all_language_loading(self):
        paths={'Linux':'lib/libaerospatial_sdk.so','Darwin':'lib/libaerospatial_sdk.dylib',
               'Windows':'bin/aerospatial_sdk.dll'}
        with TemporaryDirectory() as temp:
            root=Path(temp)
            library=root/paths[platform.system()]
            library.parent.mkdir()
            library.write_bytes(b'not a native shared library')
            result=self.invoke('--pinned-install-tree','6','a'*64,str(root))
            self.assertEqual(result.returncode,1,result.stderr)
            report=json.loads(result.stdout)[0]
            self.assertIn('mismatch before loading',report['error'])
            self.assertNotIn('installed_language_contracts',report)

    def test_installed_languages_refuses_bare_library_argument(self):
        result=self.invoke('--artifact','6','placeholder')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('requires a digest-pinned install tree',result.stderr)
