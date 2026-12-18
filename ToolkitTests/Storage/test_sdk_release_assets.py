"""Validate release packaging and published-matrix source binding."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/'Scripts'/'Validation'/'qualify-sdk-release.py'


class SDKReleaseAssets(unittest.TestCase):
    def run_gate(self,*args):
        return subprocess.run([sys.executable,SCRIPT,*map(str,args)],cwd=ROOT,text=True,
                              capture_output=True,timeout=15)

    def test_empty_install_is_refused_before_publication(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            root=base/'sdk'
            root.mkdir()
            result=self.run_gate('bundle',root,base/'output','sdk-test','a'*40,6)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('installed SDK library is missing',result.stderr)
            self.assertFalse((base/'output').exists())

    def test_noncanonical_tags_digests_and_repository_are_rejected(self):
        with TemporaryDirectory() as tmp:
            for repo,revision,digest in (('not-a-repo','a'*40,'b'*64),
               ('hwspen7/AeroSpatial','branch','b'*64),('hwspen7/AeroSpatial','a'*40,'bad')):
                result=self.run_gate('published',repo,tmp,'--old','old',revision,digest,4,
                                     '--new','new','a'*40,'b'*64,6)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('invalid',result.stderr)

    def test_duplicate_archive_member_never_extracts(self):
        import importlib.util
        import io
        import tarfile
        spec=importlib.util.spec_from_file_location('sdk_release_archive',SCRIPT)
        sdk=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sdk)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/'candidate.tar.gz'
            with tarfile.open(archive,'w:gz') as packed:
                for _ in range(2):
                    member=tarfile.TarInfo('duplicate.txt')
                    member.size=4
                    packed.addfile(member,io.BytesIO(b'test'))
            with self.assertRaisesRegex(ValueError,'duplicate'):
                sdk.extract(archive,root/'output')
            self.assertFalse((root/'output').exists())

    def test_manifest_then_archive_are_pinned_before_probe(self):
        from hashlib import sha256
        import importlib.util
        import json
        spec=importlib.util.spec_from_file_location('sdk_release_pins',SCRIPT)
        sdk=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sdk)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive,manifest=sdk.names()
            (root/archive).write_bytes(b'not a native archive')
            document=dict(schema=sdk.SCHEMA,release_tag='native-sdk-release',revision='a'*40,
                          abi_minor=6,platform=sdk.host()[0],architecture=sdk.host()[1],
                          archive=archive,archive_sha256='b'*64,library_sha256='c'*64)
            payload=json.dumps(document).encode()
            (root/manifest).write_bytes(payload)
            for digest,message in (('f'*64,'manifest digest mismatch'),
                                   (sha256(payload).hexdigest(),'archive digest mismatch')):
                with self.assertRaisesRegex(ValueError,message):
                    sdk.verify(root,('native-sdk-release','a'*40,digest,6),root/'restored',root/'client')
                self.assertFalse((root/'restored').exists())

    def test_real_elf_symbol_needs_cannot_exceed_supported_linux_runtime(self):
        import platform
        import runpy
        sdk=runpy.run_path(str(SCRIPT))
        check=sdk['check_linux_runtime']
        if platform.system()!='Linux':
            self.assertIsNone(check(Path('not-a-linux-artifact')))
            return
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            compiler=['cc','-fPIC','-shared']
            good=root/'good.c'
            good.write_text('#include <stdio.h>\nint test(void){return puts("abi");}\n')
            subprocess.run([*compiler,str(good),'-o',str(root/'good.so')],check=True,capture_output=True)
            self.assertEqual(check(root/'good.so')['glibc'],'2.35')
            (root/'provider.c').write_text('int gated(void){return 1;}\n')
            (root/'client.c').write_text('#include <stdio.h>\nextern int gated(void); int test(void){return gated()+puts("abi");}\n')
            for version in ('GLIBC_2.43','GLIBCXX_3.4.40','CXXABI_1.3.16'):
                with self.subTest(version=version):
                    (root/'exports').write_text(version+' { global: gated; };\n')
                    subprocess.run([*compiler,str(root/'provider.c'),'-Wl,--version-script='+str(root/'exports'),
                                    '-o',str(root/'librequired.so')],check=True,capture_output=True)
                    target=root/'dependent.so'
                    subprocess.run([*compiler,str(root/'client.c'),'-L'+str(root),'-lrequired','-o',str(target)],
                                   check=True,capture_output=True)
                    with self.assertRaisesRegex(ValueError,re.escape(version)):
                        check(target)
