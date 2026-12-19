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
            good.write_text('#include <stdio.h>\nint as_test(void){return puts("abi");}\n')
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

    def test_real_linux_sdk_rejects_dynamic_cpp_runtime_even_below_symbol_cap(self):
        import platform
        import runpy
        check=runpy.run_path(str(SCRIPT))['check_linux_runtime']
        if platform.system()!='Linux':
            self.assertIsNone(check(Path('not-a-linux-artifact')))
            return
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'provider.c').write_text('int sdkdep(void){return 1;}\n')
            (root/'provider.map').write_text('GLIBCXX_3.4.29 { global: sdkdep; };\n')
            (root/'client.c').write_text('#include <stdio.h>\nextern int sdkdep(void); int x(void){return sdkdep()+puts("x");}\n')
            cc=['cc','-fPIC','-shared']
            subprocess.run([*cc,'-Wl,-soname,libstdc++.so.6','-Wl,--version-script='+str(root/'provider.map'),
                            str(root/'provider.c'),'-o',str(root/'libstdc++.so.6')],check=True,capture_output=True)
            subprocess.run([*cc,str(root/'client.c'),'-L'+str(root),'-l:libstdc++.so.6',
                            '-o',str(root/'sdk.so')],check=True,capture_output=True)
            with self.assertRaisesRegex(ValueError,'external libstdc\+\+'):
                check(root/'sdk.so')


    def test_real_linux_sdk_separates_c_exports_from_internal_symbols(self):
        import platform
        import runpy
        if platform.system()!='Linux':
            self.assertIsNone(runpy.run_path(str(SCRIPT))['check_linux_runtime'](Path('non-linux')))
            return
        check=runpy.run_path(str(SCRIPT))['check_linux_runtime']
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'sdk.c').write_text('#include <stdio.h>\nint as_probe(void){return puts("abi");}\nint helper(void){return 7;}\n')
            target=root/'sdk.so'
            cc=['cc','-fPIC','-shared',str(root/'sdk.c'),'-o',str(target)]
            subprocess.run(cc,check=True,capture_output=True)
            with self.assertRaisesRegex(ValueError,'non-C ABI symbol'):
                check(target)
            script=ROOT/'Scripts'/'Validation'/'linux-sdk.exports'
            subprocess.run([*cc,'-Wl,--version-script='+str(script)],check=True,capture_output=True)
            self.assertEqual(check(target)['glibc'],'2.35')

    def test_release_linker_arguments_are_portable_under_nounset(self):
        import os
        import shutil
        shell=shutil.which('sh')
        self.assertIsNotNone(shell,'required POSIX shell unavailable')
        workflow=(ROOT/'.github/workflows/sdk-release-assets.yml').read_text()
        fragment=workflow.split('# Portable linker arguments:',1)[1].splitlines()[1:]
        script='\n'.join(fragment).split('# End portable linker arguments.',1)[0]
        script+='\nprintf "%s\\n" "$#"; if [ "$#" -gt 0 ]; then printf "%s\\n" "$1"; fi'
        for host in ('macOS','Windows','Linux'):
            with self.subTest(host=host):
                env=dict(os.environ,RUNNER_OS=host)
                output=subprocess.check_output([shell,'-uc',script],env=env,cwd=ROOT,text=True).splitlines()
                if host=='Linux':
                    self.assertEqual(output[0],'1')
                    self.assertIn('-static-libstdc++',output[1])
                    self.assertIn('-Wl,--exclude-libs,libstdc++.a', output[1])
                    self.assertIn('-DCMAKE_PROJECT_INCLUDE=$PWD/Scripts/Distribution/sdk-native-policy.cmake', workflow)
                    self.assertIn('-DAEROSPATIAL_RELEASE_EXPORT_LIST=$PWD/Scripts/Distribution/sdk-public-$surface.symbols', workflow)
                    policy = (ROOT/'Scripts/Distribution/sdk-native-policy.cmake').read_text()
                    self.assertIn('LINKER:--version-script,', policy)
                    for surface in ('legacy', 'current'):
                        symbols = (ROOT/f'Scripts/Distribution/sdk-public-{surface}.symbols').read_text().splitlines()
                        self.assertGreaterEqual(len(symbols), 100)
                        self.assertNotIn('as_*', symbols)
                else:
                    self.assertEqual(output,['0'])

    def test_project_license_must_exactly_match_the_pinned_source_blob(self):
        import hashlib
        import runpy
        check=runpy.run_path(str(SCRIPT))['check_project_license']
        revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        original=subprocess.check_output(['git','show',f'{revision}:LICENSE'],cwd=ROOT)
        target='share/licenses/aerospatial/LICENSE'
        meta={'path':target,'sha256':hashlib.sha256(original).hexdigest()}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            notice=root/target
            notice.parent.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError,'project LICENSE'):
                check(root,revision,meta)
            notice.write_bytes(original+b'\n')
            altered=dict(meta,sha256=hashlib.sha256(notice.read_bytes()).hexdigest())
            with self.assertRaisesRegex(ValueError,'project LICENSE'):
                check(root,revision,altered)
            notice.write_bytes(original)
            with self.assertRaisesRegex(ValueError,'project LICENSE'):
                check(root,revision,None)
            self.assertEqual(check(root,revision,meta),meta)

    def test_release_verification_rejects_an_archive_missing_the_project_license(self):
        import hashlib
        import io
        import json
        import runpy
        import tarfile
        sdk=runpy.run_path(str(SCRIPT))
        revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        original=subprocess.check_output(['git','show',f'{revision}:LICENSE'],cwd=ROOT)
        archive_name,manifest_name=sdk['names']()
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/archive_name
            with tarfile.open(archive,'w:gz') as packed:
                member=tarfile.TarInfo('readme.txt')
                member.size=4
                packed.addfile(member,io.BytesIO(b'test'))
            system,cpu=sdk['host']()
            document=dict(schema=sdk['SCHEMA'],release_tag='native-sdk-release',revision=revision,
                abi_minor=6,platform=system,architecture=cpu,archive=archive_name,
                archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),library_sha256='c'*64,
                project_license={'path':'share/licenses/aerospatial/LICENSE',
                                 'sha256':hashlib.sha256(original).hexdigest()})
            payload=json.dumps(document).encode()
            (root/manifest_name).write_bytes(payload)
            with self.assertRaisesRegex(ValueError,'project LICENSE'):
                sdk['verify'](root,('native-sdk-release',revision,hashlib.sha256(payload).hexdigest(),6),
                              root/'restored',root/'client')

    def test_macos_sdk_minimum_checks_actual_load_command_format(self):
        import io
        import runpy
        import struct

        floor = runpy.run_path(str(SCRIPT))["macho_macos_minimum"]

        def command(version=27 << 16, platform=1, tools=0):
            return struct.pack("<6I", 0x32, 24, platform, version, 27 << 16, tools)

        def macho(commands, cpu=0x0100000c, count=None, filetype=6):
            data = b"".join(commands)
            count = len(commands) if count is None else count
            return io.BytesIO(struct.pack("<8I", 0xfeedfacf, cpu, 0, filetype, count, len(data), 0, 0) + data)

        self.assertEqual(floor(macho([command()]), "arm64"), "27.0.0")
        legacy = struct.pack("<4I", 0x24, 16, 12 << 16, 26 << 16)
        for metadata in (command(13 << 16), command(26 << 16), command((27 << 16) + (1 << 8)),
                         command(28 << 16), legacy):
            with self.subTest(metadata=metadata), self.assertRaisesRegex(ValueError, r"must equal 27\.0\.0"):
                floor(macho([metadata]), "arm64")
        with self.assertRaisesRegex(ValueError, "architecture"):
            floor(macho([command()], cpu=0x01000007), "x86_64")
        for invalid in (macho([command(platform=2)]), macho([command(tools=1)]),
                        macho([command(), command()]), macho([command()], count=0),
                        macho([command()], cpu=0x01000007), macho([command()], filetype=2),
                        io.BytesIO(macho([command()]).getvalue()[:-1])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                floor(invalid, "arm64")

    def test_notice_matrix_refuses_missing_platform_artifacts(self):
        import runpy
        gate=runpy.run_path(str(SCRIPT))['verify_notice_matrix']
        legacy='a'*40
        candidate='b'*40
        with TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'old').mkdir()
            (root/'new').mkdir()
            with self.assertRaisesRegex(ValueError,'exact three platform packages'):
                gate(root,legacy,candidate)
