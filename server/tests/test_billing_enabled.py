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


def test_a_missing_lifecycle_module_stops_the_boot(tmp_path):
    """Sweep of the same swallow (2026-12-02): app.py turned an ImportError in LIFECYCLE_MODULES into a warning.
    Must-fail on the old loop: with a misspelled module the boot must fail, not continue without that hook."""
    probe = (
        "import importlib, sys, pathlib\n"
        "src = pathlib.Path('app.py').read_text()\n"
        "src = src.replace(\"'foundation.sessions.hooks',\", \"'foundation.sessions.hookz',\", 1)\n"
        "exec(compile(src, 'app.py', 'exec'), {'__name__': 'app_probe', '__file__': 'app.py'})\n"
    )
    env = dict(os.environ)
    env['DB_NAME'] = str(tmp_path / 'lifecycle.db')
    proc = subprocess.run(
        [sys.executable, '-c', probe], cwd=SERVER_DIR, env=env, capture_output=True, text=True, timeout=120
    )
    assert proc.returncode != 0
    assert 'foundation.sessions.hookz' in proc.stderr
