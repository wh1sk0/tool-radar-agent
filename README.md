# Tool Radar Agent

Monitors the AI audio, voice tech, and ad-tech vendor landscape. Scrapes industry
sources daily, enriches findings with Claude (including financial health analysis),
stores them in Supabase, and sends a weekly Slack digest organized by recommendation.

**Status:** Phase 1 -- RSS scraper, Claude enrichment, Supabase storage, Slack digest

## Check-in
Cadence: bi-weekly
Priority: medium
Last checked: 2026-06-01
Next steps:
- launchd scheduler: install the two launchd jobs (pipeline daily 7am, digest Mondays 9am) per `launchd/setup.md`. Test runners, copy plists, `launchctl load`.
- Add scrapers: ProductHunt AI, Reddit (r/MachineLearning, r/artificial, r/audioengineering)
- Fix ElevenLabs scraper (returned 0 items in last run; likely changelog page structure changed)
- Tighten RSS feed list to reduce TechCrunch noise (lots of irrelevant items costing Claude calls during enrichment)

---

## What It Tracks

- New tools and capabilities in AI audio, TTS, voice cloning, music generation, and audio production
- Updates from vendors on the active watchlist (ElevenLabs, AudioStack, Thread AI, etc.)
- Funding events, acquisitions, and company news for relevant vendors
- Financial health assessment -- vendor risk is scored on every finding to avoid
  getting burned by underfunded companies

---

## Setup

### 1. Supabase

1. Log into your Supabase project
2. Open the SQL editor and run the contents of `schema.sql`
3. Copy your project URL and anon key from Settings > API

### 2. Environment variables

```bash
cp .env.example .env
# Fill in all values
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Reddit API (optional, takes 5 minutes)

1. Go to reddit.com/prefs/apps
2. Click "create another app"
3. Select type: **script**
4. Name: ToolRadarAgent, redirect URI: http://localhost
5. Copy client ID (under app name) and secret into `.env`

### 5. Slack webhook

1. Go to api.slack.com/apps > Create New App > From scratch
2. Enable Incoming Webhooks
3. Add to workspace, pick the channel you want
4. Copy the webhook URL into `.env`

### 6. Watchlist Sheet (one-time)

The watchlist lives in a Google Sheet so non-technical contributors can edit
it without SQL. Read access is granted via a Google Cloud service account.

**a. Create the Sheet**

Make a Sheet named `Tool Radar - Watchlist` with two tabs:

- `Watchlist` -- columns (header row): `vendor_name`, `category`, `notes`, `priority`, `active`
- `Suggestions` -- columns: `suggested_vendor`, `suggested_by`, `reason`, `timestamp`, `status`

The `Suggestions` tab is for non-technical folks to propose vendors. Nick
triages them manually and promotes accepted ones to the `Watchlist` tab.

**b. Migrate existing rows from Supabase**

```bash
python scripts/export_watchlist_csv.py > /tmp/watchlist.csv
```

Open `/tmp/watchlist.csv` and paste into the `Watchlist` tab (overwrite the
header). Done.

**c. Create a service account**

1. Go to [Google Cloud Console](https://console.cloud.google.com/) and pick a
   project (or create one called `tool-radar`)
2. APIs & Services > Library > enable **Google Sheets API**
3. APIs & Services > Credentials > Create Credentials > **Service Account**
4. Name it `tool-radar-reader`. Skip the optional steps.
5. Open the service account, go to the **Keys** tab > Add Key > Create new key
   > JSON. A file downloads.
6. Save the JSON somewhere outside the repo (e.g. `~/secrets/tool-radar-sa.json`).
   Set permissions: `chmod 600 ~/secrets/tool-radar-sa.json`. Never commit it.

**d. Share the Sheet with the service account**

The JSON has a `client_email` field that looks like
`tool-radar-reader@your-project.iam.gserviceaccount.com`. Share the Sheet
with that email as **Viewer**. (Read-only is enough -- the agent never
writes to the watchlist.)

**e. Wire up env vars**

Add to `.env`:

```
WATCHLIST_SHEET_ID=<the long ID from the Sheet's URL>
GOOGLE_SERVICE_ACCOUNT_JSON=/Users/you/secrets/tool-radar-sa.json
```

**f. Decommission the Supabase watchlist table**

Once you've confirmed `python run.py pipeline` is reading the Sheet
correctly (check the logs -- enrichment will print loaded watchlist
vendors), drop the old table:

```sql
drop table watchlist;
```

The `vendors` table (history of enriched findings) is unaffected.

### 7. Feedback Loop (one-time)

Each digest item gets a "Tell radar" link that opens a prefilled Google
Form. Submissions land in the `Feedback_Log` tab of the same Sheet, and
the next pipeline run feeds recent feedback into the enrichment prompt.

**a. Create the Form**

In the same Google account that owns the Sheet, create a new Google Form
called `Tool Radar -- Feedback`. Add four questions:

1. `vendor_name` (Short answer, required)
2. `reaction` (Multiple choice, required) -- options:
   - `more like this`
   - `less like this`
   - `high signal`
   - `not relevant`
3. `free_text` (Paragraph, optional) -- "Anything else?"
4. `source_url` (Short answer, optional) -- can be hidden visually but
   needed for prefill

**b. Link the Form to the Sheet**

In the Form, click Responses > the Sheets icon > "Select existing
spreadsheet" > pick `Tool Radar -- Watchlist`. A new tab is created.
**Rename that tab to `Feedback_Log`** (the agent looks for that exact
name).

**c. Get the prefill template URL**

In the Form: kebab menu (⋮) at top right > **Get pre-filled link**. Type
placeholder text into `vendor_name` and `source_url` (e.g. `VENDOR_HERE`,
`URL_HERE`), submit, then copy the link Forms gives you.

In that copied URL, replace your placeholders:
- `VENDOR_HERE` → `{vendor}`
- `URL_HERE` → `{url}`

Paste the resulting template into `.env` as `FEEDBACK_FORM_URL_TEMPLATE`.
Should look something like:

```
FEEDBACK_FORM_URL_TEMPLATE=https://docs.google.com/forms/d/e/1Fa.../viewform?usp=pp_url&entry.111111={vendor}&entry.222222={url}
```

**d. Test it**

Send a digest (`python run.py digest`). Each item should show a "Tell
radar" link in the footer. Click one, fill in the form, submit. Check
that a new row appears in the `Feedback_Log` tab. The next pipeline run
will pick it up.

If the `Feedback_Log` tab doesn't exist yet, the agent silently skips
feedback enrichment -- so the digest works before you've finished setup.

---

## Running

```bash
# Run the pipeline once (scrape + enrich + insert)
python run.py pipeline

