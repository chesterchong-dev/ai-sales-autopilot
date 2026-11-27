# Agency Marketing Suite

An app for running SEO and online marketing for many clients at once. Each client gets:

| Module | What it does |
|---|---|
| **SEO audit** | Crawls the client's website (up to 200 pages), checks 20 things that affect rankings (titles, meta descriptions, H1s, image alt text, thin content, mobile viewport, canonical, Open Graph, schema.org, speed, noindex, broken links, HTTPS, robots.txt, sitemap.xml) and gives a 0–100 health score with history. One click turns the findings into an AI action plan with rewritten titles and meta descriptions. |
| **Keywords** | AI keyword research from a seed topic: topic clusters, search intent, estimated difficulty, priority, and a content idea for each keyword. Export to CSV. |
| **Content** | AI-written blog articles, landing pages, content briefs, email campaigns and Google Business Profile posts aimed at a keyword. Shows a Google search preview, lets you edit, tracks status (draft → published) and downloads as Markdown. |
| **Social** | AI social calendar for LinkedIn, Facebook, Instagram, X and TikTok. Edit and schedule posts, then export a CSV that Buffer, Hootsuite or Meta Business Suite can import. |
| **Tracking** | Monthly KPIs (organic sessions, avg. Google position, leads, conversions, followers, revenue…) with trend lines and month-on-month change. Type them in, or import a CSV. |
| **Client report** | A one-page report you can print or save as a PDF and send to the client. |

## Run it

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # needed for the AI features
uvicorn app.main:app --port 8000
```

Then open http://localhost:8000 and click **+ New client**. The SEO audit and tracking work without an API key.

Settings (environment variables):

- `MARKETING_DB`: where the SQLite database lives (default `data/agency.db`).
- `MARKETING_MODEL`: the Claude model to use (default `claude-opus-5-5`).
- `MARKETING_EFFORT`: how hard the model thinks: `low`, `medium` (default) or `high`.

AI requests turn on Anthropic's server-side fallback. If the main model declines a request, another model answers it instead of the request failing.

## Tests

```bash
python -m pytest -q
```

## What it doesn't do yet

- **Search volumes and live rankings.** Keyword difficulty is an AI estimate. Get real numbers from Google Keyword Planner or Search Console, or later connect a paid data API such as DataForSEO or Semrush.
- **Auto-publishing.** Posts are exported as CSV for your scheduler; nothing is posted directly to social networks or a CMS.
- **Google Analytics and Search Console.** Metrics are entered by hand or imported from CSV.
- **Logins.** The app has no user accounts. Run it on your own machine or behind a login (VPN, Cloudflare Access, etc.) before putting it online.
