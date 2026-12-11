"""The pre-push hook runs server/tests and refuses the push when they fail (HQ [T:fsdk-gate-gaps] gap 1, 2026-12-11).

Before, nothing ran server/tests (the /uploads traversal and media-authz regression tests) before a push. Each test
runs a copy of the real .githooks/pre-push in a throwaway sandbox: the denylist and SDK-source tools are stubbed to
pass (sdk_pins too, and the frontend tsc is an `exit 0` stub), tools/tests holds one passing test, and server/tests
holds the test under study. No GIT_* is inherited.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / '.githooks' / 'pre-push'
BASE = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and not k.startswith('STARTER_')}
STUB = 'import sys\nsys.stdin.read()\n'
REF_LINE = f'refs/heads/main {"1" * 40} refs/heads/main {"0" * 40}\n'


class PrePushServerTestsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.root = root
        subprocess.run(['git', 'init', '-q'], cwd=root, env=BASE, check=True, capture_output=True)
        (root / '.githooks').mkdir()
        shutil.copy(HOOK, root / '.githooks' / 'pre-push')
        (root / 'tools' / 'tests').mkdir(parents=True)
        (root / 'tools' / 'public_denylist.py').write_text(STUB)
        (root / 'tools' / 'no_sdk_source.py').write_text(STUB)
        (root / 'tools' / 'sdk_pins.py').write_text('')
        tsc = root / 'frontend' / 'node_modules' / '.bin' / 'tsc'  # the frontend type check passes here (own test file)
        tsc.parent.mkdir(parents=True)
        tsc.write_text('#!/bin/sh\nexit 0\n')
        tsc.chmod(0o755)
        (root / 'tools' / 'tests' / 'test_ok.py').write_text(
            'import unittest\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n')
        (root / 'server' / 'tests').mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def server_test(self, body):
        (self.root / 'server' / 'tests' / 'test_x.py').write_text(f'def test_x():\n    {body}\n')

    def push(self, **env):
        return subprocess.run(['sh', '.githooks/pre-push', 'origin', 'https://example.invalid/r.git'], cwd=self.root,
                              input=REF_LINE, text=True, capture_output=True,
                              env={**BASE, 'STARTER_TEST_PYTHON': sys.executable, **env})

    def test_a_failing_server_test_blocks_the_push(self):
        """Gap 1: a broken server test (say the traversal guard reverted) must stop the push."""
        self.server_test('assert False')
        r = self.push()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('server/tests failed', r.stderr)

    def test_a_skip_must_be_declared_with_a_reason(self):
        """A skip is visible: STARTER_SKIP_SERVER_TESTS=<reason> passes and says so on stderr."""
        self.server_test('assert False')
        r = self.push(STARTER_SKIP_SERVER_TESTS='no venv on this box')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('server tests SKIPPED: no venv on this box', r.stderr)

    def test_passing_server_tests_let_the_push_through(self):
        self.server_test('assert True')
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('running server tests', r.stdout)


if __name__ == '__main__':
    unittest.main()
