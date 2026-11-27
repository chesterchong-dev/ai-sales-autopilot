"""Technical + on-page SEO audit: crawls a site (same domain) and scores it."""
import json
import time
from collections import deque
from urllib.parse import urljoin, urldefrag, urlparse

import httpx
from bs4 import BeautifulSoup

UA = "AgencySEOAuditBot/1.0 (+site audit)"

# severity -> points deducted per affected page (capped per check)
CHECKS = {
    "missing_title": ("critical", "Page has no <title>", 8),
    "title_length": ("warning", "Title shorter than 30 or longer than 60 characters", 3),
    "duplicate_title": ("warning", "Title is used on more than one page", 3),
    "missing_meta_description": ("critical", "No meta description", 6),
    "meta_description_length": ("warning", "Meta description shorter than 70 or longer than 160 characters", 2),
    "missing_h1": ("critical", "No <h1> heading", 6),
    "multiple_h1": ("warning", "More than one <h1>", 2),
    "images_missing_alt": ("warning", "Images without alt text", 3),
    "thin_content": ("warning", "Fewer than 300 words of visible text", 3),
    "missing_canonical": ("info", "No canonical URL tag", 1),
    "missing_viewport": ("critical", "No mobile viewport meta tag", 6),
    "missing_lang": ("info", "<html> has no lang attribute", 1),
    "missing_open_graph": ("info", "No Open Graph tags (poor social sharing previews)", 1),
    "missing_structured_data": ("info", "No JSON-LD structured data (schema.org)", 1),
    "slow_response": ("warning", "Server response slower than 1.5s", 3),
    "noindex": ("critical", "Page is set to noindex", 5),
    "broken_link": ("critical", "Internal link returns an error (4xx/5xx)", 6),
}
CHECK_CAP = 20  # max points any single check can deduct
SITE_CHECKS = {
    "no_https": ("critical", "Site is not served over HTTPS", 10),
    "no_robots": ("warning", "No robots.txt found", 3),
    "no_sitemap": ("warning", "No sitemap.xml found", 5),
}


def _norm(url: str) -> str:
    url, _ = urldefrag(url)
    return url.rstrip("/") or url


def analyze_page(url: str, html: str, elapsed: float) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    issues = []
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    if not title:
        issues.append("missing_title")
    elif not 30 <= len(title) <= 60:
        issues.append("title_length")
    md = soup.find("meta", attrs={"name": "description"})
    desc = (md.get("content") or "").strip() if md else ""
    if not desc:
        issues.append("missing_meta_description")
    elif not 70 <= len(desc) <= 160:
        issues.append("meta_description_length")
    h1s = soup.find_all("h1")
    if not h1s:
        issues.append("missing_h1")
    elif len(h1s) > 1:
        issues.append("multiple_h1")
    imgs = soup.find_all("img")
    no_alt = [i for i in imgs if not (i.get("alt") or "").strip()]
    if no_alt:
        issues.append("images_missing_alt")
    if not soup.find("link", rel=lambda v: v and "canonical" in v):
        issues.append("missing_canonical")
    if not soup.find("meta", attrs={"name": "viewport"}):
        issues.append("missing_viewport")
    if not (soup.html and soup.html.get("lang")):
        issues.append("missing_lang")
    if not soup.find("meta", attrs={"property": "og:title"}):
        issues.append("missing_open_graph")
    if not soup.find("script", attrs={"type": "application/ld+json"}):
        issues.append("missing_structured_data")
    robots = soup.find("meta", attrs={"name": "robots"})
    if robots and "noindex" in (robots.get("content") or "").lower():
        issues.append("noindex")
    if elapsed > 1.5:
        issues.append("slow_response")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    words = len(soup.get_text(" ").split())
    if words < 300:
        issues.append("thin_content")
    return {
        "url": url,
        "title": title,
        "meta_description": desc,
        "h1": h1s[0].get_text(strip=True) if h1s else "",
        "word_count": words,
        "images": len(imgs),
        "images_missing_alt": len(no_alt),
        "response_ms": int(elapsed * 1000),
        "issues": issues,
    }


