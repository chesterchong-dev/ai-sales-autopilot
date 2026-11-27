import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.test_app import site

KWS = [
    {"keyword": "teeth whitening kl", "cluster": "Whitening", "intent": "transactional", "difficulty": "medium", "priority": 1, "content_idea": "Whitening prices in KL"},
    {"keyword": "how long does whitening last", "cluster": "Whitening", "intent": "informational", "difficulty": "low", "priority": 1, "content_idea": "How long whitening lasts"},
    {"keyword": "invisalign vs braces", "cluster": "Aligners", "intent": "commercial", "difficulty": "medium", "priority": 2, "content_idea": "Invisalign vs braces"},
]


@pytest.fixture
def tc(tmp_path, monkeypatch):
    from app import ai, audit, db
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    real = audit.crawl
    monkeypatch.setattr(audit, "crawl", lambda url, max_pages=25: real(url, max_pages, client=httpx.Client(transport=httpx.MockTransport(site))))
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "keywords", lambda c, seed, n: KWS)
    monkeypatch.setattr(ai, "audit_advice", lambda c, r: "## Fix plan\nDo things")
    monkeypatch.setattr(ai, "strategy", lambda c, a, k: "## Positioning\nBe great")
    monkeypatch.setattr(ai, "ads", lambda c, k: "## Google Search ads\nHeadline")
    monkeypatch.setattr(ai, "content", lambda c, kind, kw, notes="": {"title": f"{kind}: {kw}", "meta_description": "m", "body_markdown": "Body"})
    monkeypatch.setattr(ai, "social", lambda c, t, p, days=14, per_platform=3: [{"platform": "LinkedIn", "text": f"Post {i}", "hashtags": "", "day_offset": i} for i in range(24)])
    from app.main import app
    with TestClient(app) as client:
        yield client


def wait(cid):
    from app import autopilot, db
    for _ in range(200):
        if not autopilot.is_running(int(cid)):
            break
        time.sleep(0.05)
    return db.one("SELECT * FROM runs WHERE client_id=? ORDER BY id DESC", int(cid))


def test_one_click_from_new_client_runs_whole_campaign(tc, monkeypatch):
    from app import db, publish
    sent = []
    monkeypatch.setattr(publish, "wordpress", lambda c, item, status="draft", client=None: sent.append((item["kind"], status)) or "https://x/?p=1")
    r = tc.post("/clients", data={"name": "Smile", "website": "https://smile.test", "industry": "Dentist",
                                  "wp_url": "https://smile.test", "wp_user": "admin", "wp_app_password": "abcd efgh",
                                  "run_autopilot": "1"}, follow_redirects=False)
    assert "/autopilot?run=" in r.headers["location"]
    cid = r.headers["location"].split("/")[2]
    run = wait(cid)
    steps = {s["key"]: s for s in json.loads(run["steps_json"])}
    assert run["status"] == "done", [(k, s["detail"]) for k, s in steps.items() if s["status"] != "done"]
    assert all(s["status"] == "done" for s in steps.values())

    kinds = [x["kind"] for x in db.all_rows("SELECT kind FROM content WHERE client_id=?", cid)]
    assert sorted(kinds) == sorted(["strategy", "ads", "email", "gbp", "landing", "blog", "blog"])
    assert db.one("SELECT COUNT(*) n FROM social_posts WHERE client_id=?", cid)["n"] == 24
    assert db.one("SELECT ai_summary FROM audits WHERE client_id=?", cid)["ai_summary"].startswith("## Fix plan")
    assert sorted(sent) == [("blog", "draft"), ("blog", "draft"), ("landing", "draft")]  # drafts only, never live
    page = tc.get(f"/clients/{cid}/autopilot").text
    assert "Open client report" in page and "✅" in page


def test_failed_step_does_not_stop_the_rest(tc, monkeypatch):
    from app import ai
    def boom(*a, **k):
        raise ai.AIUnavailable("Rate limited")
    monkeypatch.setattr(ai, "strategy", boom)
    r = tc.post("/clients", data={"name": "Smile", "website": "https://smile.test", "run_autopilot": "1"}, follow_redirects=False)
    cid = r.headers["location"].split("/")[2]
    run = wait(cid)
    steps = {s["key"]: s for s in json.loads(run["steps_json"])}
    assert run["status"] == "done_with_errors"
    assert steps["strategy"]["status"] == "failed" and "Rate limited" in steps["strategy"]["detail"]
    assert steps["content"]["status"] == "done" and steps["social"]["status"] == "done"
    assert steps["publish"]["status"] == "skipped"  # no WordPress connected


def test_wordpress_publish_sends_draft_with_app_password():
    from app import publish
    seen = {}
    def wp(req: httpx.Request):
        seen["url"], seen["auth"], seen["body"] = str(req.url), req.headers["authorization"], json.loads(req.content)
        return httpx.Response(201, json={"id": 7, "link": "https://smile.test/?p=7"})
    c = {"wp_url": "smile.test", "wp_user": "admin", "wp_app_password": "abcd efgh"}
    link = publish.wordpress(c, {"kind": "landing", "title": "T", "body": "## Hi", "meta_description": "d"},
                             client=httpx.Client(transport=httpx.MockTransport(wp)))
    assert link == "https://smile.test/?p=7"
    assert seen["url"] == "https://smile.test/wp-json/wp/v2/pages"
    assert seen["body"]["status"] == "draft" and "<h2>Hi</h2>" in seen["body"]["content"]
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401)))
    with pytest.raises(publish.PublishError, match="login"):
        publish.wordpress(c, {"kind": "blog", "title": "T", "body": "x"}, client=bad)


def test_monthly_schedule_picks_due_clients(tc):
    from app import autopilot, db
    a = db.insert("clients", name="A", website="a.test", autopilot_monthly=1)
    b = db.insert("clients", name="B", website="b.test", autopilot_monthly=1)
    db.insert("clients", name="C", website="c.test", autopilot_monthly=0)
    db.insert("runs", client_id=b, status="done", created_at=db.now())
    assert autopilot._due_monthly() == [a]
