# Agency Marketing Suite

An app for running SEO and online marketing for many clients at once.

## ⚡ Autopilot: the whole campaign in one click

Add a client, press **⚡ Save and run Autopilot**, and in a few minutes the app:

1. Audits the website for SEO problems and writes a fix plan with rewritten titles and descriptions
2. Researches 30 keywords, grouped by topic and buyer intent
3. Writes a 90-day marketing strategy: positioning, personas, channel plan, budget split, week-by-week plan and KPIs
4. Writes 3 blog articles and a landing page aimed at the best keywords
5. Plans 30 days of LinkedIn, Facebook and Instagram posts
6. Creates Google Search and Meta ad campaigns (headlines, descriptions, targeting, launch checklist)
7. Writes an email campaign and Google Business Profile posts
8. Uploads the articles to the client's WordPress site **as drafts**, if WordPress is connected
9. Puts it all in a client report you can send

Steps that don't depend on each other run at the same time, and a failed step doesn't stop the others. There's also a **Run Autopilot for all clients** button, and a per-client option to re-run it automatically every month.

**What still needs a person:** approving the content and pressing Publish in WordPress, importing the social CSV into Buffer/Hootsuite/Meta, pasting the ads into Google Ads and Meta Ads Manager (and paying for them), and entering monthly results. That's on purpose: nothing goes live, and no money is spent, without someone checking it first.

To connect WordPress: in WordPress go to **Users → Profile → Application Passwords**, create one, and paste it into the client's settings. The password is stored in plain text in the app's database, so keep the database file private.

## Modules

Each client also gets:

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
- **Posting to social networks or launching ads directly.** Each network requires its own approved developer app; for now posts export as CSV and ads as ready-to-paste copy.
- **Google Analytics and Search Console.** Metrics are entered by hand or imported from CSV.
- **Logins.** The app has no user accounts. Run it on your own machine or behind a login (VPN, Cloudflare Access, etc.) before putting it online.
