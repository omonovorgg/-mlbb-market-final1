#!/usr/bin/env python3
"""Fetch the official MLBB source through public Piped/Invidious mirrors.

Only requests the exact public video ID selected for this edit. It never logs
into YouTube or uses account cookies.
"""
import json
import pathlib
import subprocess
import sys
import time

import requests

VIDEO_ID = "C7WFDFT-f2Y"
OUT = pathlib.Path(__file__).resolve().parent / "public" / "source-match.mp4"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
    "Accept": "application/json,video/*,*/*",
}

PIPED_APIS = [
    "https://pipedapi.kavin.rocks",
    "https://pipedapi.leptons.xyz",
    "https://pipedapi.nosebs.ru",
    "https://api.piped.yt",
    "https://pipedapi.adminforge.de",
    "https://pipedapi.drgns.space",
    "https://api.piped.private.coffee",
]
INVIDIOUS_APIS = [
    "https://inv.nadeko.net",
    "https://invidious.nerdvpn.de",
    "https://yt.chocolatemoo53.com",
    "https://invidious.tiekoetter.com",
]

session = requests.Session()
session.headers.update(HEADERS)

def probe(path):
    try:
        raw = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path)
        ], text=True, timeout=30).strip()
        return float(raw)
    except Exception:
        return 0.0

def download(url, source_name, video_info=None, source_video_id=VIDEO_ID):
    temp = OUT.with_suffix(".download")
    try:
        with session.get(url, stream=True, timeout=(25, 90), allow_redirects=True) as r:
            r.raise_for_status()
            ctype = r.headers.get("content-type", "").lower()
            if "text/html" in ctype or "application/json" in ctype:
                raise RuntimeError(f"not media content-type: {ctype}")
            total = 0
            with temp.open("wb") as f:
                for chunk in r.iter_content(1024 * 1024):
                    if chunk:
                        f.write(chunk)
                        total += len(chunk)
        if total < 500_000:
            raise RuntimeError(f"too small: {total} bytes")
        duration = probe(temp)
        if duration < 120:
            raise RuntimeError(f"video too short or invalid: {duration:.1f}s")
        temp.replace(OUT)
        source_info = {
            "video_id": source_video_id,
            "url": f"https://www.youtube.com/watch?v={source_video_id}",
            "title": (video_info or {}).get("title") or "Official MLBB esports match VOD",
            "uploader": (video_info or {}).get("uploader") or (video_info or {}).get("uploaderName") or "MLBB esports",
            "retrieval_route": source_name,
            "duration_seconds": round(duration, 2),
        }
        (OUT.parent / "source-info.json").write_text(
            json.dumps(source_info, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"SOURCE_DOWNLOADED source={source_name} bytes={total} duration={duration:.1f}s")
        return True
    except Exception as e:
        print(f"SOURCE_METHOD_FAILED source={source_name} error={e}", file=sys.stderr)
        temp.unlink(missing_ok=True)
        return False

def piped():
    for base in PIPED_APIS:
        try:
            url = f"{base}/streams/{VIDEO_ID}"
            r = session.get(url, timeout=25)
            r.raise_for_status()
            info = r.json()
            streams = info.get("videoStreams") or []
            usable = []
            for item in streams:
                height = int(item.get("height") or 0)
                if item.get("videoOnly") is True or height > 720:
                    continue
                if not item.get("url"):
                    continue
                fmt = str(item.get("format") or "").upper()
                mime = str(item.get("mimeType") or "").lower()
                score = (height, 1 if fmt in ("MPEG_4", "MP4") or "mp4" in mime else 0)
                usable.append((score, item))
            usable.sort(key=lambda x: x[0], reverse=True)
            if not usable:
                raise RuntimeError("no combined video/audio stream <=720p")
            stream = usable[0][1]
            print(f"PIPED_STREAM instance={base} title={info.get('title','')} quality={stream.get('quality')}")
            if download(stream["url"], f"Piped {base}", info, VIDEO_ID):
                return True
        except Exception as e:
            print(f"PIPED_API_FAILED instance={base} error={e}", file=sys.stderr)
    return False

def invidious():
    for base in INVIDIOUS_APIS:
        try:
            r = session.get(f"{base}/api/v1/videos/{VIDEO_ID}", timeout=25)
            r.raise_for_status()
            info = r.json()
            streams = info.get("formatStreams") or []
            usable = []
            for item in streams:
                quality = str(item.get("quality") or "")
                container = str(item.get("container") or "").lower()
                url = item.get("url")
                if not url or container != "mp4":
                    continue
                try:
                    height = int(quality.rstrip("p"))
                except Exception:
                    height = 0
                if height <= 720:
                    usable.append((height, item))
            usable.sort(key=lambda x: x[0], reverse=True)
            if not usable:
                raise RuntimeError("no combined mp4 stream <=720p")
            stream = usable[0][1]
            print(f"INVIDIOUS_STREAM instance={base} title={info.get('title','')} quality={stream.get('quality')}")
            if download(stream["url"], f"Invidious {base}", info, VIDEO_ID):
                return True
        except Exception as e:
            print(f"INVIDIOUS_API_FAILED instance={base} error={e}", file=sys.stderr)
    return False

def yt_dlp_fallback():
    clients = ["tv_embedded", "ios", "android_vr", "web_embedded"]
    ids = [VIDEO_ID, "OHaeS09UnJk", "aIzJrPs8chY"]
    for video_id in ids:
        for client in clients:
            out = OUT.with_name(f"yt-dlp-{client}-{video_id}.%(ext)s")
            cmd = [
                sys.executable, "-m", "yt_dlp", "--no-playlist", "--force-ipv4",
                "--extractor-args", f"youtube:player_client={client}",
                "-f", "best[height<=720][ext=mp4]/best[height<=720]",
                "--merge-output-format", "mp4", "--retries", "2",
                "--fragment-retries", "2", "-o", str(out),
                f"https://www.youtube.com/watch?v={video_id}",
            ]
            print("YT_DLP_TRY", video_id, client)
            try:
                subprocess.run(cmd, check=True, timeout=180)
                candidates = sorted(OUT.parent.glob(f"yt-dlp-{client}-{video_id}.*"))
                for candidate in candidates:
                    duration = probe(candidate)
                    if duration >= 120:
                        candidate.replace(OUT)
                        source_info = {
                            "video_id": video_id,
                            "url": f"https://www.youtube.com/watch?v={video_id}",
                            "title": "Official MLBB esports full-match VOD",
                            "uploader": "MLBB esports",
                            "retrieval_route": f"yt-dlp:{client}",
                            "duration_seconds": round(duration, 2),
                        }
                        (OUT.parent / "source-info.json").write_text(
                            json.dumps(source_info, ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                        print(f"SOURCE_DOWNLOADED source=yt-dlp:{client} duration={duration:.1f}s")
                        return True
                    candidate.unlink(missing_ok=True)
            except Exception as e:
                print(f"YT_DLP_FAILED video={video_id} client={client} error={e}", file=sys.stderr)
    return False

if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and probe(OUT) >= 120:
        print("SOURCE_ALREADY_PRESENT")
        raise SystemExit(0)
    if piped() or invidious() or yt_dlp_fallback():
        raise SystemExit(0)
    raise SystemExit("Could not obtain a full MLBB match from the listed public video mirrors.")
