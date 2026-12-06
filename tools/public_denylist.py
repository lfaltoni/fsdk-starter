#!/usr/bin/env python3
"""public_denylist.py: refuse a push to this PUBLIC repo that would publish a private host, IP, home path or key.

Runs as the pre-push hook (.githooks/pre-push; stdin = git's "<local ref> <local sha> <remote ref> <remote sha>" lines).
It reads every commit the push would publish (remote..local, or everything not on any remote for a new branch) and checks
the commit message and the ADDED lines of its diff against two lists:
  - built in (generic, safe to publish): tailnet names (*.ts.net, tail<hex>), Tailscale and private IPv4 ranges,
    home-directory paths (/home/<user>/, /Users/<user>/, ~/.local/bin), private key headers and live API key prefixes;
  - machine-local (never committed, since it names the private hosts themselves): one regex per line in
    $PUBLIC_DENYLIST, else ~/.config/public-denylist ('#' starts a comment). Missing file: a warning, not a block.
Exit 0 clean, 1 a hit (each printed as sha, where, pattern, line), 2 usage. Same file in fsdk-ts and fsdk-starter.
Manual run over a range: python3 tools/public_denylist.py --range origin/main..HEAD
Test: tools/tests/test_public_denylist.py (must-fail: a commit naming a private host is refused).
"""
import os
import re
import subprocess
import sys

ZERO = '0' * 40
# This file and its test hold the patterns themselves; their diffs are not scanned (messages still are).
SELF = ('tools/public_denylist.py', 'tools/tests/test_public_denylist.py')

BUILTIN = [
    ('tailnet name', r'\b[\w-]+\.ts\.net\b|\btail[0-9a-f]{6}\b'),
    ('tailscale IP', r'\b100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b'),
    ('private IP', r'\b(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b'),
    ('home path', r'/home/[a-z_][\w.-]*/|/Users/[A-Za-z][\w.-]*/|~/\.local/bin'),
    ('private key', r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
    ('API key', r'\b(sk|rk)_live_[A-Za-z0-9]{8,}|\bwhsec_[A-Za-z0-9]{16,}|\bghp_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{16}\b'
                r'|\bxox[abp]-[A-Za-z0-9-]{10,}|\bAIza[0-9A-Za-z_-]{30,}'),
]


def git(*args):
    return subprocess.run(['git', *args], capture_output=True, text=True, check=True).stdout


def machine_patterns():
    path = os.environ.get('PUBLIC_DENYLIST') or os.path.expanduser('~/.config/public-denylist')
    try:
        lines = open(path, encoding='utf-8').read().splitlines()
    except OSError:
        print(f'public-denylist: no machine list at {path}; private host names are not checked', file=sys.stderr)
        return []
    out = []
    for ln in lines:
        ln = ln.split('#', 1)[0].strip()
        if ln:
            out.append(('machine list', ln))
    return out


def compile_all(extra):
    return [(name, re.compile(rx, re.IGNORECASE)) for name, rx in BUILTIN + extra]


def commits_for(local, remote):
    if local == ZERO:
        return []  # a delete publishes nothing
    if remote == ZERO:
        return git('rev-list', local, '--not', '--remotes').split()
    return git('rev-list', f'{remote}..{local}').split()


def scan_commit(sha, pats):
    hits = []
    for ln in git('log', '-1', '--format=%B', sha).splitlines():
        hits += [(sha, 'message', n, ln) for n, rx in pats if rx.search(ln)]
    diff = git('show', '--format=', '--no-color', '--no-ext-diff', '-m', '--first-parent', sha, '--', '.',
               *[f':(exclude){p}' for p in SELF])
    path = None
    for ln in diff.splitlines():
        if ln.startswith('+++ '):
            path = ln[6:] if ln.startswith('+++ b/') else ln[4:]
        elif ln.startswith('+'):
            hits += [(sha, path, n, ln[1:]) for n, rx in pats if rx.search(ln[1:])]
    return hits


def main(argv, stdin):
    if argv[:1] == ['--range'] and len(argv) == 2:
        shas = git('rev-list', argv[1]).split()
    elif argv and argv[0].startswith('-'):
        print(__doc__, file=sys.stderr)
        return 2
    else:  # pre-push: argv = remote name, url; refs on stdin
        shas = []
        for ln in stdin.read().splitlines():
            parts = ln.split()
            if len(parts) == 4:
                shas += commits_for(parts[1], parts[3])
    pats = compile_all(machine_patterns())
    hits = [h for sha in dict.fromkeys(shas) for h in scan_commit(sha, pats)]
    for sha, where, name, line in hits:
        print(f'public-denylist: {sha[:8]} {where}: {name}: {line.strip()[:160]}', file=sys.stderr)
    if hits:
        print(f'public-denylist: {len(hits)} hit(s); this repo is PUBLIC. Reword the commit (it is not on the remote yet)'
              ' or, if the line is truly fine, narrow the pattern in tools/public_denylist.py.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:], sys.stdin))
