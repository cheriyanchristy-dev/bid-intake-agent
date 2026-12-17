"""
daily_check.py - run once a day (e.g. 7 AM).

Flags any bid that is due within the next 48 hours and has no estimator
assigned. It also lists bids that have no confirmed due date yet, because those
can't be checked against the 48-hour window.

It doesn't call Claude. The alert email respects DRY_RUN, like notifier.py.

Run it with:   python daily_check.py
"""
import datetime as dt
import logging
import os

import config
import gmail_client
import sheet_client

os.makedirs(config.LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(os.path.join(config.LOG_DIR, "runs.log")),
              logging.StreamHandler()],
)
for noisy in ("httpx", "googleapiclient"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("bid_agent")

WINDOW = dt.timedelta(hours=48)
CLOSED = {"submitted", "no bid", "declined", "awarded", "lost", "won"}


def parse_due(text):
    """Date-only values count from the start of that day, so they're flagged early, not late."""
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text.strip(), fmt)
        except ValueError:
            pass
    return None


def find_urgent(rows, now):
    urgent, no_date = [], []
    for r in rows:
        if r["Status"].strip().lower() in CLOSED:
            continue
        due = parse_due(r["Bid Due Date"])
        if due is None:
            no_date.append(r)
        elif now <= due <= now + WINDOW and not r["Estimator"].strip():
            urgent.append((due, r))
    urgent.sort(key=lambda x: x[0])
    return urgent, no_date


def run(now=None):
    now = now or dt.datetime.now()
    rows = sheet_client.read_all_rows(sheet_client.get_service())
    urgent, no_date = find_urgent(rows, now)
    log.info("=== Daily check: %d bid(s) due within 48h with no estimator; "
             "%d without a confirmed due date ===", len(urgent), len(no_date))

    if not urgent and not no_date:
        return

    lines = []
    if urgent:
        lines.append("DUE WITHIN 48 HOURS - NO ESTIMATOR ASSIGNED:")
        for due, r in urgent:
            hours = (due - now).total_seconds() / 3600
            lines.append(f"  - {r['Project Name']} ({r['Client'] or 'client ?'}) "
                         f"due {r['Bid Due Date']} - about {hours:.0f}h left - sheet row {r['_row']}")
            log.warning("URGENT: %s due %s, no estimator (row %s)",
                        r["Project Name"], r["Bid Due Date"], r["_row"])
    if no_date:
        lines.append("")
        lines.append("NO CONFIRMED DUE DATE (follow up with the client):")
        for r in no_date:
            lines.append(f"  - {r['Project Name']} - sheet row {r['_row']}")
    lines += ["", f"Tracker: https://docs.google.com/spreadsheets/d/{config.SHEET_ID}"]

    subject = f"Bid deadline check: {len(urgent)} urgent, {len(no_date)} unconfirmed"
    body = "\n".join(lines)
    if config.DRY_RUN or not config.ESTIMATOR_EMAIL:
        print(f"\n--- [DRY RUN] alert NOT sent ---\nSubject: {subject}\n{body}\n")
        log.info("DRY RUN alert (not sent): %s", subject)
    else:
        gmail_client.send_email(gmail_client.get_service(), config.ESTIMATOR_EMAIL, subject, body)
        log.info("Alert sent: %s", subject)


if __name__ == "__main__":
    run()
