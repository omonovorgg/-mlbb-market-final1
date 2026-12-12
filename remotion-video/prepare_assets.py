#!/usr/bin/env python3
import json, pathlib, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
CLIPS = PUBLIC / "creator-clips"
DURATIONS = [5, 10, 13, 10, 24, 10, 6]
FPS = 30

def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode:
        raise RuntimeError("Command failed:\n" + " ".join(map(str, cmd)) + "\n" + p.stderr[-4000:])

def probe(path):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)
    ], text=True)
    data = json.loads(raw)
    video = next((s for s in data["streams"] if s.get("codec_type") == "video"), None)
    if not video:
        raise RuntimeError(f"No video stream in {path}")
    return {
        "duration": float(data["format"]["duration"]),
        "width": int(video["width"]),
        "height": int(video["height"]),
    }

source_report_path = PUBLIC / "source-info.json"
if not source_report_path.exists():
    raise FileNotFoundError("TikWM source report missing.")
source_report = json.loads(source_report_path.read_text(encoding="utf-8"))
sources = []
for item in source_report.get("sources", []):
    path = PUBLIC / item["local_file"]
    if path.exists():
        meta = probe(path)
        if meta["duration"] >= 5:
            sources.append({**item, **meta, "path": path})

if len(sources) < 4:
    raise RuntimeError(f"Need 4 or more usable real gameplay clips; found {len(sources)}.")

# Scene-to-source priorities. Tip scene is deliberately cut as a short montage.
# Use only verified landscape gameplay sources:
# index 1 = @aldi.starlla.12 (1920x1080 gameplay)
# index 4 = @tatsuyamlbb (1280x720 gameplay)
# index 7 = @mlbbttofficial (1920x1080 gameplay tutorial with small overlay)
scene_orders = [
    [1],  # hook: clean landscape gameplay, after the creator intro
    [4],  # death/economy comparison
    [1],  # safe farming
    [4],  # item/economy difference
    [1],  # five advice cards: uninterrupted landscape gameplay
    [4],  # comeback team fight
    [4],  # final CTA gameplay
]
cursors = {i: 0.0 for i in range(len(sources))}
cursors[1] = 20.0  # Skip @aldi's black/chat intro; begin at real match gameplay
used_sources = {i: [] for i in range(len(DURATIONS))}

def make_segment(source, source_index, scene_index, segment_index, start, seconds):
    meta = source
    inp = meta["path"]
    out = PUBLIC / f"_scene{scene_index+1:02d}_part{segment_index+1:02d}.mp4"
    if meta["width"] > meta["height"] * 1.15:
        vf = "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1,fps=30"
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}",
             "-i", str(inp), "-t", f"{seconds:.3f}", "-vf", vf, "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
             "-pix_fmt", "yuv420p", str(out)])
    else:
        fc = (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1280:720:force_original_aspect_ratio=increase,"
            "crop=1280:720,boxblur=24:10,eq=brightness=-0.34:saturation=0.72[bg2];"
            "[fg]scale=720:720:force_original_aspect_ratio=decrease[fg2];"
            "[bg2][fg2]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30[out]"
        )
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}",
             "-i", str(inp), "-t", f"{seconds:.3f}", "-filter_complex", fc,
             "-map", "[out]", "-an", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "22", "-pix_fmt", "yuv420p", str(out)])
    return out

for scene_index, target in enumerate(DURATIONS):
    order = scene_orders[scene_index]
    if not order:
        order = list(range(len(sources)))
    parts = []
    remaining = float(target)
    segment_index = 0
    order_index = 0
    # Scene 5 rotates through short excerpts so the advice cards have changing gameplay.
    max_part = 4.8 if scene_index == 4 else float(target)
    attempts = 0
    while remaining > 0.05 and attempts < 80:
        source_index = order[order_index % len(order)] % len(sources)
        order_index += 1
        attempts += 1
        src = sources[source_index]
        duration = src["duration"]
        start = cursors.get(source_index, 0.0)
        if duration - start < 1.5:
            start = 0.0
        available = duration - start - 0.12
        if available < 1.0:
            start = 0.0
            available = duration - 0.12
        take = min(remaining, max_part, available)
        if take < 0.8:
            continue
        out = make_segment(src, source_index, scene_index, segment_index, start, take)
        parts.append(out)
        used_sources[scene_index].append(src["creator"])
        cursors[source_index] = start + take + 0.25
        remaining -= take
        segment_index += 1

    if remaining > 0.05 or not parts:
        raise RuntimeError(f"Could not fill scene {scene_index+1}; {remaining:.2f}s missing.")
    concat_file = PUBLIC / f"_scene{scene_index+1:02d}_concat.txt"
    concat_file.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    out = PUBLIC / f"scene-{scene_index+1:02d}.mp4"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "concat", "-safe", "0", "-i", str(concat_file),
         "-t", str(target), "-an", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)])
    actual = probe(out)["duration"]
    if actual < target - 0.15:
        raise RuntimeError(f"Scene {scene_index+1} short: {actual:.2f}s, expected {target}s")
    print(f"CLIP_OK scene={scene_index+1} duration={actual:.2f}s sources={','.join(sorted(set(used_sources[scene_index])))}")
    for p in parts:
        p.unlink(missing_ok=True)
    concat_file.unlink(missing_ok=True)

# Original electronic ambient bed, heartbeat and chapter transition sweeps.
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

for start in [0.35, 0.70, 1.65, 2.00, 3.10, 3.45, 4.35, 4.70]:
    length = int(0.20 * sr)
    ix = np.arange(length, dtype=np.float32)
    env = np.exp(-ix / (0.055 * sr))
    thump = 0.22 * np.sin(2 * np.pi * (68 - 26 * ix / length) * ix / sr) * env
    a = int(start * sr)
    audio[a:a+length] += thump[:max(0, min(length, n-a))]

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

# Scene contact sheet for quality audit.
thumbs = []
for i in range(1, 8):
    clip = PUBLIC / f"scene-{i:02d}.mp4"
    frame = PUBLIC / f"thumb-{i:02d}.jpg"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1",
         "-i", str(clip), "-frames:v", "1", "-vf", "scale=480:270", str(frame)])
    thumbs.append(Image.open(frame).convert("RGB"))

sheet = Image.new("RGB", (960, 1200), (5, 10, 23))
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

source_credits = [
    {
        "creator": s["creator"],
        "title": s.get("title", ""),
        "url": s["url"],
        "duration_seconds": s.get("duration_seconds"),
    }
    for s in sources
]
used_creator_set = {name for names in used_sources.values() for name in names}
with (PUBLIC / "attribution.txt").open("w", encoding="utf-8") as f:
    f.write("GAMEPLAY MANBALARI / VIDEO CREDITS\n")
    for item in source_credits:
        if item["creator"] in used_creator_set:
            f.write(f"{item['creator']} — {item.get('title','')} — {item['url']}\n")

metadata = {
    "sources": source_credits,
    "used_creators": sorted(used_creator_set),
    "scene_durations_seconds": DURATIONS,
    "scene_source_creators": {str(i+1): sorted(set(names)) for i, names in used_sources.items()},
    "video": {"width": 2160, "height": 3840, "fps": 30, "duration_seconds": 78},
    "audio": {"voice": "uz-UZ-SardorNeural", "original_music": True, "source_audio_muted": True},
    "note": "Creator-generated source video excerpts; attribution included. Permission for reuse is not verified.",
}
(PUBLIC / "asset-report.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
print("ASSETS_READY", json.dumps(metadata, ensure_ascii=False))
