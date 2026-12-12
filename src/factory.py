from __future__ import annotations

import asyncio
import json
import os
import random
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import edge_tts
import cairosvg
from PIL import Image
from .quality import validate_video
from .delivery import send_telegram_video

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
WIDTH, HEIGHT = 1080, 1920
VOICE_MAP = {
    "female": "zh-CN-XiaoxiaoNeural",
    "male": "zh-CN-YunxiNeural",
}

def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def choose_topics() -> list[dict]:
    data = json.loads((ROOT / "config/topics.json").read_text(encoding="utf-8"))
    topics = data["topics"]
    if len(topics) < 3:
        raise RuntimeError("Topic library must contain at least three topics.")
    # Stable daily rotation: avoids sending the same three topics every day.
    day = datetime.now(timezone.utc).date().toordinal()
    start = day % len(topics)
    ordered = topics[start:] + topics[:start]
    return ordered[:3]

def svg_lines(text: str, limit: int, x: int, y: int, size: int, color: str, weight: str = "normal") -> str:
    import html
    clean = html.escape(text)
    lines = []
    while clean:
        lines.append(clean[:limit])
        clean = clean[limit:]
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" font-family="Noto Sans CJK SC, sans-serif">' + "".join(
        f'<tspan x="{x}" dy="{0 if i == 0 else size * 1.35}">{line}</tspan>' for i, line in enumerate(lines[:4])
    ) + '</text>'

