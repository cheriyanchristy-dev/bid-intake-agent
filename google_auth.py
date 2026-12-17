"""
google_auth.py - logs in to your Google account.

The first time, it opens a browser so you can click "Allow". Google then
gives us a token, which we save to token.json so you don't have to log in
again every run. If the token expires, it refreshes it automatically.
"""
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

import config

# The permissions ("scopes") we ask for - only what the agent needs:
SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",   # read emails + add the "Processed" label
    "https://www.googleapis.com/auth/gmail.send",     # send the estimator summary
    "https://www.googleapis.com/auth/spreadsheets",   # add rows to the tracker
]


def get_credentials():
    creds = None
    if os.path.exists(config.TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(config.TOKEN_FILE, SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())              # quietly renew an expired token
    else:
        flow = InstalledAppFlow.from_client_secrets_file(config.CREDENTIALS_FILE, SCOPES)
        creds = flow.run_local_server(port=0)  # opens the browser login

    with open(config.TOKEN_FILE, "w") as f:
        f.write(creds.to_json())
    os.chmod(config.TOKEN_FILE, 0o600)         # only your user can read it
    return creds
