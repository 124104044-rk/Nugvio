"""Shared test setup.

Default run = OFFLINE: in-memory Mongo, fake Gemini, no internet. Real network connections are
blocked so a test can never reach production or a preview deployment by accident.

LIVE_TESTS talk to a running server over HTTP and write data to it. They are skipped unless you
point them at a server on your own computer:
    NUGVIO_LIVE_TEST_URL=http://127.0.0.1:8001 python -m pytest tests/test_investments.py
"""
import os
import socket
from urllib.parse import urlparse

import pytest

LIVE_TESTS = ["test_investments.py", "test_new_features.py", "test_regression_polish.py"]
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

_live_url = os.environ.get("NUGVIO_LIVE_TEST_URL", "").strip()
collect_ignore = []
if _live_url:
    if urlparse(_live_url).hostname not in LOCAL_HOSTS:
        raise pytest.UsageError("NUGVIO_LIVE_TEST_URL must be a server on this computer (localhost). "
                                "These tests write data: never run them against a deployed site.")
    os.environ["REACT_APP_BACKEND_URL"] = _live_url
else:
    # Their built-in default is an old hosted preview, so they must not even be imported.
    collect_ignore = LIVE_TESTS


@pytest.fixture(autouse=True)
def _no_internet(monkeypatch):
    real_connect = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in LOCAL_HOSTS:
            raise RuntimeError(f"Tests may not open network connections (tried {address[0]})")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture(autouse=True)
def _fast_password_hashing(monkeypatch):
    """bcrypt is slow on purpose (12 rounds). Tests use the minimum so the suite stays quick;
    the algorithm is the same and production is not affected."""
    import bcrypt
    real = bcrypt.gensalt
    monkeypatch.setattr(bcrypt, "gensalt", lambda rounds=4, prefix=b"2b": real(4, prefix))
