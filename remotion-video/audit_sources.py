#!/usr/bin/env python3
import json, pathlib, subprocess
from PIL import Image, ImageDraw, ImageFont

root = pathlib.Path("remotion-video/public")
report = json.loads((root/"source-info.json").read_text(encoding="utf-8"))
items = report["sources"]
W,H = 960, 420
sheet = Image.new("RGB",(W*2,H*4),(5,10,22))
draw=ImageDraw.Draw(sheet)
try:
    font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",18)
except Exception:
    font=ImageFont.load_default()
rows=[]
for i,item in enumerate(items):
    p=root/item["local_file"]
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(p)],text=True))
    vs=next(s for s in probe["streams"] if s["codec_type"]=="video")
    w,h=int(vs["width"]),int(vs["height"])
    dur=float(probe["format"]["duration"])
    t=min(max(dur*0.35,1),dur-1)
    frame=root/f"_source-audit-{i+1}.jpg"
    subprocess.run(["ffmpeg","-y","-hide_banner","-loglevel","error","-ss",str(t),"-i",str(p),"-frames:v","1","-vf","scale=880:330:force_original_aspect_ratio=decrease,pad=880:330:(ow-iw)/2:(oh-ih)/2:color=black",str(frame)],check=True)
    im=Image.open(frame).convert("RGB")
    x=(i%2)*W; y=(i//2)*H
    sheet.paste(im,(x+40,y+12))
    label=f"{item['creator']} | {w}x{h} | {dur:.1f}s"
    draw.rectangle((x+20,y+350,x+940,y+407),fill=(5,10,22))
    draw.text((x+34,y+365),label,font=font,fill=(80,225,255))
    rows.append({"creator":item["creator"],"url":item["url"],"local_file":item["local_file"],"width":w,"height":h,"duration":dur,"sample_time":t})
sheet.save(root/"all-source-catalog.jpg",quality=90)
(root/"all-source-catalog.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(rows,ensure_ascii=False,indent=2))
