# Quran Vision AI

A deployable web application that creates 16:9 Quran recitation videos with:
- Mishary Rashid Alafasy recitation from AlQuran Cloud's `ar.alafasy` edition
- Quran text and Urdu/English translations from AlQuran Cloud
- Cinematic nature background (optional Pexels video API; otherwise a generated landscape animation)
- Arabic + Urdu + English verse cards
- MP4 export downloaded to the user's computer

## Run locally
Requirements: Python 3.10+, FFmpeg installed and available on PATH.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Open http://localhost:8000

## Deploy online
Deploy this repository to Render, Railway, Fly.io, or another Docker host.
- Build command (if not using Docker): `pip install -r requirements.txt && apt-get update && apt-get install -y ffmpeg fonts-noto-core`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Docker deployment is simplest: included `Dockerfile`.
- Optional environment variable `PEXELS_API_KEY` enables downloading a suitable nature video from Pexels. Without it, the app creates an original illustrated nature background.
- Set `MAX_VERSES` to limit work on small hosting plans (default 286).

## Important notes
1. This project fetches Quran text, translations and audio live from AlQuran Cloud. API availability and edition availability are external dependencies.
2. Confirm translations and audio rights/terms before public/commercial publishing. Recitation recordings may have usage restrictions; attribution does not automatically grant permission.
3. Verse timing is measured from each audio file's duration, so each verse card changes at verse boundaries. This is not phoneme-level tajweed highlighting.
4. The generated fallback landscape is an original illustration, not real footage. Add `PEXELS_API_KEY` for nature footage; check the provider's license and terms.
5. On a hosted service, temporary video files consume server disk and may be removed when the instance restarts or sleeps. Download the MP4 promptly. For production use, add object storage.
6. Do not edit or regenerate Quran text with generative AI. The app displays text returned by the configured Quran source.
