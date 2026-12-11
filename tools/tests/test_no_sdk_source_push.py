"""no_sdk_source.py on push: every pushed ref is checked, not only HEAD (HQ 2026-12-11, review of ebca49ca).

Before, .githooks/pre-push ran the check on HEAD only, so `git push origin side` from a clean main published a branch
carrying SDK source. Throwaway repos only, no GIT_* inherited, hooks off except the one real-push test.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import no_sdk_source as nss  # noqa: E402

BASE = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
ENV = {**BASE, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.com', 'GIT_COMMITTER_NAME': 't',
       'GIT_COMMITTER_EMAIL': 't@example.com'}


class PushedRefsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git('init', '-q', '-b', 'main')
        self.add('server/app.py', 'from foundation.core.config import config\n')

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', *args], cwd=self.repo, env=ENV, check=True,
                       capture_output=True)

    def add(self, path, text):
        p = Path(self.repo) / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        self.git('add', path)
        self.git('commit', '-q', '-m', f'add {path}')

    def sha(self, rev):
        return subprocess.run(['git', 'rev-parse', rev], cwd=self.repo, env=ENV, check=True, capture_output=True,
                              text=True).stdout.strip()

    def side_branch_with_sdk_source(self):
        """main (HEAD) stays clean; branch `side` carries a copied SDK package. Returns side's sha."""
        self.git('checkout', '-q', '-b', 'side')
        self.add('server/foundation/core/config.py', 'x = 1\n')
        side = self.sha('side')
        self.git('checkout', '-q', 'main')
        self.assertEqual(nss.hits(self.repo), [])  # HEAD is clean: a HEAD-only check passes
        return side

    def test_pushing_a_non_head_branch_with_sdk_source_is_refused(self):
        """HQ 2026-12-11: the pre-push check read HEAD only, so `git push origin side` from main slipped past."""
        side = self.side_branch_with_sdk_source()
        line = f'refs/heads/side {side} refs/heads/side {"0" * 40}\n'
        out = subprocess.run([sys.executable, str(HERE.parent / 'no_sdk_source.py'), '--repo', self.repo, '--stdin-refs'],
                             input=line, capture_output=True, text=True, env=BASE)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn('refs/heads/side', out.stdout)

    def test_a_deleted_ref_is_skipped_and_a_clean_push_passes(self):
        side = self.side_branch_with_sdk_source()
        delete = f'(delete) {"0" * 40} refs/heads/side {side}\n'
        clean = f'refs/heads/main {self.sha("main")} refs/heads/main {"0" * 40}\n'
        self.assertEqual(nss.main(['--repo', self.repo, '--stdin-refs'], stdin_text=delete), 0)
        self.assertEqual(nss.main(['--repo', self.repo, '--stdin-refs'], stdin_text=clean), 0)

    def test_the_real_hook_refuses_a_push_of_a_non_head_branch(self):
        """End to end: git push runs this checkout's .githooks/pre-push, which must hand the ref lines to the check."""
        side = self.side_branch_with_sdk_source()
        tools = Path(self.repo) / 'tools'
        (tools / 'tests').mkdir(parents=True)
        for name in ('no_sdk_source.py', 'public_denylist.py'):
            (tools / name).write_text((HERE.parent / name).read_text())  # untracked: the hook runs tools/ from cwd
        (tools / 'tests' / 'test_ok.py').write_text('import unittest\n\n\nclass T(unittest.TestCase):\n'
                                                    '    def test_ok(self):\n        pass\n')
        remote = tempfile.TemporaryDirectory()
        self.addCleanup(remote.cleanup)
        subprocess.run(['git', 'init', '-q', '--bare', remote.name], env=ENV, check=True, capture_output=True)
        push = subprocess.run(['git', '-c', f'core.hooksPath={HERE.parents[1] / ".githooks"}', 'push', remote.name,
                               'side'], cwd=self.repo, env=ENV, capture_output=True, text=True)
        self.assertNotEqual(push.returncode, 0, push.stdout + push.stderr)
        self.assertIn('SDK source inside the app', push.stderr)
        ls = subprocess.run(['git', 'ls-remote', remote.name], env=ENV, capture_output=True, text=True)
        self.assertNotIn(side, ls.stdout)


if __name__ == '__main__':
    unittest.main()
