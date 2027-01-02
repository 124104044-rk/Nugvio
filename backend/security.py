"""Login protection, password rules and response headers.

Kept apart from server.py so each rule can be read and tested on its own. Nothing here touches
the database.
"""
import ipaddress
import os
import time
from typing import Optional

# ------------------ PASSWORDS ------------------
PASSWORD_MIN = 8             # new passwords only; older, shorter ones keep working at login
PASSWORD_MAX_BYTES = 72      # bcrypt ignores everything after byte 72
LOGIN_PASSWORD_MAX = 1024    # login accepts long input (old accounts may have one), but not megabytes


def password_bytes(p: str) -> bytes:
    """What bcrypt actually uses. Cutting at 72 bytes here matches what bcrypt 4.x has always done
    silently, so existing long passwords keep working even if a newer bcrypt starts raising."""
    return p.encode("utf-8")[:PASSWORD_MAX_BYTES]


def check_new_password(p: str) -> str:
    """Rules beyond the minimum length (which the request model checks)."""
    if len(p.encode("utf-8")) > PASSWORD_MAX_BYTES:
        raise ValueError("Password is too long. Use up to 72 characters (fewer with emoji or Indian scripts)")
    if "\x00" in p:
        raise ValueError("Password contains an unsupported character")
    return p


# ------------------ CLIENT ADDRESS ------------------
# A visitor can write anything in X-Forwarded-For, so it is believed only when the connection itself
# comes from one of these proxies, and only as far back as an unbroken chain of them.
# "cloudflare": published ranges, https://www.cloudflare.com/ips/ (Render's traffic passes through it)
# "private":    addresses inside the host's own network, where Render's router is
PROXY_GROUPS = {
    "cloudflare": (
        "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
        "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
        "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
        "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
        "2a06:98c0::/29", "2c0f:f248::/32"),
    "private": ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "127.0.0.0/8", "::1/128", "fc00::/7"),
}
# Programs that anyone can run on Cloudflare (Workers) connect from here. They are visitors, not our proxy.
_CF_WORKERS = ipaddress.ip_network("2a06:98c0:3600::/48")


def load_trusted_proxies(setting: Optional[str] = None) -> list:
    """TRUSTED_PROXIES: comma-separated groups or networks, e.g. "private,cloudflare,203.0.113.0/24".
    "none" trusts nobody. A typo stops the server at startup instead of silently trusting the wrong thing."""
    setting = os.environ.get("TRUSTED_PROXIES", "") if setting is None else setting
    nets = []
    for part in (setting.strip() or "private,cloudflare").split(","):
        part = part.strip().lower()
        if part in ("", "none"):
            continue
        for net in PROXY_GROUPS.get(part, (part,)):
            try:
                nets.append(ipaddress.ip_network(net))
            except ValueError:
                raise ValueError(f"TRUSTED_PROXIES: {net!r} is not a network like 203.0.113.0/24, "
                                 f"or one of: {', '.join(PROXY_GROUPS)}, none") from None
    return nets


TRUSTED_PROXIES = load_trusted_proxies()


def _parse_ip(text: str):
    try:
        ip = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def _trusted(ip, nets) -> bool:
    return (any(ip in net for net in nets if net.version == ip.version)
            and not (ip.version == 6 and ip in _CF_WORKERS))


def client_ip(forwarded_for: str, peer: Optional[str], trusted: Optional[list] = None) -> str:
    """The visitor's address, for rate limiting only.

    peer is who is really connected to us. If it isn't a trusted proxy, it IS the visitor and the
    header is ignored. Otherwise read the header from the right (each proxy appends the address it
    saw) and stop at the first address that isn't a trusted proxy."""
    nets = TRUSTED_PROXIES if trusted is None else trusted
    ip = _parse_ip(peer or "")
    if ip is None:
        return "unknown"
    if not _trusted(ip, nets):
        return _bucket(ip)
    for part in reversed((forwarded_for or "").split(",")):
        if not part.strip():
            continue
        hop = _parse_ip(part)
        if hop is None:
            break    # unreadable: nothing further left can be trusted either
        if not _trusted(hop, nets):
            return _bucket(hop)
    return _bucket(ip)


def _bucket(ip) -> str:
    # One IPv6 customer usually owns a whole /64, so count that as one address.
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


