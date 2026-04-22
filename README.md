# Social Media Response Triage Agent (POC)

## Overview

This project simulates an enterprise workflow for analyzing social media posts, matching them with pre-approved responses, and routing them to a publishing queue or escalation channel.

The goal is to demonstrate how organizations, such as pharma companies, can automate low-risk responses while escalating sensitive or unknown cases for human review.

## High-Level Workflow

```text
Input JSON posts
        |
Classification: sentiment and topic
        |
Response matching: pre-approved templates
        |
Routing
   |-- Matched -> Fake Sprinklr output folders
   |-- Unmatched or risky -> Escalation folder
```

## Project Structure

```text
project/
├── data/
│   └── synthetic_posts.json
│   └── fictional_company.json
├── response_bank/
│   └── responses.json
├── output/
│   ├── Instagram/
│   ├── Facebook/
│   ├── X/
│   ├── Reddit/
│   └── Escalations/
├── logs/
├── scripts/
│   └── import_docx_data.py
├── static/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── tests/
├── app.py
├── ai_clients.py
├── classifier.py
├── router.py
├── utils.py
└── README.md
```

## Input Data Format

Each post is stored as JSON:

```json
{
  "post_id": "001",
  "platform": "X",
  "timestamp": "2026-04-18T10:30:00Z",
  "content": "I can't afford this medication.",
  "drug": "OncoRelief",
  "disease": "Lung Cancer"
}
```

The loader also accepts the sample DOCX shape, including `text` instead of `content` and `created_at` instead of `timestamp`.

## Classification Categories

Posts are classified into one of these categories:

- `affordability`
- `caregiver_support`
- `physician_guidance`
- `misinformation`
- `positive_sentiment`
- `general_complaint`
- `safety_escalation`
- `unknown`

## Response Matching Logic

If a post matches a known category and the category has a pre-approved response, the router attaches that response.

Example response bank entry:

```json
{
  "affordability": {
    "response": "We understand treatment costs can be challenging. Financial support resources may be available here: [financial support link].",
    "pre_approved": true,
    "owner": "medical-legal-regulatory",
    "version": "2026.04"
  }
}
```

## Routing Rules

Route to the fake Sprinklr queue when:

- The category is recognized.
- The response is pre-approved.
- No safety risk is detected.

Route to escalation when:

- The category is `unknown`.
- The category is `safety_escalation`.
- The content mentions adverse effects, harm, legal threats, or high-risk ambiguity.
- No pre-approved response exists.

## Output Format

Each processed post generates an output file:

```json
{
  "post_id": "001",
  "original_post": "I can't afford this medication.",
  "platform": "X",
  "category": "affordability",
  "matched_response": "We understand treatment costs can be challenging...",
  "status": "Routed to Sprinklr"
}
```

The real output includes additional audit fields: confidence, safety flags, routing reason, classification rationale, AI review results, and output path.

## Agent Responsibilities

The agent:

1. Loads JSON input data.
2. Normalizes each post.
3. Classifies sentiment and topic.
4. Matches a pre-approved response when safe.
5. Routes to a publishing queue or escalation.
6. Saves output JSON files to the right folder.
7. Logs every routing decision.

## Step-by-Step Demo Script

Use this flow when explaining the project:

1. Start with the input file: `data/synthetic_posts.json`.
   - It contains synthetic social posts from X, Facebook, Instagram, and Reddit.
   - Each post has a platform, timestamp, text content, drug, disease, and optional source metadata.

2. Load the response bank: `response_bank/responses.json`.
   - This is the approved response library.
   - Only categories with `pre_approved: true` can be routed to the publishing queue.

3. Run classification.
   - `classifier.py` checks topic signals such as cost, caregiver support, physician questions, misinformation, complaints, and positive sentiment.
   - Safety terms are checked first, before normal response matching.

4. Apply escalation gates.
   - Any adverse event, harm language, legal threat, high-risk source severity, unknown topic, or missing approved response goes to escalation.
   - This keeps sensitive content out of automated publishing.

