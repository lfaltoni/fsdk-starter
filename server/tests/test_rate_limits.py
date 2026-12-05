"""The starter's rate limits fire: a real 429 from the real limiter.

The starter used to wire every auth endpoint with no rate limiting at all, so an
app cloned from it took unlimited password guesses. These tests drive the
registered views past the SDK's limits through the test client: no mock at the
limiter, so they go red if the wiring in app.py section 15a is removed (or
rewritten as a bare ``limiter.limit(...)(view)``, which discards the wrapper).
"""

from conftest import png_upload

PEER = {'REMOTE_ADDR': '203.0.113.7'}
OTHER_PEER = {'REMOTE_ADDR': '203.0.113.8'}


def _login(client, env):
    return client.post(
        '/api/auth/login',
        json={'email': 'nobody@example.com', 'password': 'wrong-password'},
        environ_base=env,
    ).status_code


def test_login_is_limited_to_10_per_minute(client):
    codes = [_login(client, PEER) for _ in range(12)]
    assert 429 not in codes[:10], codes
    assert codes[10:] == [429, 429], codes


def test_login_limit_is_per_client_ip(client):
    for _ in range(11):
        _login(client, PEER)
    assert _login(client, OTHER_PEER) != 429


def test_login_429_is_the_sdk_json_body(client):
    for _ in range(10):
        _login(client, PEER)
    resp = client.post('/api/auth/login', json={}, environ_base=PEER)
    assert resp.status_code == 429
    assert resp.get_json()['error'] == 'rate_limit_exceeded'


def test_registration_is_limited(client):
    codes = [
        client.post(
            '/api/auth/register', json={}, environ_base=PEER
        ).status_code
        for _ in range(7)
    ]
    assert 429 in codes, codes


def test_media_upload_is_limited_to_10_per_minute(client):
    codes = [
        client.post(
            '/api/media/upload',
            data=png_upload('user', 1),
            content_type='multipart/form-data',
            environ_base=PEER,
        ).status_code
        for _ in range(11)
    ]
    assert 429 not in codes[:10], codes
    assert codes[10] == 429, codes
