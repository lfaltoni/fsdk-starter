"""The pre-push hook type-checks the frontend and refuses the push on a type error (HQ [T:fsdk-gate-gaps-1-4] gap 6).

Before, nothing type-checked frontend/src against the pinned fsdk-ts before a push (only `next build`, which no gate
ran). Each test runs a copy of the real .githooks/pre-push in a throwaway sandbox: the denylist, SDK-source and pin
tools are stubbed to pass, tools/tests holds one passing test, server tests are skipped on purpose, and
frontend/node_modules links to this checkout's (or the main checkout's) real install, so the real tsc runs.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / '.githooks' / 'pre-push'
BASE = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and not k.startswith('STARTER_')}
STUB = 'import sys\nsys.stdin.read()\n'
REF_LINE = f'refs/heads/main {"1" * 40} refs/heads/main {"0" * 40}\n'


def real_node_modules():
    """$STARTER_FRONTEND_NODE_MODULES, else this checkout's frontend/node_modules, else the main checkout's (a git
    worktree may have none of its own; the override lets a must-fail run on a parent worktree use a real install)."""
    if os.environ.get('STARTER_FRONTEND_NODE_MODULES'):
        return Path(os.environ['STARTER_FRONTEND_NODE_MODULES'])
    if (REPO / 'frontend' / 'node_modules' / '.bin' / 'tsc').exists():
        return REPO / 'frontend' / 'node_modules'
    common = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=REPO, env=BASE,
                            capture_output=True, text=True).stdout.strip()
    return Path(common).parent / 'frontend' / 'node_modules'


class PrePushFrontendTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=root, env=BASE, check=True, capture_output=True)
        (root / '.githooks').mkdir()
        shutil.copy(HOOK, root / '.githooks' / 'pre-push')
        (root / 'tools' / 'tests').mkdir(parents=True)
        for tool in ('public_denylist.py', 'no_sdk_source.py', 'sdk_pins.py'):
            (root / 'tools' / tool).write_text(STUB)
        (root / 'tools' / 'tests' / 'test_ok.py').write_text(
            'import unittest\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n')
        front = root / 'frontend'
        (front / 'src').mkdir(parents=True)
        (front / 'tsconfig.json').write_text(json.dumps({'compilerOptions': {'strict': True, 'noEmit': True},
                                                         'include': ['src/**/*']}))

    def tearDown(self):
        self.tmp.cleanup()

    def link_real_tsc(self):
        nm = real_node_modules()
        if not (nm / '.bin' / 'tsc').exists():
            self.fail(f'no tsc under {nm}: cd frontend && npm ci (this test must not skip silently)')
        (self.root / 'frontend' / 'node_modules').symlink_to(nm, target_is_directory=True)

    def push(self, **env):
        return subprocess.run(['sh', '.githooks/pre-push', 'origin', 'https://example.invalid/r.git'], cwd=self.root,
                              input=REF_LINE, text=True, capture_output=True, timeout=300,
                              env={**BASE, 'STARTER_SKIP_SERVER_TESTS': 'frontend hook test', **env})

    def test_a_frontend_type_error_blocks_the_push(self):
        self.link_real_tsc()
        (self.root / 'frontend' / 'src' / 'x.ts').write_text("export const n: number = 'a';\n")
        r = self.push()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('frontend type errors', r.stderr)

    def test_a_clean_frontend_lets_the_push_through(self):
        self.link_real_tsc()
        (self.root / 'frontend' / 'src' / 'x.ts').write_text('export const n: number = 1;\n')
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('type-checking frontend', r.stdout)

    def test_no_frontend_install_blocks_the_push(self):
        (self.root / 'frontend' / 'src' / 'x.ts').write_text('export const n: number = 1;\n')
        r = self.push()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('no frontend/node_modules/.bin/tsc', r.stderr)

    def test_a_skip_must_be_declared_with_a_reason(self):
        (self.root / 'frontend' / 'src' / 'x.ts').write_text("export const n: number = 'a';\n")
        r = self.push(STARTER_SKIP_FRONTEND_CHECKS='no node on this box')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('frontend type check SKIPPED: no node on this box', r.stderr)


if __name__ == '__main__':
    unittest.main()
