from pathlib import Path
import requests

def send_telegram_video(token: str, chat_id: str, video: Path, caption: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendVideo"
    with video.open("rb") as handle:
        response = requests.post(
            url,
            data={"chat_id": chat_id, "caption": f"待审核视频：{caption}\n未自动发布。"},
            files={"video": (video.name, handle, "video/mp4")},
            timeout=180
        )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(payload.get("description", "Telegram API rejected upload"))
