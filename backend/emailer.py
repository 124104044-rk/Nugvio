"""Sending email through a provider's web API, and the wording of each email.

Off by default. Nothing is sent, and no provider is contacted, until these are set on the server:
    EMAIL_PROVIDER     resend or brevo
    EMAIL_API_KEY      the provider's key (secret)
    EMAIL_FROM         the sender address you verified with the provider
    EMAIL_DAILY_LIMIT  optional: most emails per day (the default stays inside the free plan)

To add a provider: write a class with the same two methods and add it to PROVIDERS.
Addresses, codes and provider replies are never logged.
"""
import asyncio
import os
from typing import Optional

import httpx

SENDER_NAME = "NugVio"
RETRY_WAITS = (1, 3)      # seconds before the 2nd and 3rd try
LONGEST_WAIT = 10         # even if the provider asks for more


class EmailError(Exception):
    """The email was not accepted. The text is safe to log: no address and no content."""
    def __init__(self, reason: str, temporary: bool):
        super().__init__(reason)
        self.temporary = temporary


class Provider:
    url = ""
    daily_limit = 0
    retry_statuses = {429}    # worth another try, besides every 5xx

    def __init__(self, api_key: str, sender: str, daily_limit: Optional[int] = None):
        self.api_key, self.sender = api_key, sender
        self.daily_limit = self.daily_limit if daily_limit is None else daily_limit

    def request(self, to: str, subject: str, text: str, key: str) -> tuple:
        """(headers, JSON body) for one email. key is the same for every retry of that email."""
        raise NotImplementedError

    async def send(self, to: str, subject: str, text: str, key: str) -> None:
        """Send one plain-text email, trying again after temporary problems. Raises EmailError."""
        headers, body = self.request(to, subject, text, key)
        for wait in (*RETRY_WAITS, None):
            asked = ""
            try:
                async with httpx.AsyncClient() as client:
                    r = await client.post(self.url, headers=headers, json=body, timeout=10.0)
                if r.status_code < 300:
                    return
                error = EmailError(f"provider answered {r.status_code}", r.status_code in self.retry_statuses or r.status_code >= 500)
                asked = r.headers.get("retry-after", "")
            except httpx.HTTPError as e:
                error = EmailError(type(e).__name__, True)
            if wait is None or not error.temporary:
                raise error
            await asyncio.sleep(min(max(wait, int(asked) if asked.isdigit() else 0), LONGEST_WAIT))


class Resend(Provider):
    url = "https://api.resend.com/emails"
    daily_limit = 90          # free plan: 100 a day, 3,000 a month
    # 409: our first try is still being handled. Trying again with the same key can't send it twice.
    retry_statuses = {409, 429}

    def request(self, to, subject, text, key):
        return ({"Authorization": f"Bearer {self.api_key}", "Idempotency-Key": key},
                {"from": f"{SENDER_NAME} <{self.sender}>", "to": [to], "subject": subject, "text": text})


class Brevo(Provider):
    url = "https://api.brevo.com/v3/smtp/email"
    daily_limit = 280         # free plan: 300 a day. Later ones would be queued and arrive expired

    def request(self, to, subject, text, key):
        return ({"api-key": self.api_key},
                {"sender": {"name": SENDER_NAME, "email": self.sender}, "to": [{"email": to}],
                 "subject": subject, "textContent": text})


PROVIDERS = {"resend": Resend, "brevo": Brevo}


def load_mailer(env=os.environ) -> Optional[Provider]:
    """The configured provider, or None when email is off. A half-finished configuration stops the
    server at startup, so it can't look as if codes were being sent."""
    name = env.get("EMAIL_PROVIDER", "").strip().lower()
    if name in ("", "off", "none"):
        return None
    if name not in PROVIDERS:
        raise ValueError(f"EMAIL_PROVIDER must be one of: {', '.join(PROVIDERS)}, off")
    key, sender = env.get("EMAIL_API_KEY", "").strip(), env.get("EMAIL_FROM", "").strip()
    if not key or "@" not in sender or any(c in sender for c in "<>\r\n "):
        raise ValueError("EMAIL_PROVIDER is set, so EMAIL_API_KEY and EMAIL_FROM (just the address) are needed too")
    limit = env.get("EMAIL_DAILY_LIMIT", "").strip()
    if limit and not limit.isdigit():
        raise ValueError("EMAIL_DAILY_LIMIT must be a whole number")
    return PROVIDERS[name](key, sender, int(limit) if limit else None)


# ------------------ WORDING ------------------
# No names and nothing else a visitor typed: anyone can type someone else's address, and their text
# would reach that person looking like a message from NugVio. No links either: nothing to imitate.
_END = "\n\nNugVio will never ask you for this code by phone, chat or email.\n\nNugVio"


def _code_text(what: str, code: str, otherwise: str) -> str:
    return (f"Your code to {what}:\n\n    {code[:4]} {code[4:]}\n\n"
            f"It works for 10 minutes, once. Type it only on the NugVio page where you asked for it.\n\n{otherwise}{_END}")


def message(kind: str, code: str = "") -> tuple:
    """(subject, text) of an email. The code is not in the subject, which shows on a locked phone."""
    return {
        "signup": ("Confirm your email for NugVio", _code_text(
            "finish creating your NugVio account", code,
            "If you didn't ask for this, ignore it. No account is created without the code.")),
        "reset": ("Reset your NugVio password", _code_text(
            "set a new NugVio password", code,
            "If you didn't ask for this, ignore it. Your password stays the same.")),
        "verify": ("Confirm your email for NugVio", _code_text(
            "confirm this email address", code,
            "If you didn't ask for this, don't share the code: someone may have used your address for their account.")),
        "exists": ("You already have a NugVio account",
                   "Someone, probably you, tried to create a NugVio account with this email. You already have one.\n\n"
                   "Log in as usual, or choose \"Forgot password\" on the login page.\n\n"
                   "If it wasn't you, there is nothing to do.\n\nNugVio"),
        "unconfirmed": ("About your NugVio account",
                        "Someone, probably you, asked NugVio about an account with this email. The account exists, but this "
                        "email was never confirmed for it. To protect whoever owns its financial data, we can't reset its "
                        "password by email.\n\nIf it is yours, log in with its password, then confirm your email in Settings. "
                        "If you signed up with someone else's help, ask them for the password.\n\n"
                        "If it isn't yours, there is nothing to do: nobody was given access to your email.\n\nNugVio"),
        "google": ("How to log in to NugVio",
                   "Someone, probably you, asked to reset the NugVio password for this email. Your account has no "
                   "password, because you created it with Google.\n\nChoose \"Continue with Google\" on the login page.\n\n"
                   "If it wasn't you, there is nothing to do.\n\nNugVio"),
        "reset_done": ("Your NugVio password was changed",
                       "The password of your NugVio account was just reset with a code sent to this email. "
                       "All devices were signed out.\n\n"
                       "If this was you, there is nothing to do.\n\n"
                       "If it wasn't, someone can read your email. Change your email password first, then choose "
                       "\"Forgot password\" on the NugVio login page.\n\nNugVio"),
    }[kind]
