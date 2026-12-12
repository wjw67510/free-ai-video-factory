from pathlib import Path
import subprocess

def validate_video(path: Path) -> tuple[bool, str]:
    if not path.exists() or path.stat().st_size < 50_000:
        return False, "missing or suspiciously small output"
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True
    )
    if probe.returncode != 0:
        return False, "ffprobe could not read file"
    streams = set(probe.stdout.splitlines())
    if "video" not in streams or "audio" not in streams:
        return False, "video or audio stream missing"
    duration = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True
    )
    try:
        seconds = float(duration.stdout.strip())
    except (ValueError, TypeError):
        return False, "duration unavailable"
    if seconds < 15 or seconds > 240:
        return False, f"duration outside expected range: {seconds:.1f}s"
    return True, "ok"
