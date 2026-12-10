"""No dotenv file leaks into the test suite (FOUNDATION_SKIP_DOTENV).

``app.py`` calls ``load_dotenv(override=True)``, which finds the ``.env`` next to
app.py and lets it OVERRIDE the environment. Without a guard a developer's
``server/.env`` silently replaced what conftest sets up (the throwaway SQLite
file, the empty mail key, ...), so the suite could run against their own DB or
mail provider.

Each case runs a child interpreter that imports a copy of app.py from a temp
dir holding a planted ``.env`` (also its cwd, which is where foundation-sdk's own
import-time load looks). The planted file sets a marker variable and APP_NAME.
The child inherits no GIT_* variables (a git hook would otherwise export them).
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = 'FSDK_STARTER_PLANTED_DOTENV_VALUE'

PROBE = f"""
import json, os, sys
sys.path.insert(0, os.getcwd())
import app
print(json.dumps({{
    'marker': os.environ.get({MARKER!r}),
    'app_name': app.app.config['APP_NAME'],
    'db_name': os.environ.get('DB_NAME'),
}}))
"""


def _run_probe(tmp_path, skip_value):
    shutil.copy(os.path.join(SERVER_DIR, 'app.py'), tmp_path / 'app.py')
    db_file = str(tmp_path / 'probe.db')
    (tmp_path / '.env').write_text(
        f'{MARKER}=leaked\nAPP_NAME=Planted Dotenv App\nDB_NAME={tmp_path / "planted.db"}\n'
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and k != MARKER}
    env.update(
        {
            'SECRET_KEY': 'skip-dotenv-probe-test-only-key',
            'DB_TYPE': 'sqlite',
            'DB_NAME': db_file,
            'ENVIRONMENT': 'development',
            'APP_NAME': 'Probe App',
            'RESEND_API_KEY': '',
            'GOOGLE_CLIENT_ID': '',
            'MFA_HMAC_KEY': '',
            'ENABLE_BILLING': 'false',
            'ENABLE_TENANCY': 'false',
        }
    )
    env.pop('DATABASE_URL', None)
    env.pop('FOUNDATION_SKIP_DOTENV', None)
    if skip_value is not None:
        env['FOUNDATION_SKIP_DOTENV'] = skip_value
    proc = subprocess.run(
        [sys.executable, '-c', PROBE],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout.strip().splitlines()[-1]), db_file


@pytest.mark.parametrize('flag', ['1', 'true', 'YES', 'on'])
def test_flag_keeps_planted_dotenv_out(tmp_path, flag):
    out, db_file = _run_probe(tmp_path, flag)
    assert out['marker'] is None
    assert out['app_name'] == 'Probe App'
    assert out['db_name'] == db_file


def test_without_flag_dotenv_still_loads(tmp_path):
    """Dev behaviour is unchanged: no flag, the .env next to app.py still overrides."""
    out, _ = _run_probe(tmp_path, None)
    assert out['marker'] == 'leaked'
    assert out['app_name'] == 'Planted Dotenv App'


def test_conftest_sets_the_flag():
    assert os.environ.get('FOUNDATION_SKIP_DOTENV') == '1'


def test_suite_app_kept_conftest_values():
    """In this very run: the imported app saw conftest's values, whatever server/.env says."""
    import app as starter_app

    assert starter_app.app.config['APP_NAME'] == 'FSDK Starter Test'
    assert os.environ.get(MARKER) is None
