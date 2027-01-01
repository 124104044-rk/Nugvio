"""Phase 1 security: login limits, client address, passwords, Google-only accounts, Coach input
limits and response headers. Offline. (Coach allowance races: test_coach_hardening/idempotency.)"""
import asyncio

import httpx
import pytest

pytest.importorskip("mongomock_motor")
from fastapi.testclient import TestClient  # noqa: E402

from test_auth_startup import ORIGIN, _load_server  # noqa: E402

PW = "Passw0rd!"
CF = "162.158.10.20"       # a Cloudflare proxy address


@pytest.fixture()
def srv():
    server = _load_server(ORIGIN)

    async def behind_proxy(scope, receive, send):      # as on Render: the connection comes from its router
        if scope["type"] == "http":
            scope = {**scope, "client": ("10.0.0.1", 1234)}
        await server.app(scope, receive, send)

    with TestClient(behind_proxy, raise_server_exceptions=False) as c:
        r = c.post("/api/auth/register", json={"name": "T", "email": "t@x.in", "password": PW})
        assert r.status_code == 200, r.text
        c.cookies.clear()
        yield server, c, r.json()["token"]


def login(c, email="t@x.in", pw=PW, xff="203.0.113.7"):
    c.cookies.clear()
    return c.post("/api/auth/login", json={"email": email, "password": pw}, headers={"X-Forwarded-For": xff})


# ---------- client address ----------

PROXY = "10.0.0.1"


@pytest.mark.parametrize("xff,peer,expected", [
    # the connection comes from a trusted proxy: read the header from the right
    ("203.0.113.7", PROXY, "203.0.113.7"),
    ("203.0.113.7", CF, "203.0.113.7"),
    ("1.1.1.9, 203.0.113.7", PROXY, "203.0.113.7"),                    # fake entry on the left
    (f"1.1.1.9, 203.0.113.7, {CF}", PROXY, "203.0.113.7"),             # proxy listed last
    (f"203.0.113.7, {CF}, 10.20.1.2", PROXY, "203.0.113.7"),
    (f"1.1.1.9, {CF}, 203.0.113.7", PROXY, "203.0.113.7"),             # broken chain: a proxy further left proves nothing
    ("::ffff:203.0.113.7", PROXY, "203.0.113.7"),
    ("2001:db8:1:2:3:4:5:6", PROXY, "2001:db8:1:2::/64"),
    ("1.1.1.9, 2a06:98c0:3600::103", PROXY, "2a06:98c0:3600::/64"),    # a program on Cloudflare is a visitor
    (CF, PROXY, PROXY),
    ("", PROXY, PROXY),
    # the connection does not: the header is ignored, whatever it says
    ("203.0.113.7", "198.51.100.4", "198.51.100.4"),
    (f"203.0.113.7, {CF}, 10.0.0.1", "198.51.100.4", "198.51.100.4"),
    ("203.0.113.7", None, "unknown"), ("203.0.113.7", "testclient", "unknown"), ("", "198.51.100.4", "198.51.100.4"), ("", None, "unknown"),
    # malformed headers
    ("203.0.113.7, not-an-ip", PROXY, PROXY), ("not-an-ip, 203.0.113.7", PROXY, "203.0.113.7"),
    (" , ,203.0.113.7, ", PROXY, "203.0.113.7"), ("203.0.113.7:80", PROXY, PROXY), ("999.1.1.1", PROXY, PROXY),
    ("\x00<script>", PROXY, PROXY), ("," * 5000, PROXY, PROXY),
])
def test_client_ip(srv, xff, peer, expected):
    assert srv[0].client_ip(xff, peer) == expected


def test_trusted_proxies_setting(srv):
    import security as s
    nets = s.load_trusted_proxies("203.0.113.0/24")
    assert s.client_ip("192.0.2.1", "203.0.113.9", nets) == "192.0.2.1"
    assert s.client_ip("192.0.2.1", PROXY, nets) == PROXY                  # not listed, so not trusted
    assert s.load_trusted_proxies("none") == []
    assert s.load_trusted_proxies("") == s.load_trusted_proxies("private, Cloudflare")
    for bad in ("cloudfare", "10.0.0.1/8", "*"):
        with pytest.raises(ValueError, match="TRUSTED_PROXIES"):
            s.load_trusted_proxies(bad)


