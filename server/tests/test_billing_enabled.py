"""ENABLE_BILLING=true: no TypeError (the old crash) and no silent 500s (2026-12-02 review): refuse the boot clearly.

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


def test_billing_enabled_fails_with_the_clear_message_not_a_type_error(tmp_path):
    """Was: the TypeError crash (auth_decorators=). Since the 2026-12-02 review the flag alone refuses the boot
    on purpose (no billing service configured); it must be that message, never the old TypeError."""
    env = dict(os.environ)
    env['ENABLE_BILLING'] = 'true'
    env['ENABLE_TENANCY'] = 'false'
    env['DB_NAME'] = str(tmp_path / 'billing.db')
    proc = subprocess.run(
        [sys.executable, '-c', _PROBE], cwd=SERVER_DIR, env=env, capture_output=True, text=True, timeout=120
    )
    assert proc.returncode != 0
    assert 'TypeError' not in proc.stderr, proc.stderr[-2000:]
    assert 'app.billing_service is not set' in proc.stderr, proc.stderr[-2000:]

_BOOT = "import app; print('BILLING_SERVICE=' + str(getattr(app.app, 'billing_service', None) is not None))"


def _boot(tmp_path, **flags):
    env = dict(os.environ)
    env.update(flags)
    env['DB_NAME'] = str(tmp_path / 'b.db')
    return subprocess.run([sys.executable, '-c', _BOOT], cwd=SERVER_DIR, env=env, capture_output=True, text=True, timeout=120)


def test_billing_alone_without_a_service_refuses_the_boot_with_a_clear_message(tmp_path):
    """Fresh-eyes review 2026-12-02: ENABLE_BILLING alone booted with no app.billing_service, so every billing
    route answered 500 (AttributeError). Must-fail on c4f4a0a (it booted)."""
    proc = _boot(tmp_path, ENABLE_BILLING='true', ENABLE_TENANCY='false')
    assert proc.returncode != 0
    assert 'ENABLE_BILLING=true but app.billing_service is not set' in proc.stderr


def test_billing_and_tenancy_do_not_fall_back_to_a_passthrough_that_charges_nothing(tmp_path):
    """Both flags on: the tenancy block used to attach a provider-less passthrough BillingService, so billing
    looked enabled and charged nothing. Now it refuses the boot like billing alone. Must-fail on c4f4a0a."""
    proc = _boot(tmp_path, ENABLE_BILLING='true', ENABLE_TENANCY='true')
    assert proc.returncode != 0
    assert 'app.billing_service is not set' in proc.stderr


def test_tenancy_alone_still_gets_the_declared_passthrough(tmp_path):
    proc = _boot(tmp_path, ENABLE_BILLING='false', ENABLE_TENANCY='true')
    assert proc.returncode == 0, proc.stderr[-1500:]
    assert 'BILLING_SERVICE=True' in proc.stdout