# ------------------ FAILED-LOGIN LIMITER ------------------
class LoginLimiter:
    """Counts recent failed logins in this process's memory.

    Limits of this design: counters reset when the server restarts, and every worker/instance
    counts separately (two workers = twice the attempts). See docs/SECURITY.md."""

    WINDOW = 15 * 60
    PER_ACCOUNT_IP = 5     # one email from one address
    PER_IP = 50            # any emails from one address (trying one password on many accounts)
    MAX_KEYS = 20_000      # memory cap during a flood

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._hits: dict = {}

    @staticmethod
    def _keys(email: str, ip: str):
        return f"acct:{email}|{ip}", f"ip:{ip}"

    def _recent(self, key: str) -> list:
        now = self._clock()
        hits = [t for t in self._hits.get(key, ()) if now - t < self.WINDOW]
        if hits:
            self._hits[key] = hits
        else:
            self._hits.pop(key, None)
        return hits

    def retry_after(self, email: str, ip: str) -> int:
        """Seconds to wait before another attempt, or 0 if allowed now."""
        now, waits = self._clock(), [0]
        for key, limit in zip(self._keys(email, ip), (self.PER_ACCOUNT_IP, self.PER_IP)):
            hits = self._recent(key)
            if len(hits) >= limit:
                waits.append(int(self.WINDOW - (now - hits[-limit])) + 1)
        return max(waits)

    def begin(self, email: str, ip: str) -> float:
        """Count an attempt as failed BEFORE checking the password, so many guesses sent at the
        same moment can't all slip through. succeed()/cancel() take it back."""
        if len(self._hits) >= self.MAX_KEYS:
            for k in list(self._hits):
                self._recent(k)
            while len(self._hits) >= self.MAX_KEYS:
                self._hits.pop(next(iter(self._hits)))
        t = self._clock()
        for key in self._keys(email, ip):
            self._hits.setdefault(key, []).append(t)
        return t

    def _take_back(self, key: str, t: float) -> None:
        hits = self._hits.get(key, [])
        if t in hits:
            hits.remove(t)
        if not hits:
            self._hits.pop(key, None)

    def succeed(self, email: str, ip: str, t: float) -> None:
        acct, addr = self._keys(email, ip)
        self._hits.pop(acct, None)
        self._take_back(addr, t)

    def unlock(self, email: str, ip: str) -> None:
        """After a password reset, earlier wrong guesses from here no longer matter."""
        self._hits.pop(self._keys(email, ip)[0], None)

    def cancel(self, email: str, ip: str, t: float) -> None:
        """The password was never checked (e.g. database error): don't count it."""
        for key in self._keys(email, ip):
            self._take_back(key, t)


# ------------------ RESPONSE HEADERS ------------------
class SecurityHeadersMiddleware:
    """Headers for every API response. no-store: browsers must not keep copies of financial data."""

    HEADERS = [
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
        (b"referrer-policy", b"no-referrer"),
        (b"cache-control", b"no-store"),
    ]

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                have = {k.lower() for k, _ in message.get("headers", [])}
                message["headers"] = list(message.get("headers", [])) + [h for h in self.HEADERS if h[0] not in have]
            await send(message)

        await self.app(scope, receive, send_with_headers)


# ------------------ REQUEST LIMITS ------------------
class RateLimiter:
    """At most `limit` events per `window` seconds for each key, in this process's memory.
    A brake on runaway scripts, not an exact quota: see the limits of LoginLimiter above."""

    MAX_KEYS = 20_000

    def __init__(self, limit: int, window: int, clock=time.monotonic):
        self.limit, self.window, self._clock = limit, window, clock
        self._hits: dict = {}      # key -> [window start, count]

    def wait(self, key: str) -> int:
        """Count one event. 0 if it is allowed, else the seconds until the next window."""
        now = self._clock()
        start, count = self._hits.get(key, (now, 0))
        if now - start >= self.window:
            start, count = now, 0
        if count >= self.limit:
            return int(self.window - (now - start)) + 1
        if key not in self._hits and len(self._hits) >= self.MAX_KEYS:
            self._hits = {k: v for k, v in self._hits.items() if now - v[0] < self.window}
            while len(self._hits) >= self.MAX_KEYS:
                self._hits.pop(next(iter(self._hits)))
        self._hits[key] = (start, count + 1)
        return 0


class BodyLimitMiddleware:
    """Refuse oversized requests (413) before they are parsed. The largest real one, 100 imported
    transactions, is under 60 KB."""

    MAX_BYTES = 256 * 1024

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if declared.isdigit() and int(declared) > self.MAX_BYTES:
            return await self._refuse(send)
        # The size can also be left out (chunked sending), so count what really arrives.
        messages, size = [], 0
        while True:
            message = await receive()
            messages.append(message)
            size += len(message.get("body", b""))
            if size > self.MAX_BYTES:
                return await self._refuse(send)
            if message["type"] != "http.request" or not message.get("more_body"):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _refuse(send):
        await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b'{"detail":"That is too much data for one request."}'})
