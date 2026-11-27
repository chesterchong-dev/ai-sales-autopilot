"""Autopilot: one click runs the whole marketing campaign for a client.

Steps run in the background; independent steps run in parallel. A failed step is recorded and the run carries
on with the steps that don't depend on it.
"""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import ai, audit, db, publish

STEPS = [
    ("audit", "Audit the website for SEO problems"),
    ("advice", "Write the SEO fix plan"),
    ("keywords", "Research keywords"),
    ("strategy", "Write the 90-day marketing strategy"),
    ("content", "Write blog articles and a landing page"),
    ("social", "Plan 30 days of social media posts"),
    ("ads", "Create Google and Meta ad campaigns"),
    ("email", "Write an email campaign"),
    ("gbp", "Write Google Business Profile posts"),
    ("publish", "Publish articles to WordPress as drafts"),
]
AI_STEPS = {"advice", "keywords", "strategy", "content", "social", "ads", "email", "gbp"}
N_ARTICLES = 3

_lock = threading.Lock()
_active: set[int] = set()  # client ids with a run in progress


class Run:
    def __init__(self, run_id: int, client: dict):
        self.id, self.c = run_id, client
        self.steps = [{"key": k, "label": l, "status": "waiting", "detail": "", "link": ""} for k, l in STEPS]
        self.lock = threading.Lock()
        self.audit_result, self.audit_id = None, None
        self.kws: list[dict] = []
        self._save()

    def _save(self):
        db.run("UPDATE runs SET steps_json=? WHERE id=?", json.dumps(self.steps), self.id)

    def set(self, key, status, detail="", link=""):
        with self.lock:
            for s in self.steps:
                if s["key"] == key:
                    s.update(status=status, detail=detail, link=link or s["link"])
            self._save()

    def step(self, key, fn):
        """Run one step, recording success or failure; never raises."""
        if key in AI_STEPS and not ai.available():
            self.set(key, "skipped", "AI is off: set ANTHROPIC_API_KEY")
            return
        self.set(key, "running")
        t0 = time.monotonic()
        try:
            detail, link = fn()
            self.set(key, "done", f"{detail} ({time.monotonic() - t0:.0f}s)", link)
        except Exception as e:  # keep going with the rest of the campaign
            self.set(key, "failed", str(e)[:300])


def start(client_id: int, trigger: str = "manual") -> int | None:
    """Start a run in the background. Returns the run id, or None if one is already running."""
    with _lock:
        if client_id in _active:
            return None
        _active.add(client_id)
    c = db.one("SELECT * FROM clients WHERE id=?", client_id)
    run_id = db.insert("runs", client_id=client_id, trigger=trigger)
    threading.Thread(target=_execute, args=(run_id, c), daemon=True).start()
    return run_id


def is_running(client_id: int) -> bool:
    return client_id in _active


def _execute(run_id: int, c: dict):
    r = Run(run_id, c)
    cid = c["id"]
    try:
        # Phase 1: audit and keyword research don't depend on anything
        with ThreadPoolExecutor(4) as ex:
            ex.submit(r.step, "audit", lambda: _audit(r))
            ex.submit(r.step, "keywords", lambda: _keywords(r))
        # Phase 2: everything that builds on the audit and keywords, in parallel
        with ThreadPoolExecutor(8) as ex:
            if r.audit_result:
                ex.submit(r.step, "advice", lambda: _advice(r))
            else:
                r.set("advice", "skipped", "No audit to work from")
            ex.submit(r.step, "strategy", lambda: _strategy(r))
            ex.submit(r.step, "content", lambda: _content(r))
            ex.submit(r.step, "social", lambda: _social(r))
            ex.submit(r.step, "ads", lambda: _ads(r))
            ex.submit(r.step, "email", lambda: _single(r, "email", "email campaign"))
            ex.submit(r.step, "gbp", lambda: _single(r, "gbp", "Google Business Profile posts"))
        # Phase 3: publish
        if publish.configured(c):
            r.step("publish", lambda: _publish(r))
        else:
            r.set("publish", "skipped", "WordPress not connected (Client settings)")
        failed = any(s["status"] == "failed" for s in r.steps)
        db.run("UPDATE runs SET status=?, finished_at=? WHERE id=?", "done_with_errors" if failed else "done", db.now(), run_id)
    except Exception:
        db.run("UPDATE runs SET status='failed', finished_at=? WHERE id=?", db.now(), run_id)
    finally:
        with _lock:
            _active.discard(cid)


# ---------------- steps ----------------

def _audit(r: Run):
    res = audit.crawl(r.c["website"], max_pages=30)
    if not res["pages_crawled"]:
        why = f" ({res['broken_links'][0]['status']})" if res["broken_links"] else ""
        raise RuntimeError(f"Could not load the website{why}")
    aid = db.insert("audits", client_id=r.c["id"], score=res["score"], pages_crawled=res["pages_crawled"],
                    result_json=audit.to_json(res))
    r.audit_result, r.audit_id = res, aid
    return f"Score {res['score']}/100, {res['pages_crawled']} pages, {len(res['issues'])} issue types", f"/clients/{r.c['id']}/audit?id={aid}"


def _advice(r: Run):
    text = ai.audit_advice(r.c, r.audit_result)
    db.run("UPDATE audits SET ai_summary=? WHERE id=?", text, r.audit_id)
    return "Fix plan ready", f"/clients/{r.c['id']}/audit?id={r.audit_id}"


