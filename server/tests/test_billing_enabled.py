"""Must-fail test: ENABLE_BILLING=true must boot and register the billing routes.

Before the fix app.py passed auth_decorators= to create_billing_blueprint, which takes read_decorators /
write_decorators, so turning billing on crashed the boot with a TypeError (found by the team-fixes helper,
2026-12-02). Built in a subprocess because app.py builds the app at import time (same as
test_tenancy_enabled.py).
"""
import json
import os
import subprocess
import sys

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_PROBE = """
import json, app
print('ROUTES=' + json.dumps(sorted(r.rule for r in app.app.url_map.iter_rules())))
"""


def test_billing_enabled_boots_and_registers_billing_routes(tmp_path):
    env = dict(os.environ)
    env['ENABLE_BILLING'] = 'true'
    env['DB_NAME'] = str(tmp_path / 'billing.db')
    proc = subprocess.run(
        [sys.executable, '-c', _PROBE], cwd=SERVER_DIR, env=env, capture_output=True, text=True, timeout=120
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    line = next(l for l in proc.stdout.splitlines() if l.startswith('ROUTES='))
    routes = json.loads(line[len('ROUTES='):])
    assert any(r.startswith('/api/billing') for r in routes), routes