5. Match a response when safe.
   - If the category is recognized and safe, `router.py` pulls the approved response from the response bank.
   - The response is attached to the output JSON.

6. Route the post.
   - Safe matched posts go to `output/X`, `output/Facebook`, `output/Instagram`, or `output/Reddit`.
   - Risky or unmatched posts go to `output/Escalations`.

7. Review the audit trail.
   - Each output file includes category, confidence, routing reason, safety flags, classification rationale, AI review notes, and processed timestamp.
   - `logs/triage.log` records every routing decision.

8. Use the browser UI.
   - Run the queue, clear outputs, search results, filter by status/platform/category, inspect decision details, and show REST endpoints.

9. Review escalations.
   - Escalated output files include `escalation_advice`.
   - The advice contains priority, escalation type, assigned teams, suggested reviewer actions, a suggested human-review response, fictional company context, fictional clinical results, reviewer resources, and Tavily background context.

## What We Do

The POC demonstrates a safe automation pattern:

- Automate only low-risk, pre-approved responses.
- Escalate safety, uncertainty, and missing-template cases.
- Keep every decision explainable.
- Simulate Sprinklr with local output folders.
- Keep human review in the loop for sensitive posts.

## Output Details

After a full run against the included sample data, the current deterministic rules produce:

- 30 total processed posts.
- 19 routed to fake Sprinklr platform queues.
- 11 routed to human escalation.
- 30 JSON output files.

Example output paths:

```text
output/X/x_1001_affordability.json
output/Facebook/fb_1002_affordability.json
output/Instagram/ig_1003_physician_guidance.json
output/Reddit/rd_1004_affordability.json
output/Escalations/rd_1040_safety_escalation.json
```

## REST API

The local server exposes a small REST API:

```text
GET  /api/health   - health check
GET  /api/state    - input metadata, response bank categories, current outputs, and API docs
GET  /api/results  - output files and summary
POST /api/process  - run the triage workflow
POST /api/reset    - clear generated output files
POST /api/intel    - fetch generic policy intelligence with Tavily
```

Example:

```bash
curl -s -X POST http://127.0.0.1:8000/api/process \
  -H "Content-Type: application/json" \
  -d '{"reset_output":true,"use_ai":false}'
```

## Google Sheets Review Queue

The app can create and update a Google Sheet in the reviewer's own Google account without a Google Cloud project, OAuth client ID, service account, or shared fixed Sheet.

It uses the bundled Google Apps Script connector:

