"""Post ONE TikTok video privately (SELF_ONLY) for the TikTok app review demo.
Does not change posts.json."""
import json, os, pathlib, sys
import tiktok
root = pathlib.Path(__file__).resolve().parent.parent
posts = json.loads((root / "posts.json").read_text())
pid = os.environ.get("POST_ID", "").strip()
cands = [p for p in posts if p["network"] == "tiktok" and p["kind"] == "VIDEO" and (not pid or str(p["id"]) == pid)]
if not cands:
    print("no TikTok video post found"); sys.exit(1)
post = dict(cands[0])
os.environ["TIKTOK_PRIVACY"] = "SELF_ONLY"
print("posting privately (SELF_ONLY) to @techline7store:", post["id"], post.get("title", "")[:60])
print(tiktok.publish(post, root, None))
