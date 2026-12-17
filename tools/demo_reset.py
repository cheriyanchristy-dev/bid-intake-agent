"""
demo_reset.py - puts the demo back to the start so you can replay it.

  - clears every bid row in the sheet (row 1 headers stay)
  - removes the "Bids/Processed" label from your emails (the emails themselves
    are NOT deleted, and keep their "Bids" label)

After a reset, `python main.py` processes everything again (about $0.35 for the
10 test emails). The logs are kept, so your accuracy history isn't lost.

Run it with:   python tools/demo_reset.py
It shows what it will change and asks you to type RESET first.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
import gmail_client  # noqa: E402
import sheet_client  # noqa: E402


def processed_ids(gmail, label_id):
    ids, token = [], None
    while True:
        resp = gmail.users().messages().list(
            userId="me", labelIds=[label_id], pageToken=token, maxResults=500).execute()
        ids += [m["id"] for m in resp.get("messages", [])]
        token = resp.get("nextPageToken")
        if not token:
            return ids


def main():
    gmail = gmail_client.get_service()
    sheets = sheet_client.get_service()

    rows = sheet_client.read_all_rows(sheets)
    label_id = gmail_client.get_label_id(gmail, config.PROCESSED_LABEL)
    ids = processed_ids(gmail, label_id) if label_id else []

    print("This will:")
    print(f"  - clear {len(rows)} bid row(s) from the sheet (headers stay)")
    print(f"  - remove the '{config.PROCESSED_LABEL}' label from {len(ids)} email(s) (emails are kept)")
    if not rows and not ids:
        print("Nothing to reset.")
        return
    if input("Type RESET to continue: ").strip() != "RESET":
        print("Cancelled. Nothing changed.")
        return

    if rows:
        sheets.spreadsheets().values().clear(
            spreadsheetId=config.SHEET_ID, range=f"{config.SHEET_TAB}!A2:K").execute()
    for i in range(0, len(ids), 1000):   # Gmail allows 1000 per batch
        gmail.users().messages().batchModify(
            userId="me", body={"ids": ids[i:i + 1000], "removeLabelIds": [label_id]}).execute()
    print("Done. Run `python main.py` to process the emails again.")


if __name__ == "__main__":
    main()
