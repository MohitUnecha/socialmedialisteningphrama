# Asteron Triage — Setup Guide

Everything you need to get this running from scratch, including Google Sheets sync and the live viewer.

---

## What this is

A local web app for classifying and routing social media posts for a regulated pharma brand.  
Posts are classified, matched to approved responses, and routed — either to Sprinklr or escalated for human review.  
Results sync automatically to a Google Sheet after every run.

---

## 1. Requirements

| Requirement | Notes |
|---|---|
| Python 3.10 or newer | Check: `python3 --version` |
| pip | Comes with Python |
| A Google account | For the Sheets sync (free, no setup needed) |
| Groq API key | Optional — only needed for AI review of risky posts. Free at [console.groq.com](https://console.groq.com) |
| Tavily API key | Optional — only needed for compliance context. Free at [app.tavily.com](https://app.tavily.com) |

---

## 2. Install

```bash
# Clone or unzip the project, then:
cd socialmedialisten

# Install dependencies
pip3 install -r requirements.txt
```

The only required runtime dependency is Python's standard library. Everything in `requirements.txt` is optional — the app runs without it.

---

## 3. Configure your `.env`

```bash
cp .env.example .env
```

Open `.env` and fill in what you want to use:

```bash
# For Groq AI review (highly recommended — makes escalation decisions smarter)
GROQ_API_KEY=gsk_...your key here...

# For Tavily compliance context (used alongside Groq)
TAVILY_API_KEY=tvly-...your key here...

# Optional: always write syncs to one specific Google Sheet
# Paste just the ID portion of the sheet URL (the long alphanumeric string after /d/ and before /edit)
TARGET_SHEET_ID=1VOvitoFRZApdyD-zelAdH2_zb8ndhfLQhW0jSf3z1w0
```

You can leave all of these blank — the app will use rules-based classification without AI and create a new Google Sheet on first sync.

---

## 4. Start the app

```bash
python3 app.py --serve
```

Open your browser to **http://127.0.0.1:8000**

Sign in with the demo credentials:
- **Username:** `testing`
- **Access code:** `testing101`

---

## 5. Connect Google Sheets (one-time, ~3 minutes)

This uses a Google Apps Script Web App — no OAuth credentials, no Google Cloud Console, no service account. Just your regular Google account.

**Step 1 — Copy the script**

In the app, go to the **Google Sheets card** and click **Copy** to grab the Apps Script code.

**Step 2 — Deploy it**

1. Open [script.google.com](https://script.google.com) in a new tab
2. Click **New project**
3. Select all the code in the editor and replace it with what you copied
4. Click **Deploy → New deployment**
5. Set type to **Web App**
6. Set **Execute as:** Me
7. Set **Who has access:** Anyone
8. Click **Deploy** and authorize when prompted
9. Copy the **Web App URL** (looks like `https://script.google.com/macros/s/AKfyc.../exec`)

**Step 3 — Connect**

Back in the app, paste the Web App URL into the input field and click **Connect**.

That's it. The next time you run triage, the results automatically push to Google Sheets.

---

## 6. Writing to a specific shared Sheet

If you want everyone on the team writing to the **same** Sheet every time (rather than each person creating their own):

1. Create a Google Sheet and share it: **Share → Anyone with the link → Editor**
2. Copy the Sheet ID from the URL:  
   `https://docs.google.com/spreadsheets/d/`**`1VOvitoF...`**`/edit`
3. Add it to your `.env`:
   ```
   TARGET_SHEET_ID=1VOvitoF...
   ```
4. Restart the server — all syncs will now go to that sheet

---

## 7. Live Viewer

Click **Live Viewer ↗** (next to the Run Triage button) to open a standalone table view of your results in a new tab.

It shows all 6 data tabs (Reviewer View, Triage Queue, Escalation Advice, Analytics, Approved Answers, Company Context) with live search, filters, sortable columns, and auto-refresh every 30 seconds.

No Google account needed — it reads directly from the local server.

---

## 8. Running triage from the command line

```bash
# Basic run (uses rules only)
python3 app.py --reset-output

# With Groq AI review enabled
python3 app.py --reset-output --use-ai

# Only process the first 20 posts
python3 app.py --reset-output --limit 20

# Print full JSON output
python3 app.py --reset-output --print-json
```

---

## 9. Running tests

```bash
python3 -m unittest discover -s tests
```

---

## 10. Project structure (quick reference)

```
app.py                    ← HTTP server + route handlers
google_sheets_server.py   ← Sheets sync (no credentials needed)
sheet_export.py           ← Builds the 6 tabs of sheet data
router.py                 ← Classification + routing logic
classifier.py             ← Topic + sentiment detection
ai_clients.py             ← Groq + Tavily integration
escalation_advisor.py     ← Escalation guidance generator
help_agent.py             ← In-app help chatbot

data/
  synthetic_posts.json    ← 50 sample social media posts
  fictional_company.json  ← Asteron BioTherapeutics context

response_bank/
  responses.json          ← Pre-approved response templates

static/
  index.html              ← Main UI
  viewer.html             ← Standalone live results viewer
  app.js                  ← Frontend logic
  styles.css              ← Design system

output/                   ← JSON output per post, per platform
logs/                     ← triage.log
```

---

## 11. Handing this off to someone else

Send them:
- The whole project folder (zip it)
- The `.env.example` file (they copy it to `.env` and add their own keys)
- This setup guide

**Things they need to do themselves:**
1. Get their own Groq + Tavily keys (both free) and put them in `.env`
2. Do the 3-step Google Sheets wizard once (takes ~3 min)

**Things that carry over from you:**
- All the classification rules and routing logic
- The response bank and company context
- The UI and viewer
- If you set `TARGET_SHEET_ID` in `.env`, their syncs will also write to your shared sheet

**Note:** Do **not** share your `.env` file — it contains your personal API keys. Only share `.env.example`.
Also do not share `.google_sheet_state.json`; it stores the local Apps Script connection for the Google account used on this machine. The file is ignored by git.

---

## Troubleshooting

| Issue | Fix |
|---|---|
| Port already in use | Run with `--port 9000` (or any free port) |
| Google Sheets sync fails | Re-deploy the Apps Script (deployments expire). Copy the new URL and paste it into the app again. |
| AI review not working | Check your `GROQ_API_KEY` in `.env`. Make sure the server was restarted after editing `.env`. |
| No results after running | Make sure you're using the **Run Triage** button in the UI, or `--reset-output` in CLI mode |
| Viewer shows "no data" | Run triage first — the viewer reads from the output files |
