"""
config.py - one place for all settings.

Reads the .env file (which stays on your Mac) so no IDs or emails are
hard-coded in the rest of the code.
"""
import os

from dotenv import load_dotenv

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(PROJECT_DIR, ".env"))

SHEET_ID = os.environ["SHEET_ID"]
SHEET_TAB = os.getenv("SHEET_TAB", "Sheet1")
GMAIL_LABEL = os.getenv("GMAIL_LABEL", "Bids")
PROCESSED_LABEL = GMAIL_LABEL + "/Processed"   # shows as a sub-label under "Bids"
ESTIMATOR_EMAIL = os.getenv("ESTIMATOR_EMAIL", "")
# Safety switch: while true, summary emails are printed, not sent.
DRY_RUN = os.getenv("DRY_RUN", "true").lower() != "false"

CLAUDE_MODEL = "claude-opus-5-5"

CREDENTIALS_FILE = os.path.join(PROJECT_DIR, "credentials.json")  # from Google Cloud
TOKEN_FILE = os.path.join(PROJECT_DIR, "token.json")              # saved after first login
LOG_DIR = os.path.join(PROJECT_DIR, "logs")
