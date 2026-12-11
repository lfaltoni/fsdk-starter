#!/usr/bin/env python3
"""no_sdk_source.py: refuse a commit range or tree that carries Foundation SDK or fsdk-ts SOURCE inside this app.

Why: this repo is the template people (and their AI agents) build apps from. The SDKs are dependencies: an agent that
sees SDK code as project files patches it in place, and the app silently drifts from the SDK every other app uses
(fsdk-starter BACKLOG FSDK-DISTRIBUTION: "Add a check that fails if SDK source code appears in the repo"; CLAUDE.md).

A hit (any path in the committed tree of --rev, default HEAD, `git ls-tree -r`; what a push sends, not the index):
  - foundation-sdk source: a path with a `foundation/` package dir holding a known SDK area
    (`foundation/core/`, `foundation/auth/`, `foundation/users/`, `foundation/database/`), or any path under a
    folder named `foundation-sdk/`;
  - fsdk-ts source: any path under a folder named `fsdk-ts/`, or fsdk-ts's own spec file
    (`src/table/spec/column-spec.schema.json`);
  - a tracked symlink (mode 120000) whose target names foundation-sdk or fsdk-ts (the old "symlink the SDK in" setup).
Not a hit: imports of the SDK, `requirements.txt` / `package.json` entries, vendored release archives
(`vendor/fsdk/*.whl|*.tgz`, the DIST-PLAN pin layout).
Exit 0 clean, 1 a hit (each printed), 2 not a git repo. Run: python3 tools/no_sdk_source.py [--repo DIR] [--rev REV]
With --stdin-refs (what .githooks/pre-push passes) it reads git's ref lines on stdin ("<local ref> <local sha>
<remote ref> <remote sha>") and checks the tree of EVERY pushed local sha (a delete, local sha all zeros, is skipped),
not just HEAD: `git push origin side` from main must not slip past (HQ 2026-12-11). Without the flag it never reads
stdin (an agent or CI shell's open stdin would hang it) and checks --rev (default HEAD). Test: tools/tests/test_no_sdk_source.py.
"""

import argparse
import os
import re
import subprocess
import sys

SDK_PATH = re.compile(
    r'(?:^|/)foundation/(?:core|auth|users|database)/'
    r'|(?:^|/)foundation-sdk/'
    r'|(?:^|/)fsdk-ts/'
    r'|(?:^|/)src/table/spec/column-spec\.schema\.json$'
)
SDK_LINK = re.compile(r'foundation-sdk|fsdk-ts')
ALLOWED = re.compile(r'^vendor/fsdk/[^/]+\.(?:whl|tgz)$')


def tracked(repo, rev='HEAD'):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    out = subprocess.run(['git', '-C', repo, 'ls-tree', '-r', '-z', rev], capture_output=True, env=env)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode(errors='replace').strip())
    for rec in out.stdout.decode(errors='replace').split('\0'):
        if not rec:
            continue
        meta, path = rec.split('\t', 1)
        mode, _kind, sha = meta.split()[:3]
        yield mode, sha, path


def hits(repo, rev='HEAD'):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    found = []
    for mode, sha, path in tracked(repo, rev):
        if ALLOWED.match(path):
            continue
        if mode == '120000':
            target = subprocess.run(['git', '-C', repo, 'cat-file', 'blob', sha], capture_output=True, text=True,
                                    env=env).stdout.strip()
            if SDK_LINK.search(target):
                found.append(f'{path}: symlink to SDK source ({target})')
                continue
        if SDK_PATH.search(path):
            found.append(f'{path}: SDK source inside the app')
    return found


def pushed_revs(stdin_text):
    """The local shas a push sends, from git's pre-push stdin; deletes (all-zero local sha) skipped.

    None when there are no ref lines at all (run by hand), so the caller falls back to one rev."""
    revs, saw_line = [], False
    for ln in (stdin_text or '').splitlines():
        parts = ln.split()
        if len(parts) != 4:
            continue
        saw_line = True
        local_ref, local_sha = parts[0], parts[1]
        if set(local_sha) == {'0'}:
            continue
        revs.append((local_ref, local_sha))
    return revs if saw_line else None


def main(argv=None, stdin_text=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--repo', default='.')
    ap.add_argument('--rev', default=None)
    ap.add_argument('--stdin-refs', action='store_true', help="read git's pre-push ref lines on stdin")
    a = ap.parse_args(argv)
    if a.stdin_refs and stdin_text is None:
        stdin_text = sys.stdin.read()
    pushed = pushed_revs(stdin_text) if a.stdin_refs and not a.rev else None
    targets = pushed if pushed is not None else [(a.rev or 'HEAD', a.rev or 'HEAD')]
    try:
        found = []
        for label, rev in targets:
            for f in hits(a.repo, rev):
                found.append(f if pushed is None else f'{label} ({rev[:12]}): {f}')
    except (RuntimeError, OSError) as e:
        print(f'no_sdk_source: could not run: {e}', file=sys.stderr)
        return 2
    for f in found:
        print(f)
    if found:
        print(f'no_sdk_source: {len(found)} hit(s). The SDKs are installed dependencies: never copy, vendor-as-source or '
              'symlink them in. Need an SDK change? Stop and ask the SDK maintainer (CLAUDE.md).', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
