import runpy
from pathlib import Path
import unittest

MODULE=Path(__file__).resolve().parents[2]/'Scripts/Dependencies/verify.py'


class DependencyLockTests(unittest.TestCase):
    def test_parse_rejects_broad_unhashed_untrusted_inputs(self):
        functions=runpy.run_path(str(MODULE))
        parse=functions['locked_rows']
        digest='ab'*32
        self.assertEqual(parse(f'wheel==1.0 --hash=sha256:{digest}'),{('wheel','1.0'):{digest}})
        for text in ('wheel>=1.0','wheel==1.0',f'wheel @ https://bad.example/a --hash=sha256:{digest}',
                     f'wheel==1.0 --hash=sha256:{digest}\n--extra-index-url https://bad.example'):
            with self.assertRaises(ValueError):
                parse(text)

    def test_action_ref_is_not_a_commit_and_unreviewed_commit_is_rejected(self):
        functions=runpy.run_path(str(MODULE))
        verify=functions['verify_actions']
        commit='12'*20
        review={'actions/checkout':{'commit':commit,'source':'refs/tags/v4'}}
        template='permissions:\n  contents: write\njobs:\n  publish:\n    steps:\n      - uses: actions/checkout@'
        self.assertEqual(verify({'release.yml':template+commit},review),{'actions/checkout':commit})
        for ref in ('v4','main','34'*20):
            with self.assertRaises(ValueError):
                verify({'release.yml':template+ref},review)
    def test_isolated_backend_matches_both_platform_locks(self):
        scripts = runpy.run_path(str(MODULE))
        verify = scripts['verify_build_backend']
        read = lambda name: (MODULE.parent / name).read_text(encoding='utf-8')
        pyproject = (MODULE.parents[2] / 'pyproject.toml').read_text(encoding='utf-8')
        for profile in ('runtime', 'cuda'):
            rows = scripts['locked_rows'](read(profile + '.lock'))
            self.assertEqual(verify(pyproject, rows), dict(
                item for item in rows if item[0] == 'setuptools'))
            with self.assertRaises(ValueError):
                verify(pyproject.replace('setuptools==', 'setuptools>='), rows)

    def test_hosted_images_and_readable_actions_also_require_reviewed_pins(self):
        scripts = runpy.run_path(str(MODULE))
        image = 'swift:example'
        digest = 'sha256:' + 'ab' * 32
        commit = 'cd' * 20
        workflow = 'permissions:\n  contents: read\ncontainer: ' + image + '@' + digest
        workflow += '\nsteps:\n  - uses: actions/checkout@' + commit
        lock = dict(images={image: digest})
        actions = {'actions/checkout': {'commit': commit}}
        verify = scripts['verify_hosted_toolchains']
        self.assertEqual(verify({'ci.yml': workflow}, lock, actions), dict(images=lock['images'], actions_count=1))
        for unpinned in (workflow.replace('@' + digest, ''), workflow.replace(commit, 'v4')):
            with self.assertRaises(ValueError):
                verify({'ci.yml': unpinned}, lock, actions)

    def test_receipt_rejects_duplicate_and_unexpected_installed_metadata(self):
        verify = runpy.run_path(str(MODULE))['verify_installed_inventory']
        pinned = {'setuptools': {'version': '84.2.1'}, 'wheel': {'version': '0.48.0'}}
        rows = [['pip', '26.1'], ['setuptools', '84.2.1'], ['wheel', '0.48.0']]
        self.assertEqual(verify(rows, pinned)['setuptools'], '84.2.1')
        for extra in (['SETUPTOOLS', '65.5.0'], ['setuptools', '84.2.1'], ['other', '1']):
            with self.assertRaisesRegex(ValueError, extra[0].lower()):
                verify(rows + [extra], pinned)
        with self.assertRaisesRegex(ValueError, 'wheel'):
            verify(rows[:-1], pinned)
        with self.assertRaisesRegex(ValueError, 'wheel'):
            verify(rows[:-1] + [['wheel', '1']], pinned)
