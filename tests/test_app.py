import httpx
import pytest
from fastapi.testclient import TestClient

GOOD = """<!doctype html><html lang="en"><head><title>Best Dental Clinic in Kuala Lumpur | Smile Co</title>
<meta name="description" content="Gentle family dentistry in Kuala Lumpur: check-ups, whitening, Invisalign and implants. Book online today with Smile Co.">
<meta name="viewport" content="width=device-width"><link rel="canonical" href="https://smile.test/">
<meta property="og:title" content="Smile Co"><script type="application/ld+json">{}</script></head>
<body><h1>Smile Co</h1><p>""" + "word " * 400 + """</p><a href="/about">About</a><a href="/missing">Gone</a>
<a href="https://other.test/x">ext</a><img src="a.png" alt="clinic"></body></html>"""
BAD = "<html><head></head><body><p>hi</p><img src='x.png'></body></html>"


def site(request: httpx.Request):
    p = request.url.path
    if p in ("", "/"):
        return httpx.Response(200, html=GOOD)
    if p == "/about":
        return httpx.Response(200, html=BAD)
    if p == "/robots.txt":
        return httpx.Response(200, text="User-agent: *")
    return httpx.Response(404, text="nope")


def test_crawl_scores_and_finds_issues():
    from app import audit
    with httpx.Client(transport=httpx.MockTransport(site), follow_redirects=True) as cl:
        r = audit.crawl("https://smile.test", client=cl)
    assert r["pages_crawled"] == 2
    keys = {i["key"] for i in r["issues"]}
    assert {"missing_title", "missing_h1", "missing_viewport", "broken_link", "no_sitemap", "thin_content"} <= keys
    assert "no_robots" not in keys and "no_https" not in keys
    assert r["broken_links"][0]["url"].endswith("/missing")
    assert r["broken_links"][0]["found_on"] == "https://smile.test"
    good = r["pages"][0]
    assert good["issues"] == [], good["issues"]
    assert 0 < r["score"] < 100


@pytest.fixture
def client(tmp_path, monkeypatch):
    from app import db
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    from app.main import app
    with TestClient(app) as tc:
        yield tc


def make_client(tc):
    r = tc.post("/clients", data={"name": "Smile Co", "website": "https://smile.test", "industry": "Dentist"}, follow_redirects=False)
    assert r.status_code == 303
    return r.headers["location"].split("/")[2]


def test_full_workflow_with_mocked_ai(client, monkeypatch):
    from app import ai, audit
    cid = make_client(client)
    assert "Smile Co" in client.get("/").text

    real = audit.crawl
    monkeypatch.setattr(audit, "crawl", lambda url, max_pages=25: real(url, max_pages, client=httpx.Client(transport=httpx.MockTransport(site))))
    r = client.post(f"/clients/{cid}/audit", data={"max_pages": 10})
    assert r.status_code == 200 and "Broken links" in r.text and "missing title" in r.text

    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "keywords", lambda c, seed, n: [
        {"keyword": "dentist kuala lumpur", "cluster": "Local", "intent": "local", "difficulty": "medium", "priority": 1, "content_idea": "Choosing a dentist in KL"}])
    r = client.post(f"/clients/{cid}/keywords/generate", data={"seed": "dentist"})
    assert "Added 1 keywords" in r.text and "dentist kuala lumpur" in r.text
    r = client.post(f"/clients/{cid}/keywords/generate", data={"seed": "dentist"})
    assert "Added 0 keywords" in r.text  # de-duplicated

    monkeypatch.setattr(ai, "content", lambda c, k, kw, n: {"title": "Choosing a Dentist in KL", "meta_description": "m", "body_markdown": "## Why it matters\n\nText"})
    r = client.post(f"/clients/{cid}/content/generate", data={"kind": "blog", "keyword": "dentist kuala lumpur"})
    assert "<h2>Why it matters</h2>" in r.text
    assert "title: Choosing a Dentist in KL" in client.get(f"/clients/{cid}/content/1.md").text

    monkeypatch.setattr(ai, "social", lambda c, t, p, d, n: [
        {"platform": "LinkedIn", "text": "Hello LinkedIn", "hashtags": "#dental", "day_offset": 2},
        {"platform": "X", "text": "Hi X", "hashtags": "", "day_offset": 99}])
    r = client.post(f"/clients/{cid}/social/generate", data={"topic": "launch", "platforms": ["LinkedIn", "X"], "start": "2026-12-01", "days": "14"})
    assert "Created 2 posts" in r.text and "2026-12-03" in r.text and "2026-12-14" in r.text
    csv_text = client.get(f"/clients/{cid}/social.csv").text
    assert "Hello LinkedIn\n\n#dental" in csv_text.replace("\r", "")

    client.post(f"/clients/{cid}/tracking", data={"period": "2026-10", "name": "organic_sessions", "value": 1000})
    client.post(f"/clients/{cid}/tracking", data={"period": "2026-11", "name": "organic_sessions", "value": 1250})
    r = client.post(f"/clients/{cid}/tracking/import", files={"file": ("m.csv", b"period,name,value\n2026-11,leads,12\nbad,row\n")})
    assert "Imported 1 rows" in r.text and "+25.0%" in r.text

    r = client.get(f"/clients/{cid}/report")
    assert r.status_code == 200 and "Marketing report: Smile Co" in r.text and "Choosing a Dentist in KL" in r.text


def test_ai_errors_are_shown_not_crashing(client, monkeypatch):
    from app import ai
    cid = make_client(client)
    def boom(*a, **k):
        raise ai.AIUnavailable("Set ANTHROPIC_API_KEY to enable AI features.")
    monkeypatch.setattr(ai, "keywords", boom)
    r = client.post(f"/clients/{cid}/keywords/generate", data={"seed": "x"})
    assert r.status_code == 200 and "Set ANTHROPIC_API_KEY" in r.text
