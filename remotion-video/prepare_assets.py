#!/usr/bin/env python3
import json, math, pathlib, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
PUBLIC.mkdir(parents=True, exist_ok=True)
SOURCE = PUBLIC / "source-match.mp4"
DURATIONS = [5, 10, 13, 10, 24, 10, 6]
FRACTIONS = [0.14, 0.23, 0.34, 0.46, 0.59, 0.73, 0.86]

def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode:
        raise RuntimeError("Command failed:\n" + " ".join(map(str, cmd)) + "\n" + p.stderr[-4000:])

def get_duration(path):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ], text=True).strip()
    return float(raw)

if not SOURCE.exists():
    candidates = sorted(PUBLIC.glob("source-match.*"))
    if not candidates:
        raise FileNotFoundError("Official MLBB match video did not download.")
    SOURCE = candidates[0]

source_duration = get_duration(SOURCE)
if source_duration < 120:
    raise RuntimeError(f"Source video is unexpectedly short: {source_duration:.1f}s")

for i, (clip_duration, fraction) in enumerate(zip(DURATIONS, FRACTIONS), start=1):
    start = min(source_duration - clip_duration - 1, max(0, source_duration * fraction))
    out = PUBLIC / f"scene-{i:02d}.mp4"
    run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(SOURCE), "-ss", f"{start:.3f}", "-t", str(clip_duration),
        "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1",
        "-r", "30", "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "23", "-pix_fmt", "yuv420p", str(out)
    ])
    actual = get_duration(out)
    if actual < clip_duration - 0.15:
        raise RuntimeError(f"Scene {i} clip too short: {actual:.2f}s, expected {clip_duration}s")
    print(f"CLIP_OK scene={i} start={start:.1f}s duration={actual:.2f}s")

# Original low-level electronic bed plus transition sweeps and opening heartbeat.
sr = 44100
duration = 78.0
n = int(sr * duration)
t = np.arange(n, dtype=np.float32) / sr
lfo = 0.5 + 0.5 * np.sin(2 * np.pi * 0.075 * t)
pad = (
    0.11 * np.sin(2 * np.pi * 55.0 * t) +
    0.065 * np.sin(2 * np.pi * 82.41 * t) +
    0.045 * np.sin(2 * np.pi * 110.0 * t) +
    0.025 * np.sin(2 * np.pi * 164.81 * t)
) * (0.68 + 0.32 * lfo)
audio = pad.astype(np.float32)

# Soft heartbeat in the opening hook.
for start in [0.35, 0.70, 1.65, 2.00, 3.10, 3.45, 4.35, 4.70]:
    length = int(0.20 * sr)
    ix = np.arange(length, dtype=np.float32)
    env = np.exp(-ix / (0.055 * sr))
    thump = 0.22 * np.sin(2 * np.pi * (68 - 26 * ix / length) * ix / sr) * env
    a = int(start * sr)
    audio[a:a+length] += thump[:max(0, min(length, n-a))]

# Original airy transition sweeps at chapter changes.
for start in [5, 15, 28, 38, 62, 72]:
    length = int(0.72 * sr)
    ix = np.arange(length, dtype=np.float32)
    x = ix / sr
    freq = 720 - 560 * (x / 0.72)
    phase = 2 * np.pi * np.cumsum(freq) / sr
    env = np.sin(np.pi * np.clip(x / 0.72, 0, 1)) ** 1.4
    sweep = 0.13 * np.sin(phase) * env
    a = int(start * sr)
    audio[a:a+length] += sweep[:max(0, min(length, n-a))]

audio = np.tanh(audio * 1.45)
stereo = np.column_stack([audio, audio * 0.985])
pcm = (stereo * 32767).astype("<i2")
with wave.open(str(PUBLIC / "music.wav"), "wb") as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(sr)
    wf.writeframes(pcm.tobytes())

# Contact sheet for audit: representative frame from each extracted source clip.
thumbs = []
for i, d in enumerate(DURATIONS, start=1):
    clip = PUBLIC / f"scene-{i:02d}.mp4"
    frame = PUBLIC / f"thumb-{i:02d}.jpg"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1",
         "-i", str(clip), "-frames:v", "1", "-vf", "scale=480:270", str(frame)])
    from PIL import Image
    img = Image.open(frame).convert("RGB")
    thumbs.append(img)

sheet = Image.new("RGB", (480 * 2, 300 * 4), (5, 10, 23))
draw = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
except Exception:
    font = ImageFont.load_default()
for i, img in enumerate(thumbs):
    x = (i % 2) * 480
    y = (i // 2) * 300
    sheet.paste(img, (x, y))
    draw.rectangle((x, y+270, x+480, y+300), fill=(5, 10, 23))
    draw.text((x+14, y+276), f"SCENE {i+1}  |  {DURATIONS[i]}s", font=font, fill=(70, 225, 255))
sheet.save(PUBLIC / "source-contact-sheet.jpg", quality=90)

source_info_path = PUBLIC / "source-info.json"
source_info = json.loads(source_info_path.read_text(encoding="utf-8")) if source_info_path.exists() else {
    "video_id": "C7WFDFT-f2Y",
    "url": "https://www.youtube.com/watch?v=C7WFDFT-f2Y",
    "title": "Mobile Legends: Bang Bang Official — Aspirants Unite",
    "uploader": "Mobile Legends: Bang Bang Official",
}

metadata = {
    "source": source_info.get("title") or "Official MLBB esports match VOD",
    "source_channel": source_info.get("uploader") or "MLBB esports",
    "source_url": source_info.get("url") or "https://www.youtube.com/watch?v=C7WFDFT-f2Y",
    "retrieval_route": source_info.get("retrieval_route", "manual"),
    "source_video_id": source_info.get("video_id", "C7WFDFT-f2Y"),
    "source_duration_seconds": round(source_duration, 2),
    "scene_durations_seconds": DURATIONS,
    "scene_source_fractions": FRACTIONS,
    "video": {"width": 2160, "height": 3840, "fps": 30, "duration_seconds": 78},
    "audio": {"voice": "uz-UZ-SardorNeural", "music": "original synthesized ambience"}
}
(PUBLIC / "asset-report.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
print("ASSETS_READY", json.dumps(metadata, ensure_ascii=False))
