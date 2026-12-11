"""The frontend pins fsdk-ts as a git dependency at a full sha (HQ [T:fsdk-gate-gaps-1-4] gap 6, Leo 2026-12-11).

Before, frontend/package.json had "fsdk-ts": "file:../fsdk-ts" (an SDK checkout inside/beside the app, forbidden by
CLAUDE.md). The first test reads this repo's real frontend files; the rest feed tools/sdk_pins.py throwaway trees.
Run: python3 -m unittest discover -s tools/tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TOOL = REPO / 'tools' / 'sdk_pins.py'
SHA = 'a' * 40
GOOD = f'git+https://github.com/lfaltoni/fsdk-ts.git#{SHA}'


def run_tool(repo):
    return subprocess.run([sys.executable, str(TOOL), '--repo', str(repo)], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=60)


class RepoPinTest(unittest.TestCase):
    def test_this_repos_frontend_pins_fsdk_ts_to_a_sha(self):
        spec = json.loads((REPO / 'frontend' / 'package.json').read_text())['dependencies'].get('fsdk-ts', '')
        self.assertRegex(spec, r'^git\+https://github\.com/lfaltoni/fsdk-ts\.git#[0-9a-f]{40}$')
        r = run_tool(REPO)
        self.assertEqual(r.returncode, 0, r.stderr)


class SdkPinsToolTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'frontend').mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, spec, lock_root=None, resolved=None, extra=None):
        pkg = {'name': 'x', 'dependencies': {'fsdk-ts': spec, 'next': '^15.3.0'}}
        pkg.update(extra or {})
        (self.root / 'frontend' / 'package.json').write_text(json.dumps(pkg))
        lock = {'packages': {'': {'dependencies': {'fsdk-ts': spec if lock_root is None else lock_root}},
                             'node_modules/fsdk-ts': {'resolved': spec if resolved is None else resolved}}}
        (self.root / 'frontend' / 'package-lock.json').write_text(json.dumps(lock))
        wf = self.root / '.github' / 'workflows'
        wf.mkdir(parents=True, exist_ok=True)
        (wf / 'test.yml').write_text(f'env:\n  FSDK_REF: {SHA}\n')

    def assert_refused(self, needle):
        r = run_tool(self.root)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn(needle, r.stderr)

    def test_a_sha_pin_with_a_matching_lock_passes(self):
        self.write(GOOD)
        r = run_tool(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_old_file_path_is_refused(self):
        self.write('file:../fsdk-ts')
        self.assert_refused('"file:../fsdk-ts"')

    def test_link_branch_tag_short_sha_and_semver_are_refused(self):
        for spec in ('link:../fsdk-ts', 'git+https://github.com/lfaltoni/fsdk-ts.git#main',
                     'git+https://github.com/lfaltoni/fsdk-ts.git#v1.0.0', f'git+https://github.com/lfaltoni/fsdk-ts.git#{SHA[:12]}',
                     '^1.0.0', f'github:lfaltoni/fsdk-ts#{SHA}', f'git+https://github.com/someone/fsdk-ts.git#{SHA}'):
            with self.subTest(spec=spec):
                self.write(spec)
                self.assert_refused('must be')

    def test_a_lock_that_disagrees_is_refused(self):
        self.write(GOOD, resolved=f'git+https://github.com/lfaltoni/fsdk-ts.git#{"b" * 40}')
        self.assert_refused('resolves to')
        self.write(GOOD, lock_root='file:../fsdk-ts')
        self.assert_refused('root lists')

    def test_a_second_spec_elsewhere_is_refused(self):
        self.write(GOOD, extra={'overrides': {'fsdk-ts': 'file:../fsdk-ts'}})
        self.assert_refused('overrides')

    def test_the_server_job_must_pin_foundation_sdk_to_a_sha(self):
        self.write(GOOD)
        wf = self.root / '.github' / 'workflows' / 'test.yml'
        for text in ('env:\n  FSDK_REF: main\n', 'env:\n  FSDK_REF: 70d34c7\n', 'jobs: {}\n'):
            with self.subTest(text=text):
                wf.write_text(text)
                self.assert_refused('FSDK_REF')
        wf.unlink()
        self.assert_refused('test.yml unreadable')

    def test_no_fsdk_ts_at_all_is_refused(self):
        (self.root / 'frontend' / 'package.json').write_text(json.dumps({'dependencies': {}}))
        self.assert_refused('no fsdk-ts')


if __name__ == '__main__':
    unittest.main()
