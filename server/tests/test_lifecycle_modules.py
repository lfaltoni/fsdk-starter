"""Must-fail test: a missing lifecycle module must stop the boot (sweep of the ImportError swallow, 2026-12-02)."""
import os
import subprocess
import sys

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
