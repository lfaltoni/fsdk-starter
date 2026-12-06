"""Tests for tools/public_denylist.py (the PUBLIC repo's pre-push check). Run: python3 -m unittest discover tools/tests

Must-fail: a commit naming a private host (from the machine list) is refused, in the diff and in the message; so are a
Tailscale IP and a home path from the built-in list. Clean commits, already-pushed commits and deletes pass.
Stdlib only; each test builds a throwaway repo with a bare "origin" in a temp dir.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'public_denylist.py'
ZERO = '0' * 40
HOST = 'air' + 'box2'  # a private host name, built so this file never holds it whole


class DenylistTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.remote, self.repo = root / 'origin.git', root / 'work'
        self.listfile = root / 'denylist'
        self.listfile.write_text(f'# private hosts\n\\b{HOST[:-1]}\\d*\\b\n')
        # A hook run from a worktree exports GIT_DIR (and friends); the throwaway repos must not inherit them.
        base = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        self.env = {**base, 'PUBLIC_DENYLIST': str(self.listfile), 'GIT_AUTHOR_NAME': 't',
                    'GIT_AUTHOR_EMAIL': 't@example.com', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.com'}
        self.git_in(root, 'init', '-q', '--bare', str(self.remote))
        self.git_in(root, 'init', '-q', '-b', 'main', str(self.repo))
        self.git('remote', 'add', 'origin', str(self.remote))
        self.base = self.commit('README.md', 'hello\n', 'first')
        self.git('push', '-q', 'origin', 'main')

    def tearDown(self):
        self.tmp.cleanup()

    def git_in(self, cwd, *args):
        return subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', *args], cwd=cwd, env=self.env,
                              capture_output=True, text=True, check=True).stdout.strip()

    def git(self, *args):
        return self.git_in(self.repo, *args)

    def commit(self, name, text, msg):
        (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / name).write_text(text)
        self.git('add', name)
        self.git('commit', '-q', '-m', msg)
        return self.git('rev-parse', 'HEAD')

    def push_check(self, local, remote_sha):
        line = f'refs/heads/main {local} refs/heads/main {remote_sha}\n'
        return subprocess.run([sys.executable, str(SCRIPT), 'origin', str(self.remote)], input=line, cwd=self.repo,
                              env=self.env, capture_output=True, text=True)

    def test_clean_commit_passes(self):
        sha = self.commit('a.txt', 'nothing private here, version 10.4.2\n', 'docs: plain words')
        r = self.push_check(sha, self.base)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_private_host_in_diff_is_refused(self):  # must-fail
        sha = self.commit('tools/heavy.sh', f'# one job at a time on {HOST}\n', 'chore: lock')
        r = self.push_check(sha, self.base)
        self.assertEqual(r.returncode, 1)
        self.assertIn('machine list', r.stderr)
        self.assertIn('tools/heavy.sh', r.stderr)

    def test_private_host_in_message_is_refused(self):  # must-fail
        sha = self.commit('a.txt', 'x\n', f'chore: runs on {HOST}')
        r = self.push_check(sha, self.base)
        self.assertEqual(r.returncode, 1)
        self.assertIn('message', r.stderr)

    def test_builtin_patterns_need_no_machine_list(self):  # must-fail without the machine file
        self.env['PUBLIC_DENYLIST'] = str(Path(self.tmp.name) / 'missing')
        for text in ('ip 100.101.1.2\n', 'see /home/someone/GitHub/x\n', 'host box.tail0a1b2c.ts.net\n'):
            with self.subTest(text=text):
                sha = self.commit('b.txt', text, 'add')
                r = self.push_check(sha, self.base)
                self.assertEqual(r.returncode, 1, text)
                self.assertIn('no machine list', r.stderr)

    def test_new_branch_scans_only_unpushed_commits(self):
        self.git('checkout', '-q', '-b', 'feat')
        sha = self.commit('c.txt', f'{HOST}\n', 'add')
        r = subprocess.run([sys.executable, str(SCRIPT), 'origin', 'x'], input=f'refs/heads/feat {sha} refs/heads/feat {ZERO}\n',
                           cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr.count('public-denylist: '), 2, r.stderr)  # one hit + the summary line

    def test_delete_and_already_pushed_pass(self):
        r = self.push_check(ZERO, self.base)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.push_check(self.base, self.base)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_range_mode(self):
        self.commit('d.txt', f'{HOST}\n', 'add')
        r = subprocess.run([sys.executable, str(SCRIPT), '--range', 'origin/main..HEAD'], cwd=self.repo, env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)


if __name__ == '__main__':
    unittest.main()
