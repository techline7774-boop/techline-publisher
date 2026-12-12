"""Verify the Instagram token, show the account it publishes to and remaining
publishing quota, and refresh the long-lived token (valid 60 days).
The refreshed token is printed masked; update the secret manually if it changed."""
import json, os, sys, urllib.parse, urllib.request
TOKEN = os.environ["IG_ACCESS_TOKEN"]
VER = os.environ.get("GRAPH_VERSION", "v23.0")
def get(url, **p):
    p["access_token"] = TOKEN
    with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(p)}", timeout=60) as r:
        return json.loads(r.read())
me = get(f"https://graph.instagram.com/{VER}/me", fields="user_id,username,account_type")
print("account:", me.get("username"), me.get("account_type"))
lim = get(f"https://graph.instagram.com/{VER}/me/content_publishing_limit", fields="quota_usage,config")
print("publishing limit:", json.dumps(lim.get("data", lim)))
r = get("https://graph.instagram.com/refresh_access_token", grant_type="ig_refresh_token")
print("token refreshed, expires_in days:", int(r.get("expires_in", 0)) // 86400)
