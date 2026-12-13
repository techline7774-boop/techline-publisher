"""Publish due, approved posts from posts.json: Instagram (Graph API; Facebook-login route by default, IG_API_HOST=graph.instagram.com for Instagram login),
YouTube (youtube.py) and TikTok (tiktok.py). Writes status back to posts.json.
YouTube/TikTok run only when repo variables YOUTUBE_ENABLED / TIKTOK_ENABLED are "1".

Env: IG_ACCESS_TOKEN (secret), GITHUB_REPOSITORY, MEDIA_REF (branch, default main),
     GRAPH_VERSION (default v23.0), DRY_RUN=1 to only print what would publish.
"""
import datetime as dt, json, os, pathlib, sys, time, urllib.parse, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts.json"
VER = os.environ.get("GRAPH_VERSION", "v27.0")
HOST = os.environ.get("IG_API_HOST") or "graph.facebook.com"
API = f"https://{HOST}/{VER}"
IG_USER = os.environ.get("IG_USER_ID") or "17841471385694241"  # @techline777
TOKEN = "".join(os.environ.get("IG_ACCESS_TOKEN", "").split())
REPO = os.environ.get("GITHUB_REPOSITORY", "")
REF = os.environ.get("MEDIA_REF", "main")
DRY = os.environ.get("DRY_RUN") == "1"
WAIT_MAX = int(os.environ.get("WAIT_MAX_MINUTES", "180"))

class ApiError(Exception):
    pass

PAGE_ID = os.environ.get("FB_PAGE_ID") or "1544962822024920"  # Facebook Page "Tech Line"
_page_token = None

def page_token() -> str:
    """Swap the stored long-lived user token for the Tech Line Page token."""
    global _page_token
    if _page_token is None:
        q = urllib.parse.urlencode({"fields": "access_token", "access_token": TOKEN})
        try:
            with urllib.request.urlopen(f"{API}/{PAGE_ID}?{q}", timeout=60) as r:
                _page_token = json.loads(r.read()).get("access_token") or TOKEN
        except urllib.error.HTTPError as e:
            print("page token lookup failed:", e.code, e.read().decode(errors="replace")[:300])
            _page_token = TOKEN
    return _page_token

def call(method: str, path: str, **params):
    params["access_token"] = page_token() if HOST == "graph.facebook.com" else TOKEN
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(f"{url}?{data.decode()}")
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise ApiError(f"{e.code} {e.read().decode(errors='replace')[:500]}") from None

def public_url(rel: str) -> str:
    return f"https://raw.githubusercontent.com/{REPO}/{REF}/{urllib.parse.quote(rel)}"

def video_container(rel: str, **params) -> str:
    """Create a video container and upload the local file via resumable upload
    (raw.githubusercontent serves mp4 as octet-stream, so avoid video_url)."""
    data = (ROOT / rel).read_bytes()
    c = call("POST", f"{IG_USER}/media", upload_type="resumable", **params)["id"]
    req = urllib.request.Request(f"https://rupload.facebook.com/ig-api-upload/{VER}/{c}", data=data, method="POST",
        headers={"Authorization": f"OAuth {page_token()}", "offset": "0", "file_size": str(len(data))})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise ApiError(f"upload {e.code} {e.read().decode(errors='replace')[:400]}") from None
    if not res.get("success", True):
        raise ApiError(f"upload failed {res}")
    return c

def wait_ready(container: str, timeout_s: int = 600):
    end = time.time() + timeout_s
    while time.time() < end:
        st = call("GET", container, fields="status_code,status").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise ApiError(f"container {container} status {st}")
        time.sleep(15)
    raise ApiError(f"container {container} not ready after {timeout_s}s")

EXPECTED_IG = os.environ.get("EXPECTED_IG_USERNAME", "techline777")

def verify_instagram():
    name = call("GET", IG_USER, fields="username").get("username")
    if name != EXPECTED_IG:
        raise ApiError(f"token is for @{name}, expected @{EXPECTED_IG}; refusing to publish")

_verified = set()

def publish_instagram(post: dict) -> str:
    if "instagram" not in _verified:
        verify_instagram(); _verified.add("instagram")
    urls = [public_url(m) for m in post["media"]]
    kind, cap = post["kind"], post["caption"]
    if kind == "IMAGE":
        c = call("POST", f"{IG_USER}/media", image_url=urls[0], caption=cap)["id"]
    elif kind == "REEL":
        c = video_container(post["media"][0], media_type="REELS", caption=cap, share_to_feed="true")
    elif kind == "CAROUSEL":
        kids = []
        for rel, u in zip(post["media"], urls):
            if u.endswith(".mp4"):
                k = video_container(rel, media_type="VIDEO", is_carousel_item="true")
            else:
                k = call("POST", f"{IG_USER}/media", image_url=u, is_carousel_item="true")["id"]
            wait_ready(k)
            kids.append(k)
        c = call("POST", f"{IG_USER}/media", media_type="CAROUSEL", children=",".join(kids), caption=cap)["id"]
    else:
        raise ApiError(f"unknown kind {kind}")
    wait_ready(c)
    media_id = call("POST", f"{IG_USER}/media_publish", creation_id=c)["id"]
    return call("GET", media_id, fields="permalink").get("permalink", media_id)

ENABLED = {"instagram": os.environ.get("INSTAGRAM_ENABLED", "1") == "1",
           "youtube": os.environ.get("YOUTUBE_ENABLED") == "1",
           "tiktok": os.environ.get("TIKTOK_ENABLED") == "1"}

def publish(post: dict) -> str:
    net = post["network"]
    if net == "instagram":
        return publish_instagram(post)
    if net == "youtube":
        import youtube
        return youtube.publish(post, ROOT)
    if net == "tiktok":
        import tiktok
        return tiktok.publish(post, ROOT, public_url)
    raise ApiError(f"unknown network {net}")

def main() -> int:
    posts = json.loads(POSTS.read_text(encoding="utf-8"))
    # GitHub's scheduler can run hours late, so wait in-job for a post due soon.
    upcoming = [dt.datetime.fromisoformat(x["publish_at"]) for x in posts
                if x["status"] == "pending" and x["approved"] and ENABLED.get(x["network"])]
    now = dt.datetime.now(dt.timezone.utc)
    soon = [t for t in upcoming if now < t <= now + dt.timedelta(minutes=WAIT_MAX)]
    if soon and not DRY:
        secs = (min(soon) - now).total_seconds() + 5
        print(f"waiting {int(secs)}s for post due at {min(soon).isoformat()}")
        time.sleep(secs)
    now = dt.datetime.now(dt.timezone.utc)
    failed = False
    for post in posts:
        if post["status"] != "pending" or not post["approved"] or not ENABLED.get(post["network"]):
            continue
        if dt.datetime.fromisoformat(post["publish_at"]) > now:
            continue
        if not post["media"]:
            post["error"] = "media not prepared"; failed = True; continue
        print(f"publishing {post['network']} {post['id']} ({post['kind']}) due {post['publish_at']}")
        if DRY:
            continue
        try:
            post["permalink"] = publish(post)
            post["status"] = "published"
            post["error"] = ""
            post["published_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            print("  ->", post["permalink"])
        except Exception as e:
            post["error"] = str(e)[:500]
            post["attempts"] = post.get("attempts", 0) + 1
            if post["attempts"] >= 3:
                post["status"] = "failed"
            failed = True
            print("  !!", e)
    POSTS.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