def _links(base: str, html: str, host: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        u = _norm(urljoin(base, href))
        p = urlparse(u)
        if p.scheme in ("http", "https") and p.netloc == host:
            out.append(u)
    return out


def crawl(start_url: str, max_pages: int = 25, timeout: float = 10.0, client: httpx.Client | None = None) -> dict:
    if not start_url.startswith(("http://", "https://")):
        start_url = "https://" + start_url
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=timeout, headers={"User-Agent": UA})
    try:
        start = _norm(start_url)
        host = urlparse(start).netloc
        queue, seen, pages, broken = deque([start]), {start}, [], []
        link_sources: dict[str, str] = {}
        while queue and len(pages) < max_pages:
            url = queue.popleft()
            t0 = time.monotonic()
            try:
                r = client.get(url)
            except httpx.HTTPError as e:
                broken.append({"url": url, "status": str(e.__class__.__name__), "found_on": link_sources.get(url, "")})
                continue
            elapsed = time.monotonic() - t0
            if r.status_code >= 400:
                broken.append({"url": url, "status": r.status_code, "found_on": link_sources.get(url, "")})
                continue
            if "html" not in r.headers.get("content-type", ""):
                continue
            final = _norm(str(r.url))
            if not pages:  # follow a homepage redirect such as example.com -> www.example.com
                host = urlparse(final).netloc
            pages.append(analyze_page(final, r.text, elapsed))
            for link in _links(final, r.text, host):
                if link not in seen:
                    seen.add(link)
                    link_sources[link] = final
                    queue.append(link)

        root = f"{urlparse(start).scheme}://{host}"
        site_issues = []
        if urlparse(start).scheme != "https":
            site_issues.append("no_https")
        for path, key in (("/robots.txt", "no_robots"), ("/sitemap.xml", "no_sitemap")):
            try:
                if client.get(root + path).status_code >= 400:
                    site_issues.append(key)
            except httpx.HTTPError:
                site_issues.append(key)
    finally:
        if own:
            client.close()
    return score(start, pages, broken, site_issues)


def score(start: str, pages: list[dict], broken: list[dict], site_issues: list[str]) -> dict:
    titles: dict[str, list[str]] = {}
    for p in pages:
        if p["title"]:
            titles.setdefault(p["title"], []).append(p["url"])
    for t, urls in titles.items():
        if len(urls) > 1:
            for p in pages:
                if p["title"] == t:
                    p["issues"].append("duplicate_title")

    counts: dict[str, int] = {}
    for p in pages:
        for i in p["issues"]:
            counts[i] = counts.get(i, 0) + 1
    if broken:
        counts["broken_link"] = len(broken)

    deduction = 0
    summary = []
    for key, n in counts.items():
        sev, label, pts = CHECKS[key]
        d = min(CHECK_CAP, pts * n) if key == "broken_link" else min(CHECK_CAP, round(pts * n / max(1, len(pages)) * 3))
        deduction += d
        summary.append({"key": key, "severity": sev, "label": label, "pages": n, "points": d})
    for key in site_issues:
        sev, label, pts = SITE_CHECKS[key]
        deduction += pts
        summary.append({"key": key, "severity": sev, "label": label, "pages": 0, "points": pts})
    order = {"critical": 0, "warning": 1, "info": 2}
    summary.sort(key=lambda s: (order[s["severity"]], -s["points"]))
    final = 0 if not pages else max(0, 100 - deduction)
    return {
        "start_url": start,
        "score": final,
        "pages_crawled": len(pages),
        "issues": summary,
        "broken_links": broken,
        "pages": pages,
    }


def to_json(result: dict) -> str:
    return json.dumps(result)
