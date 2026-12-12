"""Verify the Instagram token and show the account it publishes to and the
remaining publishing quota. Facebook-login route: IG_USER_ID + Page token."""
import json, os, urllib.parse, urllib.request
TOKEN = os.environ["IG_ACCESS_TOKEN"]
VER = os.environ.get("GRAPH_VERSION", "v27.0")
HOST = os.environ.get("IG_API_HOST") or "graph.facebook.com"
IG = os.environ.get("IG_USER_ID") or "17841471385694241"  # @techline777
def get(path, **p):
    p["access_token"] = TOKEN
    with urllib.request.urlopen(f"https://{HOST}/{VER}/{path}?{urllib.parse.urlencode(p)}", timeout=60) as r:
        return json.loads(r.read())
dbg = get("debug_token", input_token=TOKEN).get("data", {})
exp = dbg.get("data_access_expires_at") or dbg.get("expires_at")
import datetime as dt
if exp:
    print("token expires:", dt.datetime.fromtimestamp(exp, dt.timezone.utc).date(), "(0 = never)")
print("account:", get(IG, fields="username").get("username"))
lim = get(f"{IG}/content_publishing_limit", fields="quota_usage,config")
print("publishing limit:", json.dumps(lim.get("data", lim)))
