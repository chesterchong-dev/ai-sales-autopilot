"""Agency Marketing Suite - web app."""
import csv
import io
import json
import threading
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import markdown as md
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from . import ai, audit, autopilot, db, publish

BASE = Path(__file__).parent


@asynccontextmanager
async def lifespan(_app):
    db.init()
    stop = threading.Event()
    threading.Thread(target=autopilot.scheduler, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="Agency Marketing Suite", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
tpl = Jinja2Templates(directory=BASE / "templates")
tpl.env.filters["md"] = lambda s: Markup(md.markdown(s or "", extensions=["tables", "fenced_code"]))
tpl.env.globals["ai_on"] = ai.available

PLATFORMS = list(ai.PLATFORM_RULES)
METRICS = {
    "organic_sessions": "Organic sessions",
    "keywords_top10": "Keywords in top 10",
    "avg_position": "Avg. Google position",
    "leads": "Leads / enquiries",
    "conversions": "Conversions",
    "social_followers": "Social followers",
    "social_engagement": "Social engagements",
    "ad_spend": "Ad spend",
    "revenue": "Attributed revenue",
}


def get_client(cid: int) -> dict:
    c = db.one("SELECT * FROM clients WHERE id=?", cid)
    if not c:
        raise HTTPException(404, "Client not found")
    return c


def page(request: Request, name: str, **ctx):
    return tpl.TemplateResponse(request, name, ctx)


def back(cid: int, tab: str, msg: str = "", err: str = ""):
    q = f"?msg={quote(msg)}" if msg else (f"?err={quote(err)}" if err else "")
    return RedirectResponse(f"/clients/{cid}/{tab}{q}", status_code=303)


def sparkline(values: list[float], w=220, h=48) -> str:
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    step = w / (len(values) - 1)
    pts = " ".join(f"{i * step:.1f},{h - 4 - (v - lo) / span * (h - 8):.1f}" for i, v in enumerate(values))
    return Markup(f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><polyline points="{pts}"/></svg>')


# ---------------- dashboard & clients ----------------

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    clients = db.all_rows(
        """SELECT c.*,
             (SELECT score FROM audits a WHERE a.client_id=c.id ORDER BY id DESC LIMIT 1) AS score,
             (SELECT COUNT(*) FROM keywords k WHERE k.client_id=c.id) AS n_kw,
             (SELECT COUNT(*) FROM content x WHERE x.client_id=c.id) AS n_content,
             (SELECT COUNT(*) FROM social_posts s WHERE s.client_id=c.id) AS n_social
           FROM clients c ORDER BY c.name"""
    )
    return page(request, "dashboard.html", clients=clients)


@app.get("/clients/new", response_class=HTMLResponse)
def new_client(request: Request):
    return page(request, "client_form.html", c=None)


CLIENT_FIELDS = ("name", "website", "industry", "audience", "location", "tone", "competitors", "goal", "budget",
                 "wp_url", "wp_user", "wp_app_password")


async def client_form(request: Request) -> dict:
    form = await request.form()
    data = {f: (form.get(f) or "").strip() for f in CLIENT_FIELDS}
    if not data["name"] or not data["website"]:
        raise HTTPException(400, "Business name and website are required")
    data["tone"] = data["tone"] or "professional, friendly"
    data["autopilot_monthly"] = 1 if form.get("autopilot_monthly") else 0
    data["_run"] = bool(form.get("run_autopilot"))
    return data


@app.post("/clients")
async def create_client(request: Request):
    data = await client_form(request)
    run_now = data.pop("_run")
    cid = db.insert("clients", **data)
    if run_now:
        return _start_autopilot(cid)
    return RedirectResponse(f"/clients/{cid}/overview", status_code=303)


@app.get("/clients/{cid}/edit", response_class=HTMLResponse)
def edit_client(request: Request, cid: int):
    return page(request, "client_form.html", c=get_client(cid))


@app.post("/clients/{cid}")
async def update_client(request: Request, cid: int):
    old = get_client(cid)
    data = await client_form(request)
    run_now = data.pop("_run")
    if not data["wp_app_password"]:  # blank means "keep the saved one"
        data["wp_app_password"] = old["wp_app_password"]
    db.run(f"UPDATE clients SET {', '.join(f'{k}=?' for k in data)} WHERE id=?", *data.values(), cid)
    if run_now:
        return _start_autopilot(cid)
    return back(cid, "overview", msg="Client saved")


# ---------------- Autopilot ----------------

def _start_autopilot(cid: int, trigger: str = "manual"):
    run_id = autopilot.start(cid, trigger)
    if run_id is None:
        return back(cid, "autopilot", err="Autopilot is already running for this client")
    return RedirectResponse(f"/clients/{cid}/autopilot?run={run_id}", status_code=303)


@app.post("/clients/{cid}/autopilot")
def autopilot_start(cid: int):
    get_client(cid)
    return _start_autopilot(cid)


@app.post("/autopilot/all")
def autopilot_all():
    started = [r["id"] for r in db.all_rows("SELECT id FROM clients") if autopilot.start(r["id"])]
    return RedirectResponse(f"/?msg={quote(f'Autopilot started for {len(started)} clients')}", status_code=303)


@app.get("/clients/{cid}/autopilot", response_class=HTMLResponse)
def autopilot_page(request: Request, cid: int, run: int | None = None):
    c = get_client(cid)
    runs = db.all_rows("SELECT id, status, trigger, created_at, finished_at FROM runs WHERE client_id=? ORDER BY id DESC LIMIT 12", cid)
    row = db.one("SELECT * FROM runs WHERE id=? AND client_id=?", run, cid) if run else (
        db.one("SELECT * FROM runs WHERE id=?", runs[0]["id"]) if runs else None)
    steps = json.loads(row["steps_json"]) if row else []
    return page(request, "autopilot.html", c=c, tab="autopilot", row=row, steps=steps, runs=runs,
                step_list=autopilot.STEPS, running=bool(row and row["status"] == "running"),
                wp=publish.configured(c))


@app.post("/clients/{cid}/delete")
def delete_client(cid: int):
    db.run("DELETE FROM clients WHERE id=?", cid)
    return RedirectResponse("/", status_code=303)


@app.get("/clients/{cid}/overview", response_class=HTMLResponse)
def overview(request: Request, cid: int):
    c = get_client(cid)
    audits = db.all_rows("SELECT id, score, pages_crawled, created_at FROM audits WHERE client_id=? ORDER BY id", cid)
    upcoming = db.all_rows("SELECT * FROM social_posts WHERE client_id=? AND status!='published' ORDER BY scheduled_for LIMIT 5", cid)
    stats = db.one("""SELECT (SELECT COUNT(*) FROM keywords WHERE client_id=?) kw,
                             (SELECT COUNT(*) FROM content WHERE client_id=?) content,
                             (SELECT COUNT(*) FROM content WHERE client_id=? AND status='published') published,
                             (SELECT COUNT(*) FROM social_posts WHERE client_id=?) social""", cid, cid, cid, cid)
    return page(request, "overview.html", c=c, tab="overview", audits=audits, upcoming=upcoming, stats=stats,
                trend=sparkline([a["score"] for a in audits]))


# ---------------- SEO audit ----------------

@app.get("/clients/{cid}/audit", response_class=HTMLResponse)
def audit_page(request: Request, cid: int, id: int | None = None):
    c = get_client(cid)
    history = db.all_rows("SELECT id, score, pages_crawled, created_at FROM audits WHERE client_id=? ORDER BY id DESC", cid)
    row = (db.one("SELECT * FROM audits WHERE id=? AND client_id=?", id, cid) if id
           else db.one("SELECT * FROM audits WHERE client_id=? ORDER BY id DESC LIMIT 1", cid))
    result = json.loads(row["result_json"]) if row else None
    return page(request, "audit.html", c=c, tab="audit", history=history, row=row, result=result, checks=audit.CHECKS)


@app.post("/clients/{cid}/audit")
def run_audit(cid: int, max_pages: int = Form(25)):
    c = get_client(cid)
    try:
        result = audit.crawl(c["website"], max_pages=max(1, min(max_pages, 200)))
    except Exception as e:  # bad URL, DNS failure, etc.
        return back(cid, "audit", err=f"Audit failed: {e}")
    if not result["pages_crawled"]:
        why = f" ({result['broken_links'][0]['status']})" if result["broken_links"] else ""
        return back(cid, "audit", err=f"Could not load any pages from {c['website']}{why}. Check the URL.")
    aid = db.insert("audits", client_id=cid, score=result["score"], pages_crawled=result["pages_crawled"],
                    result_json=audit.to_json(result))
    return RedirectResponse(f"/clients/{cid}/audit?id={aid}", status_code=303)


@app.post("/clients/{cid}/audit/{aid}/advice")
def audit_advice(cid: int, aid: int):
    c = get_client(cid)
    row = db.one("SELECT * FROM audits WHERE id=? AND client_id=?", aid, cid)
    if not row:
        raise HTTPException(404)
    try:
        text = ai.audit_advice(c, json.loads(row["result_json"]))
    except ai.AIUnavailable as e:
        return RedirectResponse(f"/clients/{cid}/audit?id={aid}&err={quote(str(e))}", status_code=303)
    db.run("UPDATE audits SET ai_summary=? WHERE id=?", text, aid)
    return RedirectResponse(f"/clients/{cid}/audit?id={aid}", status_code=303)


# ---------------- keywords ----------------

@app.get("/clients/{cid}/keywords", response_class=HTMLResponse)
def keywords_page(request: Request, cid: int):
    c = get_client(cid)
    kws = db.all_rows("SELECT * FROM keywords WHERE client_id=? ORDER BY priority, cluster, keyword", cid)
    clusters: dict[str, list] = {}
    for k in kws:
        clusters.setdefault(k["cluster"] or "Other", []).append(k)
    return page(request, "keywords.html", c=c, tab="keywords", clusters=clusters, total=len(kws), kinds=ai.KINDS)


@app.post("/clients/{cid}/keywords/generate")
def keywords_generate(cid: int, seed: str = Form(""), count: int = Form(25)):
    c = get_client(cid)
    try:
        items = ai.keywords(c, seed, max(5, min(count, 60)))
    except ai.AIUnavailable as e:
        return back(cid, "keywords", err=str(e))
    existing = {r["keyword"].lower() for r in db.all_rows("SELECT keyword FROM keywords WHERE client_id=?", cid)}
    added = 0
    for k in items:
        if k["keyword"].lower() in existing:
            continue
        db.insert("keywords", client_id=cid, keyword=k["keyword"], cluster=k["cluster"], intent=k["intent"],
                  difficulty=k["difficulty"], priority=k["priority"], content_idea=k["content_idea"])
        added += 1
    return back(cid, "keywords", msg=f"Added {added} keywords")


@app.post("/clients/{cid}/keywords/add")
def keywords_add(cid: int, keyword: str = Form(...), cluster: str = Form(""), priority: int = Form(3)):
    get_client(cid)
    db.insert("keywords", client_id=cid, keyword=keyword.strip(), cluster=cluster, priority=priority)
    return back(cid, "keywords", msg="Keyword added")


@app.post("/clients/{cid}/keywords/{kid}/delete")
def keywords_delete(cid: int, kid: int):
    db.run("DELETE FROM keywords WHERE id=? AND client_id=?", kid, cid)
    return back(cid, "keywords")


@app.get("/clients/{cid}/keywords.csv")
def keywords_csv(cid: int):
    rows = db.all_rows("SELECT keyword, cluster, intent, difficulty, priority, content_idea FROM keywords WHERE client_id=?", cid)
    return _csv(rows, f"keywords-{cid}.csv")


# ---------------- content ----------------

@app.get("/clients/{cid}/content", response_class=HTMLResponse)
def content_page(request: Request, cid: int, keyword: str = "", kind: str = "blog"):
    c = get_client(cid)
    items = db.all_rows("SELECT id, kind, title, target_keyword, status, created_at FROM content WHERE client_id=? ORDER BY id DESC", cid)
    return page(request, "content.html", c=c, tab="content", items=items, kinds=ai.KINDS, keyword=keyword, kind=kind)


@app.post("/clients/{cid}/content/generate")
def content_generate(cid: int, kind: str = Form("blog"), keyword: str = Form(...), notes: str = Form("")):
    c = get_client(cid)
    if kind not in ai.KINDS:
        raise HTTPException(400, "Unknown content type")
    try:
        out = ai.content(c, kind, keyword, notes)
    except ai.AIUnavailable as e:
        return back(cid, "content", err=str(e))
    xid = db.insert("content", client_id=cid, kind=kind, title=out["title"], target_keyword=keyword,
                    body=out["body_markdown"], meta_description=out["meta_description"])
    return RedirectResponse(f"/clients/{cid}/content/{xid}", status_code=303)


@app.get("/clients/{cid}/content/{xid}.md")
def content_md(cid: int, xid: int):
    item = db.one("SELECT * FROM content WHERE id=? AND client_id=?", xid, cid)
    if not item:
        raise HTTPException(404)
    text = f"---\ntitle: {item['title']}\ndescription: {item['meta_description']}\nkeyword: {item['target_keyword']}\n---\n\n{item['body']}"
    return PlainTextResponse(text, headers={"Content-Disposition": f'attachment; filename="content-{xid}.md"'})


@app.get("/clients/{cid}/content/{xid}", response_class=HTMLResponse)
def content_view(request: Request, cid: int, xid: int):
    c = get_client(cid)
    item = db.one("SELECT * FROM content WHERE id=? AND client_id=?", xid, cid)
    if not item:
        raise HTTPException(404)
    return page(request, "content_view.html", c=c, tab="content", item=item)


@app.post("/clients/{cid}/content/{xid}")
def content_save(cid: int, xid: int, title: str = Form(...), meta_description: str = Form(""), body: str = Form(...),
                 status: str = Form("draft")):
    db.run("UPDATE content SET title=?, meta_description=?, body=?, status=? WHERE id=? AND client_id=?",
           title, meta_description, body, status, xid, cid)
    return RedirectResponse(f"/clients/{cid}/content/{xid}?msg=Saved", status_code=303)


@app.post("/clients/{cid}/content/{xid}/wordpress")
def content_wordpress(cid: int, xid: int):
    c = get_client(cid)
    item = db.one("SELECT * FROM content WHERE id=? AND client_id=?", xid, cid)
    if not item:
        raise HTTPException(404)
    try:
        link = publish.wordpress(c, item, status="draft")
    except publish.PublishError as e:
        return RedirectResponse(f"/clients/{cid}/content/{xid}?err={quote(str(e))}", status_code=303)
    db.run("UPDATE content SET status='in review' WHERE id=?", xid)
    return RedirectResponse(f"/clients/{cid}/content/{xid}?msg={quote('Sent to WordPress as a draft: ' + link)}", status_code=303)


@app.post("/clients/{cid}/content/{xid}/delete")
def content_delete(cid: int, xid: int):
    db.run("DELETE FROM content WHERE id=? AND client_id=?", xid, cid)
    return back(cid, "content")


# ---------------- social ----------------

@app.get("/clients/{cid}/social", response_class=HTMLResponse)
def social_page(request: Request, cid: int):
    c = get_client(cid)
    posts = db.all_rows("SELECT * FROM social_posts WHERE client_id=? ORDER BY scheduled_for, platform", cid)
    by_day: dict[str, list] = {}
    for p in posts:
        by_day.setdefault(p["scheduled_for"] or "Unscheduled", []).append(p)
    return page(request, "social.html", c=c, tab="social", by_day=by_day, platforms=PLATFORMS, today=date.today().isoformat())


@app.post("/clients/{cid}/social/generate")
async def social_generate(request: Request, cid: int):
    c = get_client(cid)
    form = await request.form()
    platforms = [p for p in form.getlist("platforms") if p in PLATFORMS] or ["LinkedIn", "Facebook", "Instagram"]
    start = date.fromisoformat(form.get("start") or date.today().isoformat())
    days = max(3, min(int(form.get("days") or 14), 60))
    per = max(1, min(int(form.get("per_platform") or 3), 10))
    try:
        posts = ai.social(c, form.get("topic", ""), platforms, days, per)
    except ai.AIUnavailable as e:
        return back(cid, "social", err=str(e))
    for p in posts:
        day = start + timedelta(days=max(0, min(p["day_offset"], days - 1)))
        db.insert("social_posts", client_id=cid, platform=p["platform"], text=p["text"], hashtags=p["hashtags"],
                  scheduled_for=day.isoformat())
    return back(cid, "social", msg=f"Created {len(posts)} posts")


@app.post("/clients/{cid}/social/{pid}")
def social_save(cid: int, pid: int, text: str = Form(...), hashtags: str = Form(""), scheduled_for: str = Form(""),
                status: str = Form("draft")):
    db.run("UPDATE social_posts SET text=?, hashtags=?, scheduled_for=?, status=? WHERE id=? AND client_id=?",
           text, hashtags, scheduled_for, status, pid, cid)
    return back(cid, "social", msg="Post saved")


@app.post("/clients/{cid}/social/{pid}/delete")
def social_delete(cid: int, pid: int):
    db.run("DELETE FROM social_posts WHERE id=? AND client_id=?", pid, cid)
    return back(cid, "social")


@app.get("/clients/{cid}/social.csv")
def social_csv(cid: int):
    """Bulk-import format for schedulers such as Buffer, Hootsuite or Meta Business Suite."""
    rows = db.all_rows("SELECT scheduled_for AS date, platform, text, hashtags, status FROM social_posts WHERE client_id=? ORDER BY scheduled_for", cid)
    for r in rows:
        r["text"] = (r["text"] + ("\n\n" + r["hashtags"] if r["hashtags"] else "")).strip()
        del r["hashtags"]
    return _csv(rows, f"social-calendar-{cid}.csv")


# ---------------- tracking & reports ----------------

@app.get("/clients/{cid}/tracking", response_class=HTMLResponse)
def tracking_page(request: Request, cid: int):
    c = get_client(cid)
    rows = db.all_rows("SELECT * FROM metrics WHERE client_id=? ORDER BY period", cid)
    series: dict[str, list] = {}
    for r in rows:
        series.setdefault(r["name"], []).append(r)
    cards = []
    for name, pts in series.items():
        vals = [p["value"] for p in pts]
        change = None
        if len(vals) > 1 and vals[-2]:
            change = round((vals[-1] - vals[-2]) / abs(vals[-2]) * 100, 1)
        cards.append({"name": name, "label": METRICS.get(name, name), "latest": vals[-1], "period": pts[-1]["period"],
                      "change": change, "lower_is_better": name == "avg_position", "spark": sparkline(vals), "points": pts})
    return page(request, "tracking.html", c=c, tab="tracking", cards=cards, metrics=METRICS,
                this_month=date.today().strftime("%Y-%m"))


@app.post("/clients/{cid}/tracking")
def tracking_add(cid: int, period: str = Form(...), name: str = Form(...), value: float = Form(...)):
    get_client(cid)
    name = name.strip().lower().replace(" ", "_")
    db.run("""INSERT INTO metrics (client_id, period, name, value, created_at) VALUES (?,?,?,?,?)
              ON CONFLICT(client_id, period, name) DO UPDATE SET value=excluded.value""", cid, period, name, value, db.now())
    return back(cid, "tracking", msg="Metric saved")


@app.post("/clients/{cid}/tracking/import")
async def tracking_import(request: Request, cid: int):
    """CSV with columns: period,name,value (e.g. exported from Google Analytics / Search Console)."""
    get_client(cid)
    form = await request.form()
    f = form.get("file")
    if not f or not hasattr(f, "read"):
        return back(cid, "tracking", err="Choose a CSV file")
    text = (await f.read()).decode("utf-8-sig")
    n = 0
    for r in csv.DictReader(io.StringIO(text)):
        try:
            tracking_add(cid, r["period"].strip(), r["name"], float(r["value"]))
            n += 1
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    return back(cid, "tracking", msg=f"Imported {n} rows")


@app.get("/clients/{cid}/report", response_class=HTMLResponse)
def report(request: Request, cid: int):
    c = get_client(cid)
    latest = db.one("SELECT * FROM audits WHERE client_id=? ORDER BY id DESC LIMIT 1", cid)
    first = db.one("SELECT score, created_at FROM audits WHERE client_id=? ORDER BY id LIMIT 1", cid)
    result = json.loads(latest["result_json"]) if latest else None
    content = db.all_rows("SELECT title, kind, status, target_keyword FROM content WHERE client_id=? ORDER BY id DESC LIMIT 20", cid)
    social = db.one("""SELECT COUNT(*) total, SUM(status='published') published, SUM(status='scheduled') scheduled
                       FROM social_posts WHERE client_id=?""", cid)
    kws = db.all_rows("SELECT keyword, intent, priority FROM keywords WHERE client_id=? ORDER BY priority LIMIT 15", cid)
    metrics = db.all_rows("""SELECT m.name, m.period, m.value FROM metrics m WHERE client_id=? AND period=(
                               SELECT MAX(period) FROM metrics WHERE client_id=? AND name=m.name)""", cid, cid)
    return page(request, "report.html", c=c, latest=latest, first=first, result=result, content=content, social=social,
                kws=kws, metrics=metrics, labels=METRICS, today=date.today().isoformat())


def _csv(rows: list[dict], filename: str) -> Response:
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
