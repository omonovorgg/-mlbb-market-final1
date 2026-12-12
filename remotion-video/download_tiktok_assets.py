#!/usr/bin/env python3
"""Download public MLBB gameplay clips through TikWM's no-login public resolver.

Each creator/video is recorded for attribution. Original TikTok audio is omitted
later; only the captured gameplay picture is used in the edit.
"""
import json
import pathlib
import re
import subprocess
import sys
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
OUT = PUBLIC / "creator-clips"
OUT.mkdir(parents=True, exist_ok=True)

SOURCES = [
    {
        "creator": "@zaiba5186",
        "video_id": "7716562711211035926",
        "url": "https://www.tiktok.com/@zaiba5186/video/7716562711211035926",
        "purpose": "ranked gameplay and team fights",
    },
    {
        "creator": "@aldi.starlla.12",
        "video_id": "7716124263211732230",
        "url": "https://www.tiktok.com/@aldi.starlla.12/video/7716124263211732230",
        "purpose": "turret push and team rotation",
    },
    {
        "creator": "@gangga.tede",
        "video_id": "7715040765277228308",
        "url": "https://www.tiktok.com/@gangga.tede/video/7715040765277228308",
        "purpose": "MPL ID S18 final team fight",
    },
    {
        "creator": "@tpaing30",
        "video_id": "7717234071310454023",
        "url": "https://www.tiktok.com/@tpaing30/video/7717234071310454023",
        "purpose": "MCT SEA 2026 game footage",
    },
    {
        "creator": "@tatsuyamlbb",
        "video_id": "7689767669855259905",
        "url": "https://www.tiktok.com/@tatsuyamlbb/video/7689767669855259905",
        "purpose": "ranked hero highlights",
    },
    {
        "creator": "@pharologymontage",
        "video_id": "7716176169434959105",
        "url": "https://www.tiktok.com/@pharologymontage/video/7716176169434959105",
        "purpose": "MLBB highlight montage",
    },
    {
        "creator": "@tpaing30",
        "video_id": "7717234071310454023",
        "url": "https://www.tiktok.com/@tpaing30/video/7717234071310454023",
        "purpose": "MCT SEA game footage (alternate crop)",
    },
    {
        "creator": "@belajarmlbb07",
        "video_id": "7706951489276808469",
        "url": "https://www.tiktok.com/@belajarmlbb07/video/7706951489276808469",
        "purpose": "hero-versus-tank gameplay clip",
    },
    {
        "creator": "@mlbbttofficial",
        "video_id": "7650445441280118033",
        "url": "https://www.tiktok.com/@mlbbttofficial/video/7650445441280118033",
        "purpose": "official MLBB hero gameplay guide",
    },
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
    "Referer": "https://www.tikwm.com/",
}
session = requests.Session()
session.headers.update(HEADERS)

def duration_of(path):
    try:
        raw = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path)
        ], text=True, timeout=25).strip()
        return float(raw)
    except Exception:
        return 0.0

def absolute(url):
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return "https://www.tikwm.com" + url
    return url

def download_one(source):
    video_id = source["video_id"]
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", source["creator"].lstrip("@"))
    dest = OUT / f"{safe}-{video_id}.mp4"
    if dest.exists() and duration_of(dest) > 5:
        source["local_file"] = str(dest.relative_to(PUBLIC))
        source["duration_seconds"] = round(duration_of(dest), 2)
        return True
    try:
        response = session.post(
            "https://www.tikwm.com/api/",
            data={"url": source["url"], "count": 12, "cursor": 0, "web": 1, "hd": 1},
            timeout=40,
        )
        response.raise_for_status()
        result = response.json()
        if result.get("code") != 0 or not result.get("data"):
            raise RuntimeError(f"TikWM API response: {result}")
        data = result["data"]
        video_url = data.get("hdplay") or data.get("play") or data.get("wmplay")
        if not video_url:
            raise RuntimeError("No playable video URL in TikWM response")
        video_url = absolute(video_url)
        tmp = dest.with_suffix(".download")
        with session.get(video_url, stream=True, timeout=(30, 90)) as stream:
            stream.raise_for_status()
            total = 0
            with tmp.open("wb") as f:
                for chunk in stream.iter_content(1024 * 1024):
                    if chunk:
                        f.write(chunk)
                        total += len(chunk)
        duration = duration_of(tmp)
        if total < 250_000 or duration < 5:
            raise RuntimeError(f"Invalid media: {total} bytes, {duration:.1f}s")
        tmp.replace(dest)
        source.update({
            "title": data.get("title", ""),
            "creator": "@" + (data.get("author", {}).get("unique_id") or safe),
            "duration_seconds": round(duration, 2),
            "local_file": str(dest.relative_to(PUBLIC)),
            "resolution": data.get("origin_cover", ""),
            "download_method": "TikWM HD",
        })
        print(f"TIKTOK_CLIP_OK creator={source['creator']} id={video_id} duration={duration:.1f}s bytes={total}")
        return True
    except Exception as exc:
        print(f"TIKTOK_CLIP_FAILED creator={source['creator']} id={video_id} error={exc}", file=sys.stderr)
        dest.with_suffix(".download").unlink(missing_ok=True)
        return False

if __name__ == "__main__":
    successful = []
    seen = set()
    for source in SOURCES:
        if source["video_id"] in seen:
            continue
        seen.add(source["video_id"])
        if download_one(source):
            successful.append(source)
        time.sleep(0.4)

    if len(successful) < 4:
        raise SystemExit(f"Only {len(successful)} usable gameplay clips downloaded; need at least 4.")

    report = {
        "collection": "MLBB gameplay clips retrieved through TikWM",
        "audio_used": False,
        "sources": successful,
    }
    (PUBLIC / "source-info.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (PUBLIC / "attribution.txt").open("w", encoding="utf-8") as f:
        f.write("GAMEPLAY MANBALARI / SOURCE CREDITS\n")
        for source in successful:
            f.write(f"{source['creator']} — {source.get('title','')} — {source['url']}\n")
    print("TIKTOK_SOURCES_READY", json.dumps([
        {k: s.get(k) for k in ("creator", "video_id", "duration_seconds", "local_file")}
        for s in successful
    ], ensure_ascii=False))
