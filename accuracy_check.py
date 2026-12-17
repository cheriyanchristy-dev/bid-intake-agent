"""
accuracy_check.py - scores the agent against test_emails/answer_key.csv.

For each test email it checks three things:
  1. Count   - right number of sheet rows (0 for non-bids, 2 for two-project emails)
  2. Dates   - every date the agent CONFIRMED matches the answer key
  3. Flags   - emails with missing / relative / ambiguous dates were sent to
               "Needs review" instead of being guessed

It reads logs/extractions.jsonl (written by main.py), so it costs nothing.
Results are printed and appended to logs/accuracy.log.

Run it with:   python accuracy_check.py
"""
import csv
import datetime as dt
import glob
import json
import os
import re
from collections import Counter
from email import policy
from email.parser import BytesParser

import config

KEY_FILE = os.path.join(config.PROJECT_DIR, "test_emails", "answer_key.csv")
EXTRACTIONS = os.path.join(config.LOG_DIR, "extractions.jsonl")
ISO = re.compile(r"\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?")


def eml_subjects():
    """file name -> subject, so answer-key rows can be matched to Gmail emails."""
    out = {}
    for path in glob.glob(os.path.join(config.PROJECT_DIR, "test_emails", "*.eml")):
        with open(path, "rb") as f:
            out[os.path.basename(path)] = str(BytesParser(policy=policy.default).parse(f)["Subject"] or "")
    return out


def expected_from_key(row):
    """Turns the answer key's free-text due date into (confirmed dates, number flagged)."""
    count = int(re.match(r"\d+", row["count"]).group())
    text = re.sub(r"\([^)]*\)", "", row["expected due date"])   # drop "(superseded ...)" notes
    confirmed = []
    if count:
        for part in text.split(";"):
            m = ISO.search(part)
            if m:
                confirmed.append(m.group())
    # Every project without a confirmed date should have been flagged for review.
    flagged = count - len(confirmed)
    return count, confirmed, flagged


def latest_results():
    """subject -> the most recent extraction record for that email."""
    results = {}
    with open(EXTRACTIONS) as f:
        for line in f:
            rec = json.loads(line)
            results[rec["subject"]] = rec
    return results


def dates_match(expected, got):
    """An expected "2027-01-08" (no time) matches "2027-01-08" or "2027-01-08 HH:MM"."""
    got = list(got)
    for e in expected:
        hit = next((g for g in got if g == e or (len(e) == 10 and g.startswith(e))), None)
        if hit is None:
            return False
        got.remove(hit)
    return not got


def run():
    subjects = eml_subjects()
    results = latest_results()
    lines, totals = [], Counter()

    with open(KEY_FILE) as f:
        key_rows = list(csv.DictReader(f))

    for k in key_rows:
        subject = subjects.get(k["file"], "")
        rec = results.get(subject)
        name = k["file"][:40]
        if rec is None:
            lines.append(f"{name:<42} NOT PROCESSED YET")
            totals["missing"] += 1
            continue

        exp_count, exp_dates, exp_flagged = expected_from_key(k)
        rows = rec.get("rows", [])
        got_dates = [r["Bid Due Date"] for r in rows if r["Bid Due Date"]]
        got_flagged = sum(1 for r in rows if not r["Bid Due Date"])

        checks = {
            "count": len(rows) == exp_count,
            "dates": dates_match(exp_dates, got_dates),
            "flags": got_flagged == exp_flagged,
        }
        for c, ok in checks.items():
            totals[c] += ok
        ok_all = all(checks.values())
        totals["emails_correct"] += ok_all
        marks = "  ".join(f"{c}:{'OK' if ok else 'XX'}" for c, ok in checks.items())
        lines.append(f"{name:<42} {marks}" + ("" if ok_all else
                     f"   expected {exp_dates} +{exp_flagged} flagged, got {got_dates} +{got_flagged} flagged"))

    n = len(key_rows) - totals["missing"]
    summary = (f"Emails fully correct: {totals['emails_correct']}/{n} | "
               f"count {totals['count']}/{n}, dates {totals['dates']}/{n}, flags {totals['flags']}/{n}")
    report = "\n".join(lines + ["", summary])
    print(report)
    with open(os.path.join(config.LOG_DIR, "accuracy.log"), "a") as f:
        f.write(f"\n=== {dt.datetime.now():%Y-%m-%d %H:%M} ({config.CLAUDE_MODEL}) ===\n{report}\n")


if __name__ == "__main__":
    run()
