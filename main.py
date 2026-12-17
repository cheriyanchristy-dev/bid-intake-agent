"""
main.py - the intake run. Ties everything together:

  for each email under "Bids" that isn't labeled "Processed":
      already in the sheet?   -> skip it (no duplicates), label it Processed
      ask Claude to read it
      not a bid invitation?   -> log it, label it Processed, no row
      otherwise               -> add row(s) to the sheet, email the estimator,
                                 label it Processed

If anything fails for one email, it's logged and left unlabeled, so the next
run tries it again. Rows are written BEFORE the label is added, and the sheet
is checked first, so a crash in between still can't create a duplicate.

Run it with:   python main.py
"""
import datetime as dt
import json
import logging
import os
import time
from email.utils import parsedate_to_datetime

import config
import extractor
import gmail_client
import notifier
import sheet_client

os.makedirs(config.LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(config.LOG_DIR, "runs.log")),
        logging.StreamHandler(),   # also print to the screen
    ],
)
for noisy in ("httpx", "googleapiclient", "anthropic"):   # hide library chatter
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("bid_agent")
EXTRACTIONS_FILE = os.path.join(config.LOG_DIR, "extractions.jsonl")


def _friendly_date(header_date):
    try:
        return parsedate_to_datetime(header_date).astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return header_date


def _record(entry):
    """One line per email in extractions.jsonl - used later to measure accuracy."""
    with open(EXTRACTIONS_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")


def run():
    start = time.time()
    stats = {"seen": 0, "rows_added": 0, "needs_review": 0, "not_bids": 0,
             "duplicates": 0, "errors": 0}
    log.info("=== Run started (dry_run=%s) ===", config.DRY_RUN)

    gmail = gmail_client.get_service()
    sheets = sheet_client.get_service()
    sheet_client.ensure_headers(sheets)
    already_in_sheet = sheet_client.processed_email_ids(sheets)

    for msg_id in gmail_client.list_unprocessed_ids(gmail):
        stats["seen"] += 1
        try:
            if msg_id in already_in_sheet:
                stats["duplicates"] += 1
                log.info("Skip %s: already in sheet", msg_id)
                gmail_client.mark_processed(gmail, msg_id)
                continue

            email = gmail_client.get_email(gmail, msg_id)
            subject = email["subject"] or "(no subject)"
            result, usage = extractor.extract(
                email, lambda a: gmail_client.get_attachment_bytes(gmail, msg_id, a))
            record = {"run_at": dt.datetime.now().isoformat(timespec="seconds"),
                      "message_id": msg_id, "subject": subject,
                      "tokens_in": usage.input_tokens, "tokens_out": usage.output_tokens,
                      "extraction": result.model_dump()}

            if not result.is_bid_invitation:
                stats["not_bids"] += 1
                log.info("Not a bid, no row: %s (%s)", subject, result.not_a_bid_reason[:120])
                _record(record)
                gmail_client.mark_processed(gmail, msg_id)
                continue

            rows = extractor.build_rows(email, result)
            for row in rows:
                row["Received"] = _friendly_date(row["Received"])
            sheet_client.append_rows(sheets, rows)
            record["rows"] = rows
            _record(record)

            for row in rows:
                stats["rows_added"] += 1
                if row["Status"] == "Needs review":
                    stats["needs_review"] += 1
                log.info("Added [%s] %s | due %s", row["Status"], row["Project Name"],
                         row["Bid Due Date"] or "-")
                notifier.notify(gmail, row)

            gmail_client.mark_processed(gmail, msg_id)
            already_in_sheet.add(msg_id)
        except Exception as e:   # keep going with the other emails
            stats["errors"] += 1
            log.exception("Error on %s, left unprocessed for next run: %s", msg_id, e)

    log.info("=== Run finished in %.0fs: %s ===", time.time() - start, stats)
    return stats


if __name__ == "__main__":
    run()
