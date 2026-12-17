"""
sheet_client.py - everything that talks to the Google Sheet.

  - make sure row 1 has the right column headers
  - read the "Gmail Message ID" column so we never add the same email twice
  - add new rows at the bottom
  - read all rows (used by the daily 48-hour check)
"""
from googleapiclient.discovery import build

import config
from google_auth import get_credentials

HEADERS = [
    "Received", "Project Name", "Client", "Site Address", "Bid Due Date",
    "Scope Summary", "Attachments", "Estimator", "Status", "Notes", "Gmail Message ID",
]


def get_service():
    return build("sheets", "v4", credentials=get_credentials())


def _values(service):
    return service.spreadsheets().values()


def ensure_headers(service):
    """Writes the header row if row 1 doesn't match exactly."""
    current = _values(service).get(
        spreadsheetId=config.SHEET_ID, range=f"{config.SHEET_TAB}!A1:K1"
    ).execute().get("values", [[]])
    if current[0] != HEADERS:
        _values(service).update(
            spreadsheetId=config.SHEET_ID, range=f"{config.SHEET_TAB}!A1:K1",
            valueInputOption="RAW", body={"values": [HEADERS]},
        ).execute()


def processed_email_ids(service):
    """Gmail IDs already in the sheet. Rows look like "<email id>#1", "<email id>#2"."""
    col = _values(service).get(
        spreadsheetId=config.SHEET_ID, range=f"{config.SHEET_TAB}!K2:K"
    ).execute().get("values", [])
    return {cell[0].split("#")[0] for cell in col if cell}


def append_rows(service, rows):
    """Adds rows at the bottom. RAW means Sheets stores text exactly as given,
    so text from an email can never turn into a spreadsheet formula."""
    values = [[row.get(h, "") for h in HEADERS] for row in rows]
    _values(service).append(
        spreadsheetId=config.SHEET_ID, range=f"{config.SHEET_TAB}!A1",
        valueInputOption="RAW", insertDataOption="INSERT_ROWS",
        body={"values": values},
    ).execute()


def read_all_rows(service):
    """Every data row as a dict, plus its sheet row number (for the daily check)."""
    values = _values(service).get(
        spreadsheetId=config.SHEET_ID, range=f"{config.SHEET_TAB}!A2:K"
    ).execute().get("values", [])
    rows = []
    for n, cells in enumerate(values, start=2):
        cells = cells + [""] * (len(HEADERS) - len(cells))   # pad empty trailing cells
        rows.append({"_row": n, **dict(zip(HEADERS, cells))})
    return rows
