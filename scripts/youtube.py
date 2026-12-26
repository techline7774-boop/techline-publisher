"""YouTube upload via Data API v3 (resumable). Needs secrets YT_CLIENT_ID,
YT_CLIENT_SECRET, YT_REFRESH_TOKEN. Since 2 Nov 2026 unaudited API projects may upload publicly.
Media paths starting with "r2:" are fetched from the public Cloudflare R2 bucket."""
import json, os, pathlib, urllib.parse, urllib.request

def _token() -> str:
    data = urllib.parse.urlencode({
        "client_id": "".join(os.environ["YT_CLIENT_ID"].split()),
        "client_secret": "".join(os.environ["YT_CLIENT_SECRET"].split()),
        "refresh_token": "".join(os.environ["YT_REFRESH_TOKEN"].split()),
        "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data, timeout=60) as r:
        return json.loads(r.read())["access_token"]

R2_PUBLIC = os.environ.get("R2_PUBLIC_BASE") or "https://pub-93ee68a29114465084a21b1a44319372.r2.dev"

def _bytes(root: pathlib.Path, rel: str) -> bytes:
    if rel.startswith("r2:"):
        req = urllib.request.Request(f"{R2_PUBLIC}/{urllib.parse.quote(rel[3:])}", headers={"User-Agent": "techline-publisher"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.read()
    return (root / rel).read_bytes()

EXPECTED_CHANNEL = os.environ.get("EXPECTED_YT_CHANNEL", "UC8r0YlxXAApm9BEfZ2eSVbA")

def _verify(tok):
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true",
                                 headers={"Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        ids = [c["id"] for c in json.loads(r.read()).get("items", [])]
    if EXPECTED_CHANNEL not in ids:
        raise RuntimeError(f"token is for channel {ids}, expected {EXPECTED_CHANNEL}; refusing to upload")

def publish(post: dict, root: pathlib.Path) -> str:
    tok = _token()
    _verify(tok)
    video = _bytes(root, post["media"][0])
    meta = {"snippet": {"title": post["title"][:100], "description": post["caption"][:5000],
                        "tags": post.get("tags", []), "categoryId": "28"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode(), method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(video))})
    with urllib.request.urlopen(req, timeout=120) as r:
        loc = r.headers["Location"]
    up = urllib.request.Request(loc, data=video, method="PUT", headers={"Content-Type": "video/mp4"})
    with urllib.request.urlopen(up, timeout=1800) as r:
        vid = json.loads(r.read())
    thumb = post.get("thumb_media")
    if thumb:
        try:
            t = urllib.request.Request(
                f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid['id']}",
                data=_bytes(root, thumb), method="POST",
                headers={"Authorization": f"Bearer {tok}",
                         "Content-Type": "image/png" if thumb.lower().endswith(".png") else "image/jpeg"})
            urllib.request.urlopen(t, timeout=120).read()
        except Exception as e:  # custom thumbnails need a phone-verified channel
            print("  thumbnail skipped:", e)
    note = "" if vid.get("status", {}).get("privacyStatus") == "public" else f" ({vid.get('status', {}).get('privacyStatus', 'unknown').upper()})"
    return f"https://www.youtube.com/watch?v={vid['id']}{note}"
