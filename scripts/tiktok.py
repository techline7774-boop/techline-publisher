"""TikTok Content Posting API (Direct Post). Needs secrets TT_CLIENT_KEY,
TT_CLIENT_SECRET, TT_REFRESH_TOKEN. Unaudited apps can only post SELF_ONLY to
private accounts, so keep TIKTOK_ENABLED off until the audit passes.
Photo posts pull from a URL prefix that must be verified in the TikTok app."""
import json, os, pathlib, subprocess, time, urllib.parse, urllib.request, urllib.error

API = "https://open.tiktokapis.com/v2"
# Photos are pulled from GitHub Pages, the URL prefix verified in the TikTok app.
PAGES = "https://techline7774-boop.github.io/techline-publisher/"

_token_cache = {}

def _token() -> str:
    if _token_cache.get("tok"):
        return _token_cache["tok"]
    data = urllib.parse.urlencode({
        "client_key": "".join(os.environ["TT_CLIENT_KEY"].split()),
        "client_secret": "".join(os.environ["TT_CLIENT_SECRET"].split()),
        "grant_type": "refresh_token", "refresh_token": "".join(os.environ["TT_REFRESH_TOKEN"].split())}).encode()
    req = urllib.request.Request(f"{API}/oauth/token/", data=data,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.loads(r.read())
    if "access_token" not in res:
        raise RuntimeError(f"token refresh failed: {res.get('error')} {res.get('error_description')}")
    print(f"::add-mask::{res['access_token']}")
    new_rt = res.get("refresh_token")
    if new_rt:
        print(f"::add-mask::{new_rt}")
        # TikTok may rotate the refresh token; keep the newest one or the next run fails.
        if new_rt != "".join(os.environ["TT_REFRESH_TOKEN"].split()):
            if os.environ.get("GH_TOKEN"):
                subprocess.run(["gh", "secret", "set", "TT_REFRESH_TOKEN", "--body", new_rt,
                                "--repo", os.environ.get("GITHUB_REPOSITORY", "techline7774-boop/techline-publisher")],
                               check=True, capture_output=True)
                print("TT_REFRESH_TOKEN rotated and saved.")
            else:
                print("WARNING: TikTok rotated the refresh token but GH_TOKEN (SECRETS_PAT) is not set.")
        os.environ["TT_REFRESH_TOKEN"] = new_rt
    _token_cache["tok"] = res["access_token"]
    return res["access_token"]

def _post(tok, path, body):
    req = urllib.request.Request(f"{API}/{path}", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} {e.read().decode(errors='replace')[:500]}") from None
    if res.get("error", {}).get("code") not in (None, "ok"):
        raise RuntimeError(json.dumps(res["error"]))
    return res.get("data", {})

def publish(post: dict, root: pathlib.Path, public_url) -> str:
    tok = _token()
    info = _post(tok, "post/publish/creator_info/query/", {})
    expected = os.environ.get("EXPECTED_TT_USERNAME", "techline7store")
    if info.get("creator_username") != expected:
        raise RuntimeError(f"token is for @{info.get('creator_username')}, expected @{expected}; refusing to post")
    levels = info.get("privacy_level_options", [])
    # Unaudited apps may only post SELF_ONLY; set TIKTOK_PRIVACY=PUBLIC_TO_EVERYONE after the audit passes.
    wanted = os.environ.get("TIKTOK_PRIVACY") or "SELF_ONLY"
    privacy = wanted if wanted in levels else "SELF_ONLY"
    if post["kind"] == "VIDEO":
        video = (root / post["media"][0]).read_bytes()
        n = len(video)
        d = _post(tok, "post/publish/video/init/", {
            "post_info": {"title": post["caption"][:2200], "privacy_level": privacy,
                          "brand_organic_toggle": True},
            "source_info": {"source": "FILE_UPLOAD", "video_size": n, "chunk_size": n, "total_chunk_count": 1}})
        up = urllib.request.Request(d["upload_url"], data=video, method="PUT", headers={
            "Content-Type": "video/mp4", "Content-Range": f"bytes 0-{n-1}/{n}"})
        urllib.request.urlopen(up, timeout=1800).read()
    else:
        d = _post(tok, "post/publish/content/init/", {
            "post_info": {"title": post.get("title", "")[:90], "description": post["caption"][:4000],
                          "privacy_level": privacy, "brand_organic_toggle": True},
            "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0,
                            "photo_images": [PAGES + urllib.parse.quote(m) for m in post["media"]]},
            "post_mode": "DIRECT_POST", "media_type": "PHOTO"})
    pid = d["publish_id"]
    for _ in range(60):
        s = _post(tok, "post/publish/status/fetch/", {"publish_id": pid})
        if s.get("status") == "PUBLISH_COMPLETE":
            ids = s.get("publicaly_available_post_id") or s.get("publicly_available_post_id") or []
            return (f"tiktok post {ids[0]}" if ids else f"tiktok publish_id {pid}") + ("" if privacy == "PUBLIC_TO_EVERYONE" else " (PRIVATE)")
        if s.get("status") == "FAILED":
            raise RuntimeError(f"tiktok failed: {s.get('fail_reason')}")
        time.sleep(10)
    raise RuntimeError("tiktok status timeout")