def _keywords(r: Run):
    cid = r.c["id"]
    items = ai.keywords(r.c, r.c["industry"], 30)
    existing = {k["keyword"].lower() for k in db.all_rows("SELECT keyword FROM keywords WHERE client_id=?", cid)}
    added = 0
    for k in items:
        if k["keyword"].lower() not in existing:
            db.insert("keywords", client_id=cid, **{f: k[f] for f in ("keyword", "cluster", "intent", "difficulty", "priority", "content_idea")})
            added += 1
    r.kws = sorted(items, key=lambda k: k["priority"])
    return f"{added} new keywords", f"/clients/{cid}/keywords"


def _save_content(r: Run, kind, title, keyword, body, meta=""):
    return db.insert("content", client_id=r.c["id"], kind=kind, title=title, target_keyword=keyword, body=body,
                     meta_description=meta)


def _need_keywords(r: Run):
    if not r.kws:
        raise RuntimeError("Keyword research did not finish, so there is nothing to target")


def _strategy(r: Run):
    text = ai.strategy(r.c, r.audit_result, r.kws)
    xid = _save_content(r, "strategy", f"90-day marketing strategy ({date.today():%b %Y})", "", text)
    return "Strategy ready", f"/clients/{r.c['id']}/content/{xid}"


def _content(r: Run):
    _need_keywords(r)
    done = set(k["target_keyword"].lower() for k in db.all_rows("SELECT target_keyword FROM content WHERE client_id=?", r.c["id"]))
    info = [k for k in r.kws if k["intent"] in ("informational", "commercial") and k["keyword"].lower() not in done][:N_ARTICLES]
    buy = next((k for k in r.kws if k["intent"] in ("transactional", "local", "commercial") and k["keyword"].lower() not in done), r.kws[0])
    jobs = [("blog", k["keyword"], f"Working title: {k['content_idea']}") for k in info] + [("landing", buy["keyword"], "")]
    with ThreadPoolExecutor(len(jobs)) as ex:
        outs = list(ex.map(lambda j: (j, _try(lambda: ai.content(r.c, *j))), jobs))
    made = 0
    for (kind, kw, _), out in outs:
        if isinstance(out, dict):
            _save_content(r, kind, out["title"], kw, out["body_markdown"], out["meta_description"])
            made += 1
    if not made:
        raise RuntimeError(str(outs[0][1]))
    return f"{made} of {len(jobs)} pieces written", f"/clients/{r.c['id']}/content"


def _try(fn):
    try:
        return fn()
    except Exception as e:
        return e


def _single(r: Run, kind: str, what: str):
    _need_keywords(r)
    kw = r.kws[0]["keyword"]
    out = ai.content(r.c, kind, kw)
    xid = _save_content(r, kind, out["title"], kw, out["body_markdown"], out["meta_description"])
    return f"{what.capitalize()} ready", f"/clients/{r.c['id']}/content/{xid}"


def _social(r: Run):
    topic = "; ".join(k["content_idea"] for k in r.kws[:6]) or r.c["industry"]
    platforms = ["LinkedIn", "Facebook", "Instagram"]
    posts = ai.social(r.c, topic, platforms, days=30, per_platform=8)
    start = date.today() + timedelta(days=1)
    for p in posts:
        day = start + timedelta(days=max(0, min(p["day_offset"], 29)))
        db.insert("social_posts", client_id=r.c["id"], platform=p["platform"], text=p["text"], hashtags=p["hashtags"],
                  scheduled_for=day.isoformat())
    return f"{len(posts)} posts scheduled from {start}", f"/clients/{r.c['id']}/social"


def _ads(r: Run):
    text = ai.ads(r.c, r.kws)
    xid = _save_content(r, "ads", f"Ad campaigns ({date.today():%b %Y})", "", text)
    return "Google and Meta ads ready", f"/clients/{r.c['id']}/content/{xid}"


def _publish(r: Run):
    items = db.all_rows("SELECT * FROM content WHERE client_id=? AND kind IN ('blog','landing') AND status='draft'", r.c["id"])
    ok, errors = 0, []
    for it in items:
        try:
            publish.wordpress(r.c, it, status="draft")
            db.run("UPDATE content SET status='in review' WHERE id=?", it["id"])
            ok += 1
        except publish.PublishError as e:
            errors.append(str(e))
            if "login" in str(e):
                break
    if errors and not ok:
        raise RuntimeError(errors[0])
    return f"{ok} drafts sent to WordPress for approval" + (f"; {len(errors)} failed" if errors else ""), ""


# ---------------- monthly schedule ----------------

def _due_monthly():
    rows = db.all_rows("""SELECT c.id, (SELECT MAX(created_at) FROM runs WHERE client_id=c.id) AS last
                          FROM clients c WHERE c.autopilot_monthly=1""")
    cutoff = (date.today() - timedelta(days=30)).isoformat()
    return [r["id"] for r in rows if not r["last"] or r["last"][:10] <= cutoff]


def scheduler(stop: threading.Event, every_seconds: int = 3600):
    """Background loop: re-run Autopilot for clients that opted into monthly runs."""
    while not stop.wait(every_seconds):
        for cid in _due_monthly():
            start(cid, trigger="monthly")
