# Free AI Video Factory

A phone-managed, GitHub Actions based video production starter. It creates three Chinese short-form videos per scheduled run, packages MP4 + cover + captions + copy, and can send drafts to Telegram for human review.

## What is automated
- Daily scheduled run (07:00 Japan time; GitHub Actions cron uses UTC).
- Three distinct evergreen topic cards selected from `config/topics.json`.
- Chinese narration using Edge TTS voices (no API key; requires internet and may change availability).
- Original SVG visual cards rendered to video with FFmpeg, gentle motion, and subtitles.
- Basic output checks and optional Telegram draft delivery.
- GitHub Actions artifact backup.

## Important limits
- This is a free-first workflow, not an unlimited free cloud server. GitHub Actions has usage limits and scheduled jobs can be delayed.
- Edge TTS is a no-key online service, not an offline model or guaranteed SLA.
- This starter does not claim unlimited AI image generation. It creates original graphic visuals and can use optional user-supplied licensed images in later extensions.
- Stock footage and AI image services may require accounts, keys, credits, or have licensing restrictions. No paid API is required by this starter.
- Videos are drafts only. There is no automatic public posting.

## Setup on Android
1. Open this repository in GitHub.
2. Go to **Settings → Secrets and variables → Actions**.
3. Add repository secrets:
   - `TELEGRAM_BOT_TOKEN` — your bot token
   - `TELEGRAM_CHAT_ID` — your private chat ID
   Never paste tokens into source files or chat.
4. Run **Actions → Daily video factory → Run workflow** once to test. The schedule runs daily at 22:00 UTC (07:00 Japan time).
5. Download the workflow artifact or review the Telegram drafts.

Telegram is optional. Without secrets, videos are still generated and saved as an artifact.

## Output
Each run creates:
- `output/video-01.mp4` … `video-03.mp4`
- matching PNG covers
- SRT captions
- Markdown title / description / tags / source note
- `manifest.json`

## Content and rights
The included topic cards are original explanatory scripts. If you add external images, music, or footage, record the source and license in the content package. Do not upload copyrighted material without permission.

## Local run
Install Python 3.11+, FFmpeg, and the requirements, then run:
```bash
pip install -r requirements.txt
python -m src.factory
```