def test_second_forwarded_header_line_cannot_be_hidden(srv):
    _, c, _ = srv
    for i in range(6):
        r = c.post("/api/auth/login", json={"email": "t@x.in", "password": "wrong"},
                   headers=[("X-Forwarded-For", f"1.1.1.{i}"), ("X-Forwarded-For", "203.0.113.7")])
    assert r.status_code == 429


def test_visitor_connected_directly_cannot_fake_an_address(srv):
    server = srv[0]
    with TestClient(server.app) as direct:
        codes = [login(direct, pw="wrong", xff=f"203.0.113.{i}").status_code for i in range(6)]
    assert codes == [401] * 5 + [429]


# ---------- login limits ----------

def test_five_wrong_passwords_lock_that_account_from_that_address(srv):
    _, c, _ = srv
    for _ in range(5):
        assert login(c, pw="wrong").status_code == 401
    r = login(c)
    assert r.status_code == 429 and "Too many failed login attempts" in r.json()["detail"]
    assert 0 < int(r.headers["retry-after"]) <= 901
    assert login(c, xff="198.51.100.2").status_code == 200        # the real owner elsewhere is fine


def test_spoofed_header_cannot_dodge_the_lock(srv):
    _, c, _ = srv
    for i in range(5):
        login(c, pw="wrong", xff=f"8.8.8.{i}, 203.0.113.7, {CF}")
    assert login(c, xff=f"8.8.4.4, 203.0.113.7, {CF}").status_code == 429


def test_visitors_behind_the_same_proxy_are_not_locked_out_together(srv):
    _, c, _ = srv
    for i in range(60):
        login(c, email=f"v{i}@x.in", pw="guess", xff=f"203.0.113.7, {CF}")
    assert login(c, xff=f"203.0.113.7, {CF}").status_code == 429   # password spraying is limited...
    assert login(c, xff=f"203.0.113.8, {CF}").status_code == 200   # ...for that visitor only


def test_lock_expires_and_success_resets(srv):
    server, c, _ = srv
    now = [1000.0]
    server.login_limiter._clock = lambda: now[0]
    for _ in range(4):
        login(c, pw="wrong")
    assert login(c).status_code == 200
    for _ in range(5):
        assert login(c, pw="wrong").status_code == 401
    assert login(c).status_code == 429
    now[0] += server.login_limiter.WINDOW + 1
    assert login(c).status_code == 200


def test_simultaneous_guesses_cannot_exceed_the_limit(srv):
    server, _, _ = srv

    async def burst():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="http://t") as c:
            rs = await asyncio.gather(*[c.post("/api/auth/login", json={"email": "t@x.in", "password": f"g{i}"})
                                        for i in range(20)])
            return [r.status_code for r in rs]
    codes = asyncio.run(burst())
    assert codes.count(401) == 5 and codes.count(429) == 15


def test_database_error_is_not_counted_as_a_wrong_password(srv, monkeypatch):
    server, c, _ = srv

    async def boom(*a, **k):
        raise RuntimeError("db down")
    with monkeypatch.context() as m:
        m.setattr(type(server.db.users), "find_one", boom)
        for _ in range(6):
            assert login(c).status_code == 500
    assert login(c).status_code == 200


def test_limiter_memory_is_bounded(srv):
    lim = type(srv[0].login_limiter)()
    lim.MAX_KEYS = 100
    for i in range(1000):
        lim.begin(f"{i}@x.in", f"198.51.{i % 250}.{i // 250}")
    assert len(lim._hits) <= 102


# ---------- passwords ----------

