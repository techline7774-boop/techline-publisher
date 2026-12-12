"""Verify the Instagram token: which Instagram account it reaches, remaining
publishing quota, and when the stored token expires. Never prints tokens."""
import datetime as dt, json, sys, urllib.parse, urllib.request, urllib.error
import publish as P

def get(path, token, **p):
    p["access_token"] = token
    try:
        with urllib.request.urlopen(f"{P.API}/{path}?{urllib.parse.urlencode(p)}", timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        print(f"ERROR {path}: {e.code} {e.read().decode(errors='replace')[:400]}")
        return None

ok = True
print("token length:", len(P.TOKEN), "| starts with EAA:", P.TOKEN.startswith("EAA"))
dbg = get("debug_token", P.TOKEN, input_token=P.TOKEN)
if dbg:
    d = dbg.get("data", {})
    exp = d.get("expires_at")
    print("token valid:", d.get("is_valid"), "| type:", d.get("type"),
          "| expires:", dt.datetime.fromtimestamp(exp, dt.timezone.utc).date() if exp else "never")
    print("scopes:", ",".join(d.get("scopes", [])))
pt = P.page_token()
print("using Page token for Tech Line:", pt != P.TOKEN)
acct = get(P.IG_USER, pt, fields="username")
print("instagram account:", acct and acct.get("username"))
if not acct or acct.get("username") != P.EXPECTED_IG:
    ok = False
lim = get(f"{P.IG_USER}/content_publishing_limit", pt, fields="quota_usage,config")
print("publishing limit:", lim and json.dumps(lim.get("data", lim)))
sys.exit(0 if ok else 1)
