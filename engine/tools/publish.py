"""Publish one finished video.   python tools/publish.py --video final.mp4 --meta meta.json --platforms instagram,tiktok [--live]
Dry run unless --live is passed AND config/automation.json has "dry_run": false.
!! UNTESTED against the real APIs (no accounts were available while writing it). Keep dry_run on until you have
   run one post by hand and checked the result on the platform.
Instagram Reels (Graph API): env IG_USER_ID, IG_ACCESS_TOKEN (Instagram professional account, publish permission).
TikTok (Content Posting API): env TIKTOK_ACCESS_TOKEN with video.publish scope. Apps that TikTok has not audited can
only post privately (privacy_level SELF_ONLY), which is the default here."""
import argparse, json, os, sys, time
import requests

root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
cfg = json.load(open(os.path.join(root, "config", "automation.json"), encoding="utf-8"))
ap = argparse.ArgumentParser()
ap.add_argument("--video", required=True); ap.add_argument("--meta", required=True)
ap.add_argument("--platforms", default=""); ap.add_argument("--live", action="store_true")
o = ap.parse_args()
meta = json.load(open(o.meta, encoding="utf-8"))
live = o.live and not cfg.get("dry_run", True)
caption = meta.get("caption") or (meta.get("title", "") + " " + " ".join(meta.get("hashtags", [])))
title = (meta.get("title") or "")[:90]
size = os.path.getsize(o.video)


def instagram():
    uid, tok = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    g = "https://graph.facebook.com/v21.0"
    r = requests.post(f"{g}/{uid}/media", data={"media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200], "access_token": tok}, timeout=60)
    r.raise_for_status(); j = r.json(); cid, uri = j["id"], j["uri"]
    with open(o.video, "rb") as f:
        up = requests.post(uri, headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)}, data=f, timeout=600)
    up.raise_for_status()
    for _ in range(40):
        st = requests.get(f"{g}/{cid}", params={"fields": "status_code", "access_token": tok}, timeout=30).json().get("status_code")
        if st == "FINISHED":
            break
        if st == "ERROR":
            raise RuntimeError("instagram processing error")
        time.sleep(6)
    pub = requests.post(f"{g}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60)
    pub.raise_for_status(); return pub.json()


def tiktok():
    tok = os.environ["TIKTOK_ACCESS_TOKEN"]
    privacy = cfg.get("platforms", {}).get("tiktok", {}).get("privacy_level", "SELF_ONLY")
    body = {"post_info": {"title": caption[:2200], "privacy_level": privacy, "disable_duet": False, "disable_comment": False, "disable_stitch": False},
            "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}}
    r = requests.post("https://open.tiktokapis.com/v2/post/publish/video/init/", json=body,
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"}, timeout=60)
    r.raise_for_status(); d = r.json()["data"]
    with open(o.video, "rb") as f:
        up = requests.put(d["upload_url"], data=f, headers={"Content-Type": "video/mp4", "Content-Length": str(size),
                                                              "Content-Range": f"bytes 0-{size - 1}/{size}"}, timeout=600)
    up.raise_for_status(); return d


for name in [p for p in o.platforms.split(",") if p]:
    plan = f"{name}: {os.path.basename(o.video)} ({size / 1e6:.1f} MB), title={title!r}, caption={caption[:80]!r}..."
    if not live:
        print("DRY RUN ->", plan); continue
    print("POSTING ->", plan)
    res = {"instagram": instagram, "tiktok": tiktok}[name]()
    print("done:", json.dumps(res)[:300])
