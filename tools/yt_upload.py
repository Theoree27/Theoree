#!/usr/bin/env python3
"""Upload a finished short to YouTube via the YouTube Data API v3 (resumable upload).

Credentials come ONLY from environment variables (never printed, never written to disk):
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN   (OAuth client of the user's own Google Cloud project,
  refresh token with scope https://www.googleapis.com/auth/youtube.upload)

Usage:
  yt_upload.py VIDEO.mp4 CAPTIONS.txt [--privacy public|private|unlisted] [--publish-at 2026-12-18T09:15:00+01:00] [--dry-run]
Title + description are read from the captions file ("YouTube title:" / "YouTube description:" blocks).
"""
import json, os, re, sys, urllib.parse, urllib.request, argparse

def caption_parts(path):
    txt = open(path, encoding="utf-8").read()
    title = re.search(r"YouTube title:\n(.+)", txt).group(1).strip()
    desc = re.search(r"YouTube description:\n(.*?)\n\n(?:TikTok|Intro)", txt, re.S).group(1).strip()
    tags = sorted({h[1:] for h in re.findall(r"#\w+", desc)} - {"shorts"})
    return title, desc, tags

def access_token():
    miss = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(k)]
    if miss: sys.exit("missing environment variables: " + ", ".join(miss))
    body = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                   "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=body), timeout=30)
    except urllib.error.HTTPError as e:
        sys.exit(f"token refresh failed: HTTP {e.code} {json.loads(e.read() or b'{}').get('error', '')}")
    return json.load(r)["access_token"]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("captions")
    ap.add_argument("--privacy", default="public"); ap.add_argument("--publish-at"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    title, desc, tags = caption_parts(a.captions)
    status = {"privacyStatus": a.privacy, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}
    if a.publish_at: status.update(privacyStatus="private", publishAt=a.publish_at)
    meta = {"snippet": {"title": title, "description": desc, "tags": tags, "categoryId": "28"}, "status": status}
    if a.dry_run: print(json.dumps(meta, indent=1, ensure_ascii=False)); return
    tok = access_token(); size = os.path.getsize(a.video)
    req = urllib.request.Request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode(), method="POST", headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    loc = urllib.request.urlopen(req, timeout=60).headers["Location"]
    with open(a.video, "rb") as f:
        up = urllib.request.Request(loc, data=f.read(), method="PUT", headers={"Authorization": "Bearer " + tok, "Content-Type": "video/mp4"})
    try:
        res = json.load(urllib.request.urlopen(up, timeout=600))
    except urllib.error.HTTPError as e:
        sys.exit(f"upload failed: HTTP {e.code} {e.read()[:400].decode(errors='replace')}")
    print(json.dumps({"id": res["id"], "url": "https://www.youtube.com/shorts/" + res["id"], "privacy": res["status"]["privacyStatus"],
                      "uploadStatus": res["status"].get("uploadStatus")}))

if __name__ == "__main__": main()
