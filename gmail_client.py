"""
gmail_client.py - everything that talks to Gmail.

  - find emails under the "Bids" label that aren't marked "Processed" yet
  - pull out the subject, sender, date, body text and attachments
  - mark an email as processed (adds the "Bids/Processed" label)
  - send a plain-text email
"""
import base64
import html
import re
from email.message import EmailMessage

from googleapiclient.discovery import build

import config
from google_auth import get_credentials


def get_service():
    return build("gmail", "v1", credentials=get_credentials())


def get_label_id(service, name, create=False):
    """Gmail uses internal IDs for labels; this looks one up by its name."""
    labels = service.users().labels().list(userId="me").execute().get("labels", [])
    for label in labels:
        if label["name"].lower() == name.lower():
            return label["id"]
    if create:
        new = service.users().labels().create(userId="me", body={"name": name}).execute()
        return new["id"]
    return None


def list_unprocessed_ids(service):
    """IDs of emails labeled "Bids" that do NOT also have "Bids/Processed"."""
    bids_id = get_label_id(service, config.GMAIL_LABEL)
    if not bids_id:
        raise SystemExit(f'Gmail label "{config.GMAIL_LABEL}" not found.')
    processed_id = get_label_id(service, config.PROCESSED_LABEL, create=True)

    ids, page_token = [], None
    while True:
        resp = service.users().messages().list(
            userId="me", labelIds=[bids_id], pageToken=page_token, maxResults=100
        ).execute()
        ids += [m["id"] for m in resp.get("messages", [])]
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    unprocessed = []
    for msg_id in ids:
        meta = service.users().messages().get(userId="me", id=msg_id, format="minimal").execute()
        if processed_id not in meta.get("labelIds", []):
            unprocessed.append(msg_id)
    return unprocessed


def _decode(data):
    return base64.urlsafe_b64decode(data.encode()).decode("utf-8", errors="replace")


def _html_to_text(raw):
    raw = re.sub(r"(?is)<(script|style).*?</\1>", "", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", raw)
    return html.unescape(re.sub(r"<[^>]+>", "", raw))


def get_email(service, msg_id):
    """Returns a simple dict with everything Claude needs to read the email."""
    msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
    headers = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}

    plain, html_parts, attachments = [], [], []

    def walk(part):   # emails are nested "parts"; visit each one
        filename = part.get("filename")
        body = part.get("body", {})
        if filename:
            attachments.append({
                "filename": filename,
                "mime_type": part.get("mimeType", ""),
                "attachment_id": body.get("attachmentId"),
                "data": body.get("data"),   # small attachments come inline
            })
        elif part.get("mimeType") == "text/plain" and body.get("data"):
            plain.append(_decode(body["data"]))
        elif part.get("mimeType") == "text/html" and body.get("data"):
            html_parts.append(_html_to_text(_decode(body["data"])))
        for sub in part.get("parts", []):
            walk(sub)

    walk(msg["payload"])
    return {
        "id": msg_id,
        "subject": headers.get("subject", ""),
        "from": headers.get("from", ""),
        "reply_to": headers.get("reply-to", ""),
        "date": headers.get("date", ""),
        "body": "\n".join(plain) if plain else "\n".join(html_parts),
        "attachments": attachments,
    }


def get_attachment_bytes(service, msg_id, attachment):
    data = attachment.get("data")
    if not data:
        data = service.users().messages().attachments().get(
            userId="me", messageId=msg_id, id=attachment["attachment_id"]
        ).execute()["data"]
    return base64.urlsafe_b64decode(data.encode())


def mark_processed(service, msg_id):
    label_id = get_label_id(service, config.PROCESSED_LABEL, create=True)
    service.users().messages().modify(
        userId="me", id=msg_id, body={"addLabelIds": [label_id]}
    ).execute()


def send_email(service, to, subject, body, html=None):
    """Sends plain text, plus an HTML version if given. Email apps show the HTML
    one; the plain text is a fallback for apps that can't display HTML."""
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    service.users().messages().send(userId="me", body={"raw": raw}).execute()


if __name__ == "__main__":
    # Quick check: list what's waiting under the Bids label. Reads only; the one
    # change it may make is creating the empty "Bids/Processed" label.
    svc = get_service()
    ids = list_unprocessed_ids(svc)
    print(f"{len(ids)} unprocessed email(s) under '{config.GMAIL_LABEL}':")
    for i in ids:
        e = get_email(svc, i)
        names = ", ".join(a["filename"] for a in e["attachments"]) or "none"
        print(f"- {e['subject'] or '(no subject)'}  |  attachments: {names}")
