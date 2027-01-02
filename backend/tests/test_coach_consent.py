"""Nothing goes to Gemini before the user agreed, and agreeing can be taken back. Offline."""
import pytest

from test_features import app  # noqa: F401


@pytest.fixture
def strict(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.server, "_coach_allowed", app.server.coach_rule)
    app.asked = []

    async def fake(body, user, rid, deadline, run):
        app.asked.append(user["id"])
        return {"reply": "Hi", "actions": []}
    monkeypatch.setattr(app.server, "_coach_reply", fake)
    return app


def ask(app, h=None): return app.call("POST", "/coach/chat", h=h or app.h, json={"session_id": "s", "text": "How am I doing?"})  # noqa: F811


def test_the_coach_waits_for_consent(strict):
    r = ask(strict)
    assert r["error"] == "consent" and strict.asked == []
    assert strict.db(strict.server.db.coach_messages.count_documents({})) == 0      # the question isn't kept either
    assert strict.patch("/me", coach_ok=True)["coach_ok_at"]
    assert ask(strict)["reply"] == "Hi" and strict.asked == [strict.uid]


def test_consent_can_be_taken_back_and_is_personal(strict):
    strict.patch("/me", coach_ok=True)
    h2, _ = strict.register("o@x.in")
    assert ask(strict, h2)["error"] == "consent"
    assert "coach_ok_at" not in strict.patch("/me", coach_ok=False)
    assert ask(strict)["error"] == "consent" and strict.asked == []


def test_other_profile_changes_do_not_touch_consent(strict):
    strict.patch("/me", name="New")
    assert ask(strict)["error"] == "consent"
    strict.patch("/me", coach_ok=True)
    strict.patch("/me", name="Newer", emergency_months=3)
    assert ask(strict)["reply"] == "Hi"
