"""Verify the TikTok token reaches @techline7store (via creator_info). Never prints tokens."""
import os, sys
import tiktok
try:
    tok = tiktok._token()
    print(f"::add-mask::{tok}")
    info = tiktok._post(tok, "post/publish/creator_info/query/", {})
except Exception as e:
    print("tiktok check failed:", str(e)[:300]); sys.exit(1)
expected = os.environ.get("EXPECTED_TT_USERNAME", "techline7store")
print("tiktok account:", info.get("creator_username"), "|", info.get("creator_nickname"),
      "| privacy options:", info.get("privacy_level_options"),
      "| max video seconds:", info.get("max_video_post_duration_sec"))
print("matches:", info.get("creator_username") == expected)
sys.exit(0 if info.get("creator_username") == expected else 1)
