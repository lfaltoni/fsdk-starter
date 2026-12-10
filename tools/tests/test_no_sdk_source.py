"""no_sdk_source.py: SDK source or an SDK symlink inside the app is refused; imports and pinned archives are not.

Throwaway repos only, with no GIT_* inherited (a hook exports GIT_DIR) and hooks off. The last test runs the check on
this repo itself (it must be clean).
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


class NoSdkSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git('init', '-q', '-b', 'main')
        self.add('server/app.py', 'from foundation.core.config import config\n')
        self.add('server/requirements.txt', 'foundation-sdk\n')
        self.add('frontend/package.json', '{"dependencies": {"fsdk-ts": "file:../vendor/fsdk/fsdk-ts-2.0.0.tgz"}}\n')
        self.add('vendor/fsdk/fsdk-ts-2.0.0.tgz', 'archive\n')

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', *args], cwd=self.repo, env=ENV, check=True,
                       capture_output=True)

    def add(self, path, text, commit=True):
        p = Path(self.repo) / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        self.git('add', path)
        if commit:
            self.git('commit', '-q', '-m', f'add {path}')

    def test_imports_requirements_and_pinned_archives_are_clean(self):
        self.assertEqual(nss.hits(self.repo), [])
        self.assertEqual(nss.main(['--repo', self.repo]), 0)

    def test_copied_foundation_package_is_refused(self):
        self.add('server/foundation/core/config.py', 'x = 1\n')
        found = nss.hits(self.repo)
        self.assertEqual(len(found), 1)
        self.assertIn('server/foundation/core/config.py', found[0])
        self.assertEqual(nss.main(['--repo', self.repo]), 1)

    def test_sdk_checkout_folder_is_refused(self):
        self.add('foundation-sdk/README.md', 'sdk\n')
        self.add('frontend/fsdk-ts/src/index.ts', 'export {}\n')
        self.assertEqual(len(nss.hits(self.repo)), 2)

    def test_symlink_to_the_sdk_is_refused(self):
        os.symlink('../foundation-sdk', Path(self.repo) / 'foundation-sdk-link')
        self.git('add', 'foundation-sdk-link')
        self.git('commit', '-q', '-m', 'link')
        found = nss.hits(self.repo)
        self.assertTrue(any('symlink to SDK source' in f for f in found), found)

    def test_fsdk_ts_spec_file_is_refused(self):
        self.add('frontend/src/table/spec/column-spec.schema.json', '{}\n')
        self.assertEqual(len(nss.hits(self.repo)), 1)

    def test_reads_the_committed_tree_not_the_index(self):
        """A push sends commits: a staged, uncommitted copy is not what is pushed; a committed one is."""
        self.add('server/foundation/core/config.py', 'x = 1\n', commit=False)
        self.assertEqual(nss.hits(self.repo), [])
        self.git('commit', '-q', '-m', 'copy')
        self.assertEqual(len(nss.hits(self.repo)), 1)

    def test_not_a_repo_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(nss.main(['--repo', d]), 2)

    def test_this_repo_is_clean(self):
        self.assertEqual(nss.hits(str(HERE.parents[1])), [])


if __name__ == '__main__':
    unittest.main()
