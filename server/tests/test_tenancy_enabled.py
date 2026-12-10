"""Must-fail test: ENABLE_TENANCY=true must register the team routes.

app.py builds the Flask app at import time and conftest.py imports it with
ENABLE_TENANCY=false, so this builds the app in a SUBPROCESS with the flag on.
Before the fix the block imported a module that does not exist
(`foundation.teams.api`), the ImportError was swallowed into a warning, and no
team route was registered (the TeamPanel got 404s).
"""
import json
import os
import subprocess
import sys

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_PROBE = """
import json, app
print('ROUTES=' + json.dumps(sorted(
    r.rule for r in app.app.url_map.iter_rules()
)))
print('PASSTHROUGH=' + json.dumps(app.app.config.get('BILLING_PASSTHROUGH')))
"""


def _boot(tmp_path, tenancy):
    env = dict(os.environ)
    env['ENABLE_TENANCY'] = 'true' if tenancy else 'false'
    env['DB_NAME'] = str(tmp_path / 'tenancy.db')
    return subprocess.run(
        [sys.executable, '-c', _PROBE],
        cwd=SERVER_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _routes(proc):
    assert proc.returncode == 0, proc.stderr[-2000:]
    line = next(l for l in proc.stdout.splitlines() if l.startswith('ROUTES='))
    return json.loads(line[len('ROUTES='):])


def test_tenancy_enabled_registers_team_routes(tmp_path):
    routes = _routes(_boot(tmp_path, tenancy=True))
    assert '/api/team/invite' in routes
    assert '/api/team/invites' in routes
    assert any(r.startswith('/api/team/members') for r in routes)


def test_tenancy_disabled_registers_no_team_routes(tmp_path):
    routes = _routes(_boot(tmp_path, tenancy=False))
    assert not [r for r in routes if r.startswith('/api/team')]
