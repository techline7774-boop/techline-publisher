"""Download each post's source media into media/, converting PNG to JPEG
(Instagram accepts JPEG images only). Run once via the "prepare media" workflow."""
import io, json, pathlib, sys, urllib.request
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts.json"
MEDIA = ROOT / "media"

def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "techline-publisher"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()

def main() -> int:
    posts = json.loads(POSTS.read_text(encoding="utf-8"))
    MEDIA.mkdir(exist_ok=True)
    for post in posts:
        if post["media"]:
            continue
        paths = []
        for i, url in enumerate(post["source_media"], 1):
            data = fetch(url)
            ext = url.rsplit(".", 1)[-1].lower()
            if ext in ("png", "webp", "jpeg", "jpg"):
                img = Image.open(io.BytesIO(data)).convert("RGB")
                out = MEDIA / f"{post['id']}_{i}.jpg"
                img.save(out, "JPEG", quality=92)
            else:
                out = MEDIA / f"{post['id']}_{i}.{ext}"
                out.write_bytes(data)
            paths.append(f"media/{out.name}")
            print("saved", out.name)
        post["media"] = paths
        if post.get("thumbnail") and not post.get("thumb_media"):
            img = Image.open(io.BytesIO(fetch(post["thumbnail"]))).convert("RGB")
            out = MEDIA / f"{post['id']}_thumb.jpg"
            img.save(out, "JPEG", quality=90)
            post["thumb_media"] = f"media/{out.name}"
    POSTS.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0

if __name__ == "__main__":
    sys.exit(main())
