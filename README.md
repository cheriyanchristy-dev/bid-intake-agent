# Bid Intake Agent

Reads bid invitation emails from a Gmail label, uses Claude to pull out the key
details (including from PDF attachments), and adds them to a Google Sheet for
the estimating team. Unclear bids are flagged for a person to check, never guessed.

## What it does

1. Finds emails under the **Bids** label that aren't marked **Bids/Processed**.
2. Sends each email and its PDFs to Claude, which fills in a fixed form: project,
   client, site address, due date, scope, attachments.
3. Code rules decide the Status. If the due date or scope is missing, relative
   ("next Friday"), ambiguous ("02/03/27") or conflicting, the Status is **Needs review**
   and Notes explains why.
4. Adds one sheet row per project (one email can hold several projects; award
   notices and other non-bids get no row).
5. Emails a short summary to the estimator, then labels the email **Processed**.
6. `daily_check.py` flags bids due within 48 hours with no estimator assigned.
7. Every run is logged; `accuracy_check.py` scores results against an answer key.

## How the pieces fit

```
 Gmail "Bids" label
        |
        v
 gmail_client.py --- reads email text + PDFs, adds "Processed" label, sends email
        |
        v
 extractor.py ------ Claude (claude-opus-5-5) fills a strict form (structured output)
        |            then CODE rules set Status: "New" or "Needs review" + reason
        v
 main.py ----------- skips duplicates, writes rows, notifies, labels, logs
   |        |
   v        v
 sheet_client.py   notifier.py ---> estimator summary email
 (Estimating Tracker)

 daily_check.py ---- reads the sheet each morning -> 48-hour alert email
 accuracy_check.py - compares logs/extractions.jsonl with test_emails/answer_key.csv
```

| File | Job |
|---|---|
| `config.py` | All settings, read from `.env` (sheet ID, label, estimator email, `DRY_RUN`) |
| `google_auth.py` | Google login with only 3 permissions; saves and auto-refreshes the token |
| `gmail_client.py` | Find, read, label and send emails |
| `extractor.py` | Claude prompt, the form (Pydantic), and the Needs-review rules |
| `sheet_client.py` | Header row, duplicate lookup, add rows, read rows |
| `notifier.py` | Estimator summary email (print-only while `DRY_RUN=true`) |
| `main.py` | The intake run |
| `daily_check.py` | 48-hour / no-estimator check |
| `accuracy_check.py` | Accuracy score against the answer key |

## Running it

```bash
cd ~/bid-intake-agent
source .venv/bin/activate
python main.py            # process new bid emails
python daily_check.py     # 48-hour check
python accuracy_check.py  # score against the answer key
```

Set `DRY_RUN=true` in `.env` to print emails instead of sending them.

To replay the demo from the start: `python tools/demo_reset.py` (clears the sheet
rows and the Processed labels after you type RESET; emails and logs are kept).

### Setup on a new machine

1. Google Cloud: enable the Gmail API and Google Sheets API, create a **Desktop app**
   OAuth client, save it as `credentials.json` in this folder.
2. Claude: `ant auth login` (or set `ANTHROPIC_API_KEY`).
3. `cp .env.example .env` and fill in your sheet ID and email.
4. `python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`

Logs: `logs/runs.log` (every run), `logs/extractions.jsonl` (what Claude returned
for each email), `logs/accuracy.log` (accuracy history).

## Results on 10 deliberately messy test emails

10/10 emails handled correctly (row count, confirmed dates, and review flags),
about $0.35 per run of all 10 emails.

| Messy case | How it's handled |
|---|---|
| All details only inside the PDF, empty body | Claude reads the PDF |
| Scanned image PDF | Claude reads the image |
| Two projects in one email | Two rows, each with its own due date |
| Addendum or resend changes the date | Newest date used, old date noted |
| "next Friday", "asap", "TBD", "02/03/27" | Needs review, with the possible readings in Notes |
| Award notice (not a bid) | No row, logged as "not a bid" |

## Design decisions (interview talking points)

- **Claude reads, code decides.** Claude fills a fixed form (structured output,
  so the reply always matches the schema). The Status is set by plain Python rules
  that check the date is clear and in a real date format. So "never guess" doesn't
  rely on the AI alone.
- **Evidence, not trust.** Claude must quote the exact words it based the due date on,
  so a person can check it in seconds.
- **No duplicates, even after a crash.** Two layers: the Gmail "Processed" label,
  and the Gmail message ID stored in the sheet. Rows are written *before* the label
  is added, and the sheet is checked first.
- **Failures retry themselves.** If one email errors, it's logged and left
  unlabeled, so the next run tries it again; the other emails still go through.
- **Safe by default.** Emails are print-only until `DRY_RUN=false`. Sheet writes use
  RAW mode so text from an email can never become a spreadsheet formula. Email
  content is treated as data: the prompt tells Claude not to follow instructions
  inside emails.
- **Least privilege.** Google access is limited to: read/label email, send email,
  edit sheets. Secrets (`credentials.json`, `token.json`, `.env`) are in `.gitignore`.
- **Measurable.** An answer key plus `accuracy_check.py` turns "it seems to work"
  into a score that's tracked over time, so prompt changes can be tested.
- **Bonus catch.** Claude also flags when the sender's real address doesn't match
  the company name shown, which is a common sign of a fake or phishing bid request.

## Possible next steps

- Schedule intake every 15 minutes and the daily check at 7 AM (macOS launchd or cron).
- Read the estimator's name from the sheet and email them directly.
- Run it on a server with an API key stored in a secret manager.
