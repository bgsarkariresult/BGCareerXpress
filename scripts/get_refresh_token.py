#!/usr/bin/env python3
"""एक बार अपने कंप्यूटर पर चलाएँ: YouTube का YT_REFRESH_TOKEN निकालने के लिए।
पहले Google Cloud Console से OAuth "Desktop app" का client_secret.json डाउनलोड करें (README देखें)।
  pip install google-auth-oauthlib
  python scripts/get_refresh_token.py client_secret.json
"""
import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    sys.argv[1], scopes=["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"])
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
cfg = json.load(open(sys.argv[1]))
c = cfg.get("installed") or cfg.get("web")
print("\nइन्हें GitHub -> Settings -> Secrets -> Actions में जोड़ें:")
print("YT_CLIENT_ID     =", c["client_id"])
print("YT_CLIENT_SECRET =", c["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)
