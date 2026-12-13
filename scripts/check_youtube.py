"""Verify YouTube credentials reach the Tech Line channel. Never prints tokens."""
import json, sys, urllib.request, urllib.error
import youtube as Y
try:
    tok = Y._token()
except urllib.error.HTTPError as e:
    print("token refresh failed:", e.code, " ".join(e.read().decode(errors="replace").split())[:300]); sys.exit(1)
req = urllib.request.Request("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                             headers={"Authorization": f"Bearer {tok}"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        items = json.loads(r.read()).get("items", [])
except urllib.error.HTTPError as e:
    print("channels.list failed:", e.code, " ".join(e.read().decode(errors="replace").split())[:300]); sys.exit(1)
for c in items:
    print("youtube channel:", c["id"], "|", c["snippet"]["title"])
ok = any(c["id"] == Y.EXPECTED_CHANNEL for c in items)
print("matches Tech Line channel:", ok)
sys.exit(0 if ok else 1)
