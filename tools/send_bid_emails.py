"""
Send the test bid emails to your own Gmail inbox.

How to use:
  1. Unzip messy_bid_emails.zip into ~/bid-intake-agent/test_emails/
     (only the bid .eml files should be in that folder).
  2. Make a Gmail app password: Google Account > Security > 2-Step Verification > App passwords.
     (2-Step Verification has to be on.)
  3. Test first without sending:
        python tools/send_bid_emails.py --dry-run
  4. Then send for real:
        python tools/send_bid_emails.py
     It asks for the app password. Nothing is saved.
"""
import glob
import os
import smtplib
import sys
import time
from email import policy
from email.parser import BytesParser
from email.utils import formataddr, parseaddr
from getpass import getpass

# Your Gmail address comes from .env (ESTIMATOR_EMAIL), so it isn't written in the code.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
GMAIL = config.ESTIMATOR_EMAIL
# Read emails ONLY from the project's test_emails folder (never from Downloads),
# so personal .eml files can't be sent by accident.
FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "test_emails")
DRY_RUN = "--dry-run" in sys.argv

files = sorted(glob.glob(os.path.join(FOLDER, "*.eml")))
if not files:
    sys.exit(f"No .eml files found in {FOLDER}. Unzip the bid emails there first.")

msgs = []
for path in files:
    with open(path, "rb") as fh:
        m = BytesParser(policy=policy.default).parse(fh)

    # Gmail only lets you send from your own address, so the original bidder
    # goes in the display name and Reply-To. Subject, body, date and PDFs stay as they are.
    name, addr = parseaddr(m["From"])
    shown = name or addr
    del m["From"]
    m["From"] = formataddr((f"{shown} ({addr})", GMAIL))
    if "Reply-To" not in m:
        m["Reply-To"] = addr

    del m["To"]
    m["To"] = GMAIL
    del m["Cc"]          # don't send copies to the fake addresses
    del m["Bcc"]
    del m["Message-ID"]  # let Gmail assign a fresh one

    msgs.append((os.path.basename(path), m))

for fn, m in msgs:
    pdfs = [a.get_filename() for a in m.iter_attachments()]
    print(f"{fn}\n   Subject: {m['Subject']}\n   PDFs: {', '.join(pdfs) or 'none'}")

if DRY_RUN:
    sys.exit(f"\nDry run only. {len(msgs)} emails ready. Run without --dry-run to send.")

pw = getpass(f"\nGmail app password for {GMAIL}: ").replace(" ", "")

with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
    s.login(GMAIL, pw)
    for i, (fn, m) in enumerate(msgs, 1):
        s.send_message(m, from_addr=GMAIL, to_addrs=[GMAIL])
        print(f"Sent {i}/{len(msgs)}: {m['Subject']}")
        time.sleep(2)  # small gap so Gmail doesn't throttle

print("\nDone. Check your inbox (and the Updates or Promotions tabs).")