def make_svg(topic: dict, index: int) -> str:
    import html
    category = html.escape(topic["category"])
    title = svg_lines(topic["title"], 13, 78, 430, 66, "#ffffff", "bold")
    hook = svg_lines(topic["hook"], 19, 125, 690, 38, "#e5e7eb")
    takeaway = svg_lines(topic["takeaway"], 25, 125, 1530, 34, "#ffffff")
    palettes = [
        ("#101827", "#2563eb", "#38bdf8"),
        ("#21152f", "#9333ea", "#f0abfc"),
        ("#14251f", "#0f766e", "#6ee7b7"),
    ]
    bg, accent, glow = palettes[index % len(palettes)]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 1080 1920">
    <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{bg}"/><stop offset="1" stop-color="{accent}"/></linearGradient><radialGradient id="r"><stop stop-color="{glow}" stop-opacity=".45"/><stop offset="1" stop-color="{glow}" stop-opacity="0"/></radialGradient></defs>
    <rect width="1080" height="1920" fill="url(#g)"/><circle cx="850" cy="420" r="520" fill="url(#r)"/><circle cx="130" cy="1550" r="600" fill="url(#r)"/>
    <rect x="76" y="130" width="300" height="66" rx="33" fill="{glow}" opacity=".2"/><text x="110" y="175" fill="#ffffff" font-size="34" font-family="Noto Sans CJK SC, sans-serif">{category}</text>
    {title}
    <rect x="78" y="610" width="12" height="340" rx="6" fill="{glow}"/>
    {hook}
    <rect x="78" y="1320" width="924" height="330" rx="36" fill="#000000" opacity=".28"/>
    <text x="125" y="1425" fill="{glow}" font-size="36" font-weight="bold" font-family="Noto Sans CJK SC, sans-serif">记住这一点</text>
    {takeaway}
    <text x="78" y="1810" fill="#d1d5db" font-size="28" font-family="sans-serif">FREE AI VIDEO FACTORY  ·  DRAFT</text>
    </svg>"""

async def make_voice(text: str, voice: str, path: Path) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(path))

def write_srt(script: str, path: Path) -> None:
    # Readable phrase-sized captions; approximate timing is refined to total audio length.
    phrases = [p.strip() for p in script.replace("。", "。|").replace("！", "！|").replace("？", "？|").split("|") if p.strip()]
    # Keep captions short enough for a phone screen.
    chunks = []
    for phrase in phrases:
        while len(phrase) > 22:
            chunks.append(phrase[:22])
            phrase = phrase[22:]
        if phrase:
            chunks.append(phrase)
    # Initial timing is replaced after probing audio duration.
    path.write_text("\n".join(f"{i+1}\n00:00:{i*4:02d},000 --> 00:00:{i*4+4:02d},000\n{line}\n" for i, line in enumerate(chunks)), encoding="utf-8")

def probe_duration(path: Path) -> float:
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)], check=True, capture_output=True, text=True)
    return float(result.stdout.strip())

def timed_srt(script: str, duration: float, path: Path) -> None:
    phrases = [p.strip() for p in script.replace("。", "。|").replace("！", "！|").replace("？", "？|").split("|") if p.strip()]
    chunks = []
    for phrase in phrases:
        while len(phrase) > 22:
            chunks.append(phrase[:22]); phrase = phrase[22:]
        if phrase: chunks.append(phrase)
    if not chunks: chunks = [script]
    weights = [max(1, len(x)) for x in chunks]
    total = sum(weights)
    cursor = 0.0
    lines = []
    def stamp(seconds: float) -> str:
        ms = int(seconds * 1000)
        h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    for i, (chunk, weight) in enumerate(zip(chunks, weights), 1):
        end = duration if i == len(chunks) else cursor + duration * weight / total
        lines += [str(i), f"{stamp(cursor)} --> {stamp(end)}", chunk, ""]
        cursor = end
    path.write_text("\n".join(lines), encoding="utf-8")

async def build_one(topic: dict, index: int) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    stem = f"video-{index+1:02d}"
    svg_path, cover, audio, srt, video = [OUT / f"{stem}.{ext}" for ext in ("svg", "png", "mp3", "srt", "mp4")]
    svg_path.write_text(make_svg(topic, index), encoding="utf-8")
    cairosvg.svg2png(url=str(svg_path), write_to=str(cover), output_width=WIDTH, output_height=HEIGHT)
    voice_key = topic.get("voice", "female")
    voice = VOICE_MAP[voice_key if voice_key in VOICE_MAP else "female"]
    await make_voice(topic["script"], voice, audio)
    duration = probe_duration(audio)
    timed_srt(topic["script"], duration, srt)
    # A slow zoom creates subtle motion while keeping the layout legible.
    subtitle_filter = f"subtitles={srt.as_posix()}:force_style='FontName=Noto Sans CJK SC,FontSize=10,Outline=1,Shadow=0,Alignment=2,MarginV=110'"
    run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(cover), "-i", str(audio),
        "-vf", f"scale=1200:2134,zoompan=z='min(zoom+0.0005,1.08)':d=1:s=1080x1920:fps=25,{subtitle_filter},format=yuv420p",
        "-t", f"{duration:.2f}", "-r", "25", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "27", "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", str(video)
    ])
    ok, reason = validate_video(video)
    if not ok:
        raise RuntimeError(f"{video.name} failed quality check: {reason}")
    caption = OUT / f"{stem}-post.md"
    caption.write_text(
        f"# {topic['title']}\n\n{topic['hook']}\n\n{topic['takeaway']}\n\n"
        f"#{topic['category'].replace(' ', '')} #知识分享 #实用知识\n\n"
        "素材说明：本视频使用项目原创图形画面与合成旁白；无外部影视片段。\n"
        "状态：待人工审核，未自动发布。\n", encoding="utf-8"
    )
    return {"id": topic["id"], "title": topic["title"], "video": video.name, "cover": cover.name,
            "captions": srt.name, "post_copy": caption.name, "duration_seconds": round(duration, 1),
            "voice": voice, "status": "quality_checked"}

async def main() -> None:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise RuntimeError("FFmpeg and ffprobe are required.")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    results = []
    for index, topic in enumerate(choose_topics()):
        results.append(await build_one(topic, index))
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "drafts_only": True, "videos": results}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if token and chat_id:
        for item in results:
            try:
                send_telegram_video(token, chat_id, OUT / item["video"], item["title"])
            except Exception as exc:
                print(f"Telegram delivery failed for {item['video']}: {exc}", file=sys.stderr)
    else:
        print("Telegram secrets not configured; videos remain available as workflow artifact.")
    print(f"Created {len(results)} draft videos.")

if __name__ == "__main__":
    asyncio.run(main())