1. In the UI, copy the Apps Script from the Google Sheets card.
2. Open [script.google.com](https://script.google.com), create a new project, and paste the script.
3. Deploy it as a Web App with `Execute as: Me` and `Who has access: Anyone`.
4. Paste the Web App URL back into the app.
5. Run triage. The app automatically creates or updates a Google Sheet in that Google account.

The Sheet tabs are:

- `Reviewer View`: reviewer-friendly decision queue with full post and response text.
- `Triage Queue`: post, category, routing status, confidence, AI policy, and response or escalation draft.
- `Escalation Advice`: high-risk posts with reviewer teams, suggested response, actions, and Tavily context.
- `Analytics`: automation rate, escalation rate, category mix, destination mix, platform mix, and AI review counts.
- `Approved Answers`: pre-approved response bank.
- `Company Context`: fictional Asteron BioTherapeutics product, study, resources, and compliance note.

If you want everyone writing to the same shared Sheet, set `TARGET_SHEET_ID` in `.env`. Otherwise the Apps Script creates a Sheet in each user's Drive on first sync.

For a no-setup fallback, the UI also provides a CSV pack containing every tab.

## UI Analytics

The browser UI includes:

- Provider readiness for Groq, Tavily, and Google Drive without showing secrets.
- Automation rate, escalation rate, average confidence, top category, top platform, and safety flag counts.
- Output folder totals.
- Category distribution bars.
- Search and filters across status, platform, and category.
- Decision detail with the original post, matched response, routing reason, safety flags, rationale, AI notes, and output file.
- Escalation guidance with reviewer actions, draft human-review language, fictional Asteron BioTherapeutics resources, and Tavily background context.
- Tavily policy intel refresh using a generic compliance query, not raw post text.
- Google Drive review queue link when `data/drive_review_queue.json` or `DRIVE_REVIEW_QUEUE_URL` is present.

## Fictional Company Context

The demo uses a fake company and product to make the workflow feel enterprise-ready without referencing a real pharma brand:

- Company: `Asteron BioTherapeutics`
- Product: `OncoRelief` / `orelzumab`
- Disease area: `Lung Cancer`
- Fictional study: `LUMINA-3`

The clinical results, resource links, and company details in `data/fictional_company.json` are entirely fictional and are only used for synthetic workflow demonstration.

## Local Secrets

Runtime keys live in `.env`, which is excluded by `.gitignore`.

Configured integrations:

- Groq: used by the optional AI safety reviewer when `use_ai` is enabled.
- Tavily: used by `/api/intel`, the Policy Intel UI panel, escalation advice, and Groq review context.
- Google Drive: used as the reviewer handoff queue.

## Optional AI Review Chain

The POC works without API keys. With a Groq key present, it can review risky or low-confidence decisions:

- Rules classify every post first.
- Groq reviews safety escalations, unknowns, and low-confidence decisions.
- Tavily adds policy background to Groq review prompts using generic risk/compliance queries.

Set keys in `.env` or your shell:

```bash
export GROQ_API_KEY="..."
export AI_REASON_PROVIDER="groq"
export AI_CHECK_PROVIDER="groq"
```

The AI layer is conservative by design:

- Any AI safety concern forces escalation.
- AI can resolve `unknown` only when confidence is high.
- AI cannot bypass a safety escalation.
- The audit trail is written into each output file.
- Groq usage is selective by default: it reviews safety escalations, unknowns, and low-confidence decisions instead of every low-risk post.
- Tavily context is fetched before eligible Groq reviews and is recorded in each AI review audit object.
- Raw post text is not sent to Tavily; Tavily uses category and safety-flag-derived compliance queries.
- If the reasoner and checker point to the same Groq model, the app calls it once instead of duplicating the same review.
- If Groq returns an authorization, quota, or rate-limit error, the run records that result and stops repeatedly calling the same unavailable provider during that process.
- Groq requests include a stable `User-Agent`; without it, Groq/Cloudflare can reject Python `urllib` calls with `403 error code: 1010`.
- If the configured Groq model is unavailable or restricted, the app can try fallback models before giving up.

Control this behavior with:

```bash
export AI_REVIEW_MODE="selective"          # selective or all
export AI_REVIEW_CONFIDENCE_THRESHOLD="0.72"
export AI_MAX_POST_CHARS="700"
export AI_USE_TAVILY_CONTEXT="true"
export GROQ_FALLBACK_MODELS="llama-3.3-70b-versatile,llama-3.1-8b-instant,meta-llama/llama-4-scout-17b-16e-instruct"
```

## Demo Instructions

Run the command-line demo:

```bash
python3 app.py --reset-output
```

Start the browser UI:

```bash
python3 app.py --serve
```

Then open:

```text
http://127.0.0.1:8000
```

Show:

- `data/synthetic_posts.json`
- Console classification logs
- Populated output folders
- Browser decision queue
- Escalation examples with safety flags

## Importing the Provided DOCX

The included seed data was extracted from a local `Sample Synthetic Data.docx`.

Re-run the import with:

```bash
python3 scripts/import_docx_data.py "path/to/Sample Synthetic Data.docx" --output data/synthetic_posts.json
```

## Validation

Run tests:

```bash
python3 -m unittest discover -s tests
```

Run a smoke test with a smaller batch:

```bash
python3 app.py --reset-output --limit 10
```

Check external integrations without printing secrets:

```bash
python3 scripts/check_integrations.py
```

## Key Value Proposition

- Reduces manual review workload.
- Improves response speed.
- Standardizes messaging.
- Enables scalable social listening workflows.
- Keeps human review in the loop for sensitive content.

## One-Line Summary

This system ingests social media posts, classifies them, matches pre-approved responses, and routes them either to a simulated publishing system or human escalation.