@pytest.mark.parametrize("pw,ok", [
    ("short7!", False), ("longer8!", True), ("x" * 72, True), ("x" * 73, False),
    ("पासवर्ड१२३", True), ("प" * 25, False),          # 25 Devanagari letters = 75 bytes
    ("abcdefgh\x00", False),
])
def test_new_password_rules(srv, pw, ok):
    _, c, _ = srv
    r = c.post("/api/auth/register", json={"name": "N", "email": "n@x.in", "password": pw})
    assert r.status_code == (200 if ok else 422)
    if not ok:
        assert pw not in r.text                      # the error never repeats the password


def test_existing_short_and_overlong_passwords_still_log_in(srv):
    server, c, _ = srv
    import bcrypt
    long_pw = "L" * 100
    asyncio.run(server.db.users.insert_many([
        {"id": "a", "email": "old@x.in", "name": "Old", "password_hash": server.hash_pw("abc123")},
        {"id": "b", "email": "long@x.in", "name": "Long",
         "password_hash": bcrypt.hashpw(long_pw.encode()[:72], bcrypt.gensalt()).decode()}]))
    assert login(c, email="old@x.in", pw="abc123").status_code == 200
    assert login(c, email="long@x.in", pw=long_pw).status_code == 200


def test_google_only_account_gets_a_normal_401(srv):
    server, c, _ = srv                                # was a 500 (KeyError: password_hash)
    asyncio.run(server.db.users.insert_one({"id": "g", "email": "g@x.in", "name": "G", "auth_provider": "google"}))
    for pw in ("anything", ""):
        r = login(c, email="g@x.in", pw=pw)
        assert r.status_code == 401 and r.json()["detail"] == "Invalid credentials"


def test_blank_name_is_rejected(srv):
    r = srv[1].post("/api/auth/register", json={"name": "   ", "email": "n@x.in", "password": PW})
    assert r.status_code == 422


# ---------- Google sign-in ----------

def _google(monkeypatch, server, result):
    class Client:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, **k):
            if isinstance(result, Exception):
                raise result
            return result
    monkeypatch.setattr(server.httpx, "AsyncClient", Client)


@pytest.mark.parametrize("result,code", [
    (httpx.ConnectError("x"), 503), (httpx.Response(404), 401), (httpx.Response(200, text="<html>"), 503),
    (httpx.Response(200, json={"email": "g@x.in"}), 503),
    (httpx.Response(200, json={"email": "G@x.in", "session_token": "tok-1", "name": "G"}), 200),
])
def test_google_session_outcomes(srv, monkeypatch, result, code):
    server, c, _ = srv
    _google(monkeypatch, server, result)
    r = c.post("/api/auth/google/session", json={"session_id": "abc"})
    assert r.status_code == code
    if code == 200:
        assert r.json()["email"] == "g@x.in"
        assert c.get("/api/auth/me", headers={"Authorization": "Bearer tok-1"}).status_code == 200


# ---------- Coach input ----------

@pytest.mark.parametrize("body", [
    {"session_id": "s1", "text": "x" * 1001}, {"session_id": "s1", "text": "  "}, {"session_id": "s1", "text": ""},
    {"session_id": "", "text": "hi"}, {"session_id": "x" * 101, "text": "hi"}, {"session_id": "a b", "text": "hi"},
])
def test_bad_coach_input_is_rejected_before_anything_is_saved(srv, body):
    server, c, tok = srv
    r = c.post("/api/coach/chat", json=body, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 422
    assert "input" not in r.json()["detail"][0]
    assert asyncio.run(server.db.coach_messages.count_documents({})) == 0


def test_coach_history_validates_the_session(srv):
    _, c, tok = srv
    h = {"Authorization": f"Bearer {tok}"}
    assert c.get("/api/coach/history?session_id=s-abc123", headers=h).status_code == 200
    assert c.get("/api/coach/history?session_id=" + "x" * 101, headers=h).status_code == 422


# ---------- headers ----------

def test_security_headers_on_success_and_error(srv):
    _, c, _ = srv
    for path in ("/api/", "/api/auth/me"):
        h = c.get(path, headers={"Origin": ORIGIN}).headers
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert h["cache-control"] == "no-store"
        assert h["access-control-allow-origin"] == ORIGIN
