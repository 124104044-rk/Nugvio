"""One-time email codes: how they are made, stored, limited and checked.

Every request for a code makes a "ticket" (a long random value kept by the browser page that asked)
and an 8-digit code (sent by email). Both are needed. That way a code works only on the page that asked
for it, and a stranger asking for codes for your address can't disturb or replace yours.

Stored in email_codes: only keyed hashes (HMAC) of the ticket and the code. Without the server's secret
they can't be turned back into a code, even by someone holding a copy of the database.
Stored in email_limits: counters, with the address and IP hashed the same way.
Both collections empty themselves (TTL indexes).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Optional

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

CODE_MINUTES = 10
MAX_TRIES = 5
TICKET_MINUTES = 30          # how long "Send a new code" works on the same page
COOLDOWN_SECONDS = 60        # between two emails to one address
HOUR, DAY = 3600, 86400
PER_EMAIL = ((HOUR, 5), (DAY, 20))
ASKS_PER_IP = ((HOUR, 30),)
TRIES_PER_IP = ((HOUR, 60),)


class CodeError(Exception):
    """Wrong, expired, used up or unknown. Worded the same whether or not an account exists."""


class TooMany(Exception):
    def __init__(self, wait: int):
        super().__init__()
        self.wait = max(1, int(wait))


EXPIRED = "This code has expired or was already used. Please ask for a new one."


class EmailCodes:
    def __init__(self, secret: str):
        # A separate key, so a code hash can never be confused with a login token's signature.
        self._key = hmac.new(secret.encode(), b"nugvio email codes v1", hashlib.sha256).digest()

    def mac(self, *parts: str) -> str:
        return hmac.new(self._key, "\x00".join(parts).encode(), hashlib.sha256).hexdigest()

    # ---------- limits ----------
    async def _count(self, db, key: str, rules, now: datetime) -> None:
        for window, limit in rules:
            slot = int(now.timestamp()) // window
            row = await self._add_one(db, f"{self.mac('limit', key)}:{window}:{slot}", now + timedelta(seconds=2 * window))
            if row["n"] > limit:
                raise TooMany((slot + 1) * window - now.timestamp())

    @staticmethod
    async def _add_one(db, _id: str, expires: datetime) -> dict:
        for last in (False, True):
            try:
                return await db.email_limits.find_one_and_update(
                    {"_id": _id}, {"$inc": {"n": 1}, "$setOnInsert": {"expires_at": expires}},
                    upsert=True, return_document=ReturnDocument.AFTER)
            except DuplicateKeyError:      # two first requests at once: the second try counts
                if last:
                    raise

    async def allow_ask(self, db, email: str, ip: str, now: datetime) -> None:
        """Count a request for an email, or raise TooMany. Done before looking at any account, so the
        answer is the same for every address."""
        await self._count(db, f"ask-ip:{ip}", ASKS_PER_IP, now)
        t = now.timestamp()
        key = self.mac("limit", f"cooldown:{email}")
        try:
            await db.email_limits.update_one(
                {"_id": key, "until": {"$lte": t}},
                {"$set": {"until": t + COOLDOWN_SECONDS, "expires_at": now + timedelta(hours=1)}}, upsert=True)
        except DuplicateKeyError:          # the row exists and "until" is still ahead
            row = await db.email_limits.find_one({"_id": key}) or {}
            raise TooMany(row.get("until", t) - t) from None
        await self._count(db, f"email:{email}", PER_EMAIL, now)

    async def allow_try(self, db, ip: str, now: datetime) -> None:
        await self._count(db, f"try-ip:{ip}", TRIES_PER_IP, now)

    async def allow_send(self, db, limit: int, now: datetime) -> bool:
        """The daily total for the whole site, which keeps it inside the provider's free plan."""
        try:
            await self._count(db, "sent", ((DAY, limit),), now)
        except TooMany:
            return False
        return True

    # ---------- codes ----------
    def _fresh(self, ticket: str, now: datetime) -> tuple:
        code = f"{secrets.randbelow(10 ** 8):08d}"
        return code, {"code_hash": self.mac("code", ticket, code), "tries": 0,
                      "until": now.timestamp() + CODE_MINUTES * 60,
                      "expires_at": now + timedelta(minutes=TICKET_MINUTES)}

    async def create(self, db, purpose: str, email: str, now: datetime, **data) -> tuple:
        """Returns (ticket, code). Also called for addresses without an account (the code is then
        simply not sent), so both cases look and behave the same from outside."""
        ticket = secrets.token_urlsafe(32)
        code, fields = self._fresh(ticket, now)
        await db.email_codes.insert_one({"_id": self.mac("ticket", ticket), "purpose": purpose, "email": email,
                                         "email_key": self.mac("email", email), **data, **fields})
        return ticket, code

    async def find(self, db, ticket: str, now: datetime) -> Optional[dict]:
        row = await db.email_codes.find_one({"_id": self.mac("ticket", ticket)})
        if row and row["expires_at"].replace(tzinfo=now.tzinfo) > now:     # TTL clean-up can be a minute late
            return row
        return None

    async def renew(self, db, ticket: str, now: datetime) -> Optional[str]:
        """A new code for the same page. The old one stops working."""
        code, fields = self._fresh(ticket, now)
        r = await db.email_codes.update_one({"_id": self.mac("ticket", ticket)}, {"$set": fields})
        return code if r.matched_count else None

    async def check(self, db, purpose: str, ticket: str, code: str, now: datetime) -> dict:
        """The stored request if the code is right, else CodeError. Counts the try before comparing,
        in one database step, so many guesses at once can't get more than MAX_TRIES."""
        row = await db.email_codes.find_one_and_update(
            {"_id": self.mac("ticket", ticket), "purpose": purpose, "until": {"$gt": now.timestamp()}, "tries": {"$lt": MAX_TRIES}},
            {"$inc": {"tries": 1}}, return_document=ReturnDocument.AFTER)
        if not row:
            raise CodeError(EXPIRED)
        given = self.mac("code", ticket, "".join(c for c in code if c in "0123456789"))
        if not hmac.compare_digest(given, row["code_hash"]):
            left = MAX_TRIES - row["tries"]
            raise CodeError(f"That code isn't right. {left} {'try' if left == 1 else 'tries'} left." if left else
                            "That code isn't right. Please ask for a new one.")
        return row

    async def use(self, db, row: dict) -> None:
        """Use up a checked code. Only one request can: the others get CodeError."""
        gone = await db.email_codes.find_one_and_delete({"_id": row["_id"], "code_hash": row["code_hash"]})
        if not gone:
            raise CodeError(EXPIRED)

    async def forget(self, db, email: str) -> None:
        await db.email_codes.delete_many({"email_key": self.mac("email", email)})


async def create_indexes(db) -> None:
    await db.email_codes.create_index("expires_at", expireAfterSeconds=0)
    await db.email_codes.create_index("email_key")
    await db.email_limits.create_index("expires_at", expireAfterSeconds=0)
