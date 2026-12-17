"""
notifier.py - the summary email to the estimator for each new bid.

Each email has two versions:
  - HTML: the nicely formatted one most email apps display
  - plain text: a fallback for apps that can't show HTML
Styles are written inline because Gmail and Outlook ignore most <style> blocks.
Every value from the bid is escaped, so text from a sender's email can't
change the layout or inject links.

Safety switch: while DRY_RUN=true in .env, emails are only printed and logged,
never sent.
"""
import datetime as dt
import html
import logging

import config
import gmail_client

log = logging.getLogger("bid_agent")

GREEN, AMBER, GREY = "#1e7e34", "#b45309", "#6b7280"
SHEET_URL = f"https://docs.google.com/spreadsheets/d/{config.SHEET_ID}"


def pretty_due(text):
    """'2027-01-15 16:00' -> 'Fri, Jan 15, 2027 at 4:00 PM'."""
    for fmt, out in (("%Y-%m-%d %H:%M", "%a, %b %-d, %Y at %-I:%M %p"),
                     ("%Y-%m-%d", "%a, %b %-d, %Y")):
        try:
            return dt.datetime.strptime(text.strip(), fmt).strftime(out)
        except ValueError:
            pass
    return ""


def build_subject(row):
    due = pretty_due(row["Bid Due Date"])
    if row["Status"] == "Needs review":
        return f"⚠️ Needs review: {row['Project Name']}"
    return f"New bid: {row['Project Name']} (due {due})"


def build_text(row):
    due = pretty_due(row["Bid Due Date"]) or "Not confirmed (see notes)"
    return "\n".join([
        f"{row['Status'].upper()}: {row['Project Name']}",
        "",
        f"Due:          {due}",
        f"Client:       {row['Client'] or '-'}",
        f"Site:         {row['Site Address'] or '-'}",
        f"Attachments:  {row['Attachments'] or '-'}",
        f"Received:     {row['Received'] or '-'}",
        "",
        f"Scope: {row['Scope Summary'] or '-'}",
        "",
        f"Notes: {row['Notes'] or '-'}",
        "",
        f"Open the tracker: {SHEET_URL}",
    ])


def build_html(row):
    e = lambda s: html.escape(s or "")          # escape everything from the bid
    review = row["Status"] == "Needs review"
    color = AMBER if review else GREEN
    badge = "NEEDS REVIEW" if review else "NEW BID"
    due = pretty_due(row["Bid Due Date"])
    due_html = (f'<span style="color:#111827">{e(due)}</span>' if due
                else f'<span style="color:{AMBER}">Not confirmed &ndash; see notes</span>')

    def detail(label, value):
        return (f'<tr><td style="padding:6px 12px 6px 0;color:{GREY};font-size:13px;'
                f'white-space:nowrap;vertical-align:top">{label}</td>'
                f'<td style="padding:6px 0;font-size:14px;color:#111827">{e(value) or "&ndash;"}</td></tr>')

    attachments = "<br>".join(f"📎 {e(a.strip())}" for a in row["Attachments"].split(",") if a.strip())
    notes_bg, notes_border = ("#fffbeb", AMBER) if review else ("#f3f4f6", "#d1d5db")

    return f"""<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:#f3f4f6">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:24px 0">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0"
       style="max-width:600px;width:100%;background:#ffffff;border-radius:8px;overflow:hidden;
              font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif">

  <tr><td style="background:{color};height:6px;font-size:0;line-height:0">&nbsp;</td></tr>

  <tr><td style="padding:24px 28px 8px">
    <span style="display:inline-block;background:{color};color:#ffffff;font-size:11px;font-weight:bold;
                 letter-spacing:1px;padding:4px 10px;border-radius:12px">{badge}</span>
    <h1 style="margin:12px 0 4px;font-size:22px;line-height:1.3;color:#111827">{e(row['Project Name'])}</h1>
    <div style="font-size:15px;color:{GREY}">{e(row['Client']) or 'Client not stated'}</div>
  </td></tr>

  <tr><td style="padding:12px 28px">
    <div style="border:1px solid #e5e7eb;border-radius:6px;padding:14px 16px">
      <div style="font-size:12px;color:{GREY};text-transform:uppercase;letter-spacing:1px">Bid due</div>
      <div style="font-size:20px;font-weight:bold;margin-top:4px">{due_html}</div>
    </div>
  </td></tr>

  <tr><td style="padding:4px 28px">
    <table role="presentation" cellpadding="0" cellspacing="0">
      {detail("Site", row["Site Address"])}
      <tr><td style="padding:6px 12px 6px 0;color:{GREY};font-size:13px;vertical-align:top">Attachments</td>
          <td style="padding:6px 0;font-size:14px;color:#111827">{attachments or "&ndash;"}</td></tr>
      {detail("Received", row["Received"])}
    </table>
  </td></tr>

  <tr><td style="padding:12px 28px 4px">
    <div style="font-size:12px;color:{GREY};text-transform:uppercase;letter-spacing:1px">Scope</div>
    <p style="margin:6px 0 0;font-size:14px;line-height:1.5;color:#111827">{e(row['Scope Summary']) or '&ndash;'}</p>
  </td></tr>

  <tr><td style="padding:12px 28px">
    <div style="background:{notes_bg};border-left:4px solid {notes_border};padding:12px 14px;border-radius:4px">
      <div style="font-size:12px;color:{GREY};text-transform:uppercase;letter-spacing:1px">
        {"Why it needs review" if review else "Notes"}</div>
      <p style="margin:6px 0 0;font-size:14px;line-height:1.5;color:#111827">{e(row['Notes']) or '&ndash;'}</p>
    </div>
  </td></tr>

  <tr><td style="padding:8px 28px 28px">
    <a href="{SHEET_URL}" style="display:inline-block;background:#111827;color:#ffffff;text-decoration:none;
       font-size:14px;font-weight:bold;padding:10px 18px;border-radius:6px">Open Estimating Tracker</a>
  </td></tr>

  <tr><td style="padding:14px 28px;background:#f9fafb;font-size:12px;color:{GREY};border-top:1px solid #e5e7eb">
    Sent automatically by the Bid Intake Agent. Assign an estimator in the tracker.
  </td></tr>
</table>
</td></tr></table>
</body></html>"""


def notify(gmail_service, row):
    subject, text, html_body = build_subject(row), build_text(row), build_html(row)
    if config.DRY_RUN or not config.ESTIMATOR_EMAIL:
        print(f"\n--- [DRY RUN] email NOT sent, would go to {config.ESTIMATOR_EMAIL or '(no address)'} ---")
        print(f"Subject: {subject}\n{text}\n")
        log.info("DRY RUN summary (not sent): %s", subject)
        return
    gmail_client.send_email(gmail_service, config.ESTIMATOR_EMAIL, subject, text, html=html_body)
    log.info("Summary sent to estimator: %s", subject)
