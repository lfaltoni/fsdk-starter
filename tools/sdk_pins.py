#!/usr/bin/env python3
"""sdk_pins.py: the frontend takes fsdk-ts as a git dependency pinned to a full commit sha, nothing else.

Why: the starter used `"fsdk-ts": "file:../fsdk-ts"`, i.e. an fsdk-ts checkout inside or beside the app, which the
consumer rule forbids (CLAUDE.md: the SDKs are installed dependencies). Leo chose a git dependency pinned to a sha
(relayed by HQ, [T:fsdk-gate-gaps-1-4], 2026-12-11). A branch, tag or semver range moves under the app; a file:/link:
path is the in-repo copy again; a lockfile that disagrees with package.json installs something else.

Checks (frontend/package.json and frontend/package-lock.json, as committed in the working tree):
  - package.json dependencies["fsdk-ts"] is exactly `git+https://github.com/lfaltoni/fsdk-ts.git#<40 hex>`;
  - the lock's root entry names the same spec and packages["node_modules/fsdk-ts"].resolved is the same URL and sha;
  - fsdk-ts is not also listed in devDependencies / optionalDependencies / overrides with another spec;
  - .github/workflows/test.yml pins the foundation-sdk commit its server job tests against: `FSDK_REF: <40 hex>`.
Exit 0 ok, 1 a problem (each printed). Never reads stdin. Run: python3 tools/sdk_pins.py [--repo DIR]
Test: tools/tests/test_sdk_pins.py. Run by .githooks/pre-push and CI.
"""

import argparse
import json
import re
import sys
from pathlib import Path

FSDK_REF = re.compile(r'^\s*FSDK_REF:\s*[0-9a-f]{40}\s*$', re.M)
PIN = re.compile(r'^git\+https://github\.com/lfaltoni/fsdk-ts\.git#[0-9a-f]{40}$')


def problems(repo):
    front = Path(repo) / 'frontend'
    out = []
    try:
        pkg = json.loads((front / 'package.json').read_text())
    except (OSError, ValueError) as exc:
        return [f'frontend/package.json unreadable: {exc}']
    spec = (pkg.get('dependencies') or {}).get('fsdk-ts')
    if spec is None:
        return ['frontend/package.json: no fsdk-ts in dependencies']
    if not PIN.match(spec):
        out.append(f'frontend/package.json: fsdk-ts is "{spec}"; it must be '
                   'git+https://github.com/lfaltoni/fsdk-ts.git#<full 40-char sha>')
    for key in ('devDependencies', 'optionalDependencies', 'overrides'):
        other = (pkg.get(key) or {}).get('fsdk-ts')
        if other is not None and other != spec:
            out.append(f'frontend/package.json: {key} lists fsdk-ts as "{other}" (must not differ from the pin)')
    try:
        lock = json.loads((front / 'package-lock.json').read_text())
    except (OSError, ValueError) as exc:
        return out + [f'frontend/package-lock.json unreadable: {exc}']
    packages = lock.get('packages') or {}
    root_spec = ((packages.get('') or {}).get('dependencies') or {}).get('fsdk-ts')
    if root_spec != spec:
        out.append(f'frontend/package-lock.json: root lists fsdk-ts as "{root_spec}", package.json as "{spec}" '
                   '(run npm install in frontend/)')
    resolved = (packages.get('node_modules/fsdk-ts') or {}).get('resolved')
    if resolved != spec:
        out.append(f'frontend/package-lock.json: node_modules/fsdk-ts resolves to "{resolved}", not "{spec}"')
    wf = Path(repo) / '.github' / 'workflows' / 'test.yml'
    try:
        if not FSDK_REF.search(wf.read_text()):
            out.append('.github/workflows/test.yml: no `FSDK_REF: <full 40-char sha>` line (server job pin)')
    except OSError as exc:
        out.append(f'.github/workflows/test.yml unreadable: {exc}')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--repo', default=str(Path(__file__).resolve().parents[1]))
    args = ap.parse_args(argv)
    found = problems(args.repo)
    for p in found:
        print(f'sdk_pins: {p}', file=sys.stderr)
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
