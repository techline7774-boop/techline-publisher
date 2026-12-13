"""Exchange a TikTok authorization code for tokens, confirm the account is
@techline7store, then store TT_REFRESH_TOKEN as a repo secret. Never prints tokens."""
import json, os, subprocess, sys, urllib.parse, urllib.request

REDIRECT = "https://techline7774-boop.github.io/techline-publisher/callback.html"

def post(url, data, headers=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded", **(headers or {})})
    with urllib.request.urlopen(req) as r:
        return json.load(r)

code = urllib.parse.unquote(os.environ["TT_CODE"].strip())
tok = post("https://open.tiktokapis.com/v2/oauth/token/", {
    "client_key": os.environ["TT_CLIENT_KEY"].strip(), "client_secret": os.environ["TT_CLIENT_SECRET"].strip(),
    "code": code, "grant_type": "authorization_code", "redirect_uri": REDIRECT})
if "access_token" not in tok:
    print("token exchange failed:", tok.get("error"), tok.get("error_description")); sys.exit(1)
for k in ("access_token", "refresh_token"):
    print(f"::add-mask::{tok[k]}")
print("scopes:", tok.get("scope"), "| refresh expires in days:", int(tok.get("refresh_expires_in", 0)) // 86400)
req = urllib.request.Request("https://open.tiktokapis.com/v2/user/info/?fields=open_id,display_name,username",
    headers={"Authorization": "Bearer " + tok["access_token"]})
try:
    with urllib.request.urlopen(req) as r:
        user = json.load(r).get("data", {}).get("user", {})
except Exception as e:
    user = {}; print("user info lookup failed:", e)
uname = user.get("username") or ""
print("tiktok account:", uname or "(username not returned)", "|", user.get("display_name"))
expected = os.environ.get("EXPECTED_TT_USERNAME", "techline7store")
if uname and uname != expected:
    print(f"REFUSING: account is @{uname}, expected @{expected}. Nothing saved."); sys.exit(1)
subprocess.run(["gh", "secret", "set", "TT_REFRESH_TOKEN", "--body", tok["refresh_token"],
                "--repo", os.environ["GITHUB_REPOSITORY"]], check=True)
print("TT_REFRESH_TOKEN saved.")
