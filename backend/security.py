"""Login protection, password rules and response headers.

Kept apart from server.py so each rule can be read and tested on its own. Nothing here touches
the database.
"""
import ipaddress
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
# Cloudflare's published proxy ranges (https://www.cloudflare.com/ips/). Render's public traffic
# passes through Cloudflare.
_PROXY_NETS = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
    "2a06:98c0::/29", "2c0f:f248::/32",
)] + [ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "127.0.0.0/8", "::1/128", "fc00::/7",
)]


def _parse_ip(text: str):
    try:
        ip = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def client_ip(forwarded_for: str, peer: Optional[str]) -> str:
    """The visitor's address, for rate limiting only.

    X-Forwarded-For is a list that each proxy APPENDS to, and a visitor can send their own fake
    entries, which end up on the left. So read from the right and skip our own proxies (Cloudflare
    and private addresses): the first address left is the one a trusted proxy actually saw."""
    for part in reversed((forwarded_for or "").split(",")):
        if not part.strip():
            continue
        ip = _parse_ip(part)
        if ip is None:
            break    # garbage can only come from the visitor: nothing further left is trustworthy
        if not any(ip in net for net in _PROXY_NETS if net.version == ip.version):
            return _bucket(ip)
    ip = _parse_ip(peer or "")
    return _bucket(ip) if ip else "unknown"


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
