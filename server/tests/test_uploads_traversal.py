"""Must-fail test: /uploads/<path> must not read outside the uploads dir (path traversal)."""
import pytest

import app as APP_MODULE

CANARY = 'CANARY-SECRET-LINE-DO-NOT-LEAK'


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    """A throwaway uploads dir with one file, plus a canary one level above it
    (same depth as ``server/.env`` relative to ``server/uploads``)."""
    base = tmp_path / 'server' / 'uploads'
    base.mkdir(parents=True)
    (base / 'ok.txt').write_text('hello-upload')
    (base / 'sub').mkdir()
    (base / 'sub' / 'deep.txt').write_text('deep-upload')
    (tmp_path / 'server' / '.env').write_text(f'SECRET_KEY={CANARY}\n')
    (tmp_path / 'top-secret.txt').write_text(CANARY)
    monkeypatch.setattr(APP_MODULE, '_upload_base', str(base))
    return base


def test_serves_file_inside_uploads(client, uploads):
    resp = client.get('/uploads/ok.txt')
    assert resp.status_code == 200
    assert resp.data == b'hello-upload'
    assert client.get('/uploads/sub/deep.txt').data == b'deep-upload'


@pytest.mark.parametrize('path', [
    '/uploads/../.env',
    '/uploads/%2e%2e/.env',
    '/uploads/..%2f.env',
    '/uploads/..%2F.env',
    '/uploads/sub/../../.env',
    '/uploads/../../top-secret.txt',
    '/uploads/../../../../../../../../../../../../../../../etc/hostname',
    '/uploads//etc/hostname',
    '/uploads/%2fetc/hostname',
    '/uploads/..\\.env',
    '/uploads/..%5c.env',
    '/uploads/ok.txt%00',
    '/uploads/sub',
    '/uploads/missing.txt',
])
def test_traversal_and_misses_are_404_and_never_leak(client, uploads, path):
    resp = client.get(path)
    assert resp.status_code in (404, 308), path
    if resp.status_code == 308:  # merge-slashes redirect: must not lead to a leak
        resp = client.get(resp.headers['Location'], follow_redirects=False)
        assert resp.status_code == 404, path
    assert CANARY.encode() not in resp.data, path


def test_symlink_escaping_uploads_is_404(client, uploads, tmp_path):
    try:
        (uploads / 'link.txt').symlink_to(tmp_path / 'top-secret.txt')
    except OSError:
        pytest.skip('symlinks unavailable')
    resp = client.get('/uploads/link.txt')
    assert resp.status_code == 404
    assert CANARY.encode() not in resp.data