# Send the Slack digest right now
python run.py digest

# Start the scheduler (pipeline daily 7am ET, digest Mondays 9am ET)
python run.py schedule
```

Run `pipeline` first and check your Supabase table to confirm items are landing
correctly before starting the scheduler.

---

## Managing the Watchlist

The watchlist seeds the enrichment layer -- any news mentioning these vendors
is surfaced regardless of relevance score. Edit it in the Google Sheet
(`Tool Radar -- Watchlist`, `Watchlist` tab):

- **Add a vendor:** new row with `vendor_name`, `category`, `notes`,
  `priority` (1-5), `active` (TRUE/FALSE)
- **Pause monitoring:** flip `active` to FALSE. The history in Supabase
  stays intact.
- **Reorder priority:** edit the `priority` column. Higher = more weight in
  enrichment.

For non-technical contributors: have them add rows to the `Suggestions` tab
with their name and a one-line reason. Nick reviews periodically and
promotes accepted ones to `Watchlist` (then sets `Suggestions.status` to
`promoted`).

---

## Adding a Scraper

1. Create `agent/scrapers/your_source.py`
2. Set a `SOURCE = "SourceName"` constant
3. Implement `scrape(limit: int = 30) -> list[RawItem]`
4. Import and add to `SCRAPERS` list in `agent/pipeline.py`

Sources to add next:
- ProductHunt AI (new tool launches)
- Reddit: r/MachineLearning, r/artificial, r/audioengineering
- GitHub releases for tracked repos

---

## Production: launchd

The radar runs on schedule via two macOS launchd jobs (the same pattern as
the lizzie-report Friday auto-drafter). No hosting required, no IT
involvement, no Railway, no n8n. Both jobs run on Nick's Mac:

- **Pipeline** -- daily at 7:00am ET (scrape + enrich + insert)
- **Digest** -- Mondays at 9:00am ET (read last week + Slack post)

Setup walkthrough lives at [`launchd/setup.md`](launchd/setup.md). It's a
~10-minute install: test the runners manually, copy two plist files into
`~/Library/LaunchAgents/`, run `launchctl load`. After that, the radar is
autonomous.

If your Mac is asleep at fire time, launchd queues the job for next wake.
That's fine for a daily-and-weekly cadence.

### Local development

The original APScheduler entry point still works for local experimentation:

```bash
python run.py schedule
```

But once launchd is set up, you don't need it -- the launchd job runs
identically. Use it only when iterating on scheduler logic itself.

---

## Searching the Database

```sql
-- Top finds this week, sorted by SR relevance
select vendor_name, tool_name, category, sr_relevance_score, recommendation, sr_angle, source_url
from vendors
where date_ingested > now() - interval '7 days'
order by sr_relevance_score desc;

-- Find by recommendation
select vendor_name, what_changed, sr_angle, source_url
from vendors
where recommendation = 'evaluate'
order by sr_relevance_score desc;

-- High-risk vendor flags
select vendor_name, vendor_risk, vendor_risk_rationale, funding_stage, total_funding_known
from vendors
where vendor_risk = 'high'
order by date_ingested desc;

-- Find all coverage of a specific vendor
select title, what_changed, recommendation, viability_score, source_url, date_ingested
from vendors
where vendor_name ilike '%ElevenLabs%'
order by date_ingested desc;

-- Underfunded companies in the pipeline
select vendor_name, funding_stage, total_funding_known, viability_score, vendor_risk_rationale
from vendors
where viability_score <= 2
order by viability_score asc;
```

---

## Phase 2 Ideas

- Crunchbase Basic API integration for direct financial data lookups
- ProductHunt scraper for new tool launches
- Reddit scraper for r/MachineLearning, r/artificial discussion
- Semantic search via pgvector embeddings
- Web UI for browsing and filtering the vendor database
