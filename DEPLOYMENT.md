# Online deployment quick guide

## Render (Docker)
1. Create a GitHub repository and upload the contents of this ZIP.
2. In Render, choose **New → Blueprint** and connect the repository. Render reads `render.yaml` and builds the included Dockerfile.
3. Add `PEXELS_API_KEY` in the service environment if you want real nature footage. Without it, the app uses its built-in animated landscape artwork.
4. Deploy and open the service URL.

## Other Docker hosts
Build and run:
```bash
docker build -t quran-vision-ai .
docker run --rm -p 8000:8000 -e PORT=8000 quran-vision-ai
```
Then open `http://localhost:8000`.

## Important hosting considerations
- Video rendering is CPU- and disk-intensive. Use a host with FFmpeg support and enough memory/CPU; very long Surahs may exceed small-instance limits.
- The app stores generated MP4 files temporarily on the server and provides a browser download link. Download each video promptly. Add persistent object storage before production use.
- Keep your Pexels API key private; enter it as a server environment variable, never in browser code.
- Public hosting may incur charges. Check the provider's current pricing before deploying.
