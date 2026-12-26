"""Publish due, approved posts from posts.json: Instagram (Graph API; Facebook-login route by default, IG_API_HOST=graph.instagram.com for Instagram login),
YouTube (youtube.py) and TikTok (tiktok.py). Writes status back to posts.json.
YouTube/TikTok run only when repo variables YOUTUBE_ENABLED / TIKTOK_ENABLED are "1".

Env: IG_ACCESS_TOKEN (secret), GITHUB_REPOSITORY, MEDIA_REF (branch, default main),
     GRAPH_VERSION (default v23.0), DRY_RUN=1 to only print what would publish.
"""
import datetime as dt, json, os, pathlib, subprocess, sys, time, urllib.parse, urllib.request, urllib.error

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
# Cloudflare R2 bucket "techline-files" (public dev URL). Daily folders are named by date (2026-12-27/...),
# and the schedule Claude maintains lives at schedule/posts.json. Media paths starting with "r2:" come from here.
R2_PUBLIC = os.environ.get("R2_PUBLIC_BASE") or "https://pub-93ee68a29114465084a21b1a44319372.r2.dev"
R2_SCHEDULE = os.environ.get("R2_SCHEDULE_KEY", "schedule/posts.json")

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
    if rel.startswith("r2:"):
        return f"{R2_PUBLIC}/{urllib.parse.quote(rel[3:])}"
    return f"https://raw.githubusercontent.com/{REPO}/{REF}/{urllib.parse.quote(rel)}"

def _fetch(url: str, timeout=300) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "techline-publisher"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def _media_bytes(rel: str) -> bytes:
    return _fetch(public_url(rel)) if rel.startswith("r2:") else (ROOT / rel).read_bytes()

def _rupload(rel: str, **params) -> str:
    data = _media_bytes(rel)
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

def video_container(rel: str, **params) -> str:
    """Create a video container: resumable upload (retried), then video_url as a last resort."""
    last = None
    for i in range(3):
        try:
            return _rupload(rel, **params)
        except ApiError as e:
            last = e; print(f"  upload attempt {i+1} failed: {e}"); time.sleep(30 * (i + 1))
    try:
        return call("POST", f"{IG_USER}/media", video_url=public_url(rel), **params)["id"]
    except ApiError as e:
        raise ApiError(f"{last}; video_url fallback: {e}") from None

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
        extra = {"cover_url": public_url(post["cover_media"])} if post.get("cover_media") else {}
        c = video_container(post["media"][0], media_type="REELS", caption=cap, share_to_feed="true", **extra)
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
           "youtube": os.environ.get("YOUTUBE_ENABLED", "") != "0",  # on unless the repo variable says 0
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

def _git(*args, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=check, capture_output=True, text=True)

def _load():
    return json.loads(POSTS.read_text(encoding="utf-8"))

def _save_and_push(posts, msg) -> bool:
    """Write posts.json, commit and push. Returns False if another run pushed first."""
    POSTS.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _git("add", "posts.json")
    if _git("diff", "--cached", "--quiet", check=False).returncode == 0:
        return True
    _git("commit", "-q", "-m", msg)
    if _git("push", "-q", "origin", f"HEAD:{REF}", check=False).returncode == 0:
        return True
    _git("reset", "-q", "--hard", "HEAD~1")
    return False

def _sync():
    _git("fetch", "-q", "origin", REF)
    _git("reset", "-q", "--hard", f"origin/{REF}")

def _claim(pid):
    """Mark a post as 'publishing' on the remote before publishing it, so two
    overlapping runs can never publish the same post twice."""
    for _ in range(3):
        _sync()
        posts = _load()
        post = next(x for x in posts if x["id"] == pid)
        if post["status"] != "pending":
            return None, None
        post["status"] = "publishing"
        if _save_and_push(posts, f"claim {pid}"):
            return posts, post
    return None, None

def _record(pid, fields):
    for _ in range(5):
        _sync()
        posts = _load()
        post = next(x for x in posts if x["id"] == pid)
        post.update(fields)
        if _save_and_push(posts, f"publish status {pid}"):
            return
        time.sleep(3)
    raise RuntimeError(f"could not save status for {pid}")

SYNC_FIELDS = ("network", "kind", "publish_at", "approved", "caption", "media", "title", "tags", "thumb_media", "cover_media")

def import_r2_schedule():
    """Add new posts from R2 schedule/posts.json and update ones still pending. Never touches
    published/publishing/failed posts, so a post can't go out twice."""
    try:
        remote = json.loads(_fetch(f"{R2_PUBLIC}/{R2_SCHEDULE}?t={int(time.time())}", timeout=60))
    except urllib.error.HTTPError as e:
        print(f"no R2 schedule ({e.code})"); return
    except Exception as e:
        print(f"R2 schedule unreadable: {e}"); return
    for _ in range(3):
        _sync()
        posts = _load()
        by_id = {x["id"]: x for x in posts}
        changed = 0
        for r in remote:
            cur = by_id.get(r.get("id"))
            if cur is None:
                posts.append({**{k: r[k] for k in SYNC_FIELDS if k in r}, "id": r["id"], "status": "pending"})
                changed += 1
            elif cur["status"] == "pending":
                upd = {k: r[k] for k in SYNC_FIELDS if k in r and cur.get(k) != r[k]}
                if upd:
                    cur.update(upd); changed += 1
        if not changed:
            return
        print(f"R2 schedule: {changed} post(s) added/updated")
        if _save_and_push(posts, "import schedule from R2"):
            return

def _due(posts, now):
    return [x["id"] for x in posts
            if x["status"] == "pending" and x["approved"] and ENABLED.get(x["network"])
            and dt.datetime.fromisoformat(x["publish_at"]) <= now]

def main() -> int:
    if not DRY:
        import_r2_schedule()
    posts = _load()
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
    if not DRY:
        _sync()
    for pid in _due(_load(), now):
        post = next(x for x in _load() if x["id"] == pid)
        if not post["media"]:
            print(f"  !! {pid}: media not prepared"); failed = True; continue
        print(f"publishing {post['network']} {pid} ({post['kind']}) due {post['publish_at']}")
        if DRY:
            continue
        _, post = _claim(pid)
        if post is None:
            print("  -- already handled by another run, skipping"); continue
        try:
            link = publish(post)
            _record(pid, {"permalink": link, "status": "published", "error": "",
                          "published_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
            print("  ->", link)
        except Exception as e:
            attempts = post.get("attempts", 0) + 1
            _record(pid, {"error": str(e)[:500], "attempts": attempts,
                          "status": "failed" if attempts >= 3 else "pending"})
            failed = True
            print("  !!", e)
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
