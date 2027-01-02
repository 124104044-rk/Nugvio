"""Every address the website calls must exist in the backend with that method. Offline."""
import re
from pathlib import Path

from test_features import app  # noqa: F401

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"


def website_calls():
    for f in [*SRC.rglob("*.jsx"), *SRC.rglob("*.js")]:
        if "__tests__" in f.parts:
            continue
        text = f.read_text()
        for method, path in re.findall(r"""\b(get|postOnce|post|patch|delete)\(\s*["'`](/[^"'`]+)""", text):
            yield f.name, "POST" if method == "postOnce" else method.upper(), path
        for path in re.findall(r"""useLoad\(\s*["'`]([^"'`]+)""", text):
            yield f.name, "GET", path


def test_every_call_from_the_website_has_a_route(app):  # noqa: F811
    routes = [(m, r.path_regex) for r in app.server.api.routes for m in getattr(r, "methods", None) or ()]
    calls = set(website_calls())
    assert len(calls) > 40                                    # the search itself still works
    missing = [c for c in calls
               if not any(m == c[1] and rx.match("/api" + re.sub(r"\$\{[^}]*\}", "x", c[2]).split("?")[0]) for m, rx in routes)]
    assert missing == []


def test_insights_come_from_the_action_center(app):  # noqa: F811
    """The older live test asked for /insights/summary, which never existed; this is the real contract."""
    app.post("/debts", name="Card", balance=50_000, apr=40, min_payment=2000)
    insights = app.get("/action-center")["insights"]
    assert insights and all(i["title"] and i["message"] and i["route"].startswith("/app/") for i in insights)
    app.get("/insights/summary", 404)
