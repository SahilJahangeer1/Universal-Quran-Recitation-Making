import os, uuid, time, shutil, subprocess, threading, requests, math
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
WORK = Path(os.getenv("WORK_DIR", "/tmp/quran_vision"))
WORK.mkdir(parents=True, exist_ok=True)
JOBS = {}
LOCK = threading.Lock()
API = "https://api.alquran.cloud/v1"
MAX_VERSES = int(os.getenv("MAX_VERSES", "286"))

app = FastAPI(title="Quran Vision AI", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

class GenerateRequest(BaseModel):
    surah: int = Field(ge=1, le=114)
    start_ayah: int = Field(default=1, ge=1)
    end_ayah: Optional[int] = None
    title: Optional[str] = "Quran Recitation"
    background: str = "nature"

def get_json(url):
    r = requests.get(url, timeout=45, headers={"User-Agent":"QuranVisionAI/1.0"})
    r.raise_for_status()
    data = r.json()
    if data.get("code") != 200:
        raise RuntimeError(data.get("status", "Quran API error"))
    return data["data"]

@app.get("/", response_class=HTMLResponse)
def home():
    return (STATIC / "index.html").read_text(encoding="utf-8")

@app.get("/health")
def health():
    return {"status":"ok"}

@app.get("/api/surahs")
def surahs():
    try:
        data = get_json(f"{API}/surah")
        return [{"number":s["number"],"name":s["name"],"english":s["englishName"],"meaning":s["englishNameTranslation"],"ayahs":s["numberOfAyahs"]} for s in data]
    except Exception as e:
        raise HTTPException(502, f"Could not load Surah list: {e}")

def font(size):
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arial.ttf"
    ]
    for p in candidates:
        if Path(p).exists():
            try: return ImageFont.truetype(p, size)
            except: pass
    return ImageFont.load_default()

def make_landscape(path, w=1920, h=1080):
    im = Image.new("RGB",(w,h))
    px = im.load()
    for y in range(h):
        t=y/h
        col=(int(18+30*t), int(52+68*t), int(83+70*t))
        for x in range(w): px[x,y]=col
    d=ImageDraw.Draw(im)
    # distant mountain layers
    d.polygon([(0,650),(300,350),(610,650),(900,300),(1280,650),(1580,360),(1920,680),(1920,1080),(0,1080)], fill=(42,82,91))
    d.polygon([(0,760),(350,510),(700,800),(1100,470),(1510,790),(1800,540),(1920,690),(1920,1080),(0,1080)], fill=(29,75,67))
    d.polygon([(0,880),(450,700),(850,900),(1300,680),(1700,890),(1920,760),(1920,1080),(0,1080)], fill=(19,58,51))
    # river
    d.polygon([(790,1080),(1020,1080),(1140,790),(980,740),(870,900)], fill=(73,137,151))
    d.ellipse((1450,110,1600,260), fill=(242,218,165))
    im.save(path, quality=94)

def download_pexels_video(folder):
    key=os.getenv("PEXELS_API_KEY")
    if not key: return None
    try:
        r=requests.get("https://api.pexels.com/videos/search", params={"query":"cinematic nature mountains river landscape","per_page":8,"orientation":"landscape"}, headers={"Authorization":key}, timeout=30)
        r.raise_for_status()
        videos=r.json().get("videos",[])
        for v in videos:
            files=sorted(v.get("video_files",[]), key=lambda x:(x.get("width",0),x.get("height",0)), reverse=True)
            for f in files:
                if f.get("link") and f.get("width",0)>=1280:
                    p=folder/"nature.mp4"
                    rr=requests.get(f["link"],timeout=90); rr.raise_for_status(); p.write_bytes(rr.content)
                    return p
    except Exception:
        return None
    return None

def probe_duration(path):
    out=subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)], text=True)
    return max(0.1,float(out.strip()))

def render_job(job_id, req):
    folder=WORK/job_id
    folder.mkdir(parents=True,exist_ok=True)
    try:
        JOBS[job_id].update(status="working",progress=3,message="Fetching verified Quran text, translations and recitation…")
        editions="quran-uthmani,ur.jalandhry,en.sahih,ar.alafasy"
        surah_data=get_json(f"{API}/surah/{req.surah}/editions/{editions}")
        # AlQuran Cloud returns one edition object per requested edition.
        by_id={x.get("edition",{}).get("identifier"):x for x in surah_data}
        ar=by_id.get("quran-uthmani"); ur=by_id.get("ur.jalandhry"); en=by_id.get("en.sahih"); audio=by_id.get("ar.alafasy")
        if not all([ar,ur,en,audio]):
            raise RuntimeError("Required Quran editions were not returned. Check API availability.")
        total=len(ar["ayahs"])
        start=req.start_ayah
        end=req.end_ayah or total
        if start<1 or end>total or end<start: raise RuntimeError(f"Verse range must be 1–{total}.")
        count=end-start+1
        if count>MAX_VERSES: raise RuntimeError(f"This host is configured for at most {MAX_VERSES} verses per render. Choose a smaller range.")
        rows=[]
        for idx in range(start-1,end):
            rows.append({"number":idx+1,"arabic":ar["ayahs"][idx]["text"],"urdu":ur["ayahs"][idx]["text"],"english":en["ayahs"][idx]["text"],"audio":audio["ayahs"][idx].get("audio")})
        JOBS[job_id].update(progress=8,message=f"Downloading {count} recitation clips…")
        audio_files=[]; durations=[]
        for i,row in enumerate(rows):
            if not row["audio"]: raise RuntimeError(f"Audio URL missing for verse {row['number']}.")
            p=folder/f"ayah_{i:04d}.mp3"
            rr=requests.get(row["audio"],timeout=60); rr.raise_for_status(); p.write_bytes(rr.content)
            audio_files.append(p); durations.append(probe_duration(p))
            JOBS[job_id].update(progress=8+int(32*(i+1)/count),message=f"Downloading recitation: {i+1}/{count}")
        # Concatenate audio without re-encoding.
        concat=folder/"audio_list.txt"
        concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in audio_files),encoding="utf-8")
        full_audio=folder/"recitation.mp3"
        subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(full_audio)],check=True,capture_output=True)
        # ASS subtitles provide precise verse-boundary changes and multi-language lines.
        ass=folder/"verses.ass"
        def ts(sec):
            cs=int(round(sec*100)); h=cs//360000; m=(cs%360000)//6000; s=(cs%6000)//100
            return f"{h}:{m:02d}:{s:02d}.{cs%100:02d}"
        header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Arabic,Noto Naskh Arabic,52,&H00FFFFFF,&H000000FF,&H90000000,&H70000000,0,0,0,0,100,100,0,0,1,2,1,8,110,110,210,1
Style: Urdu,Noto Naskh Arabic,32,&H00F7E9C9,&H000000FF,&H90000000,&H70000000,0,0,0,0,100,100,0,0,1,2,1,2,140,140,105,1
Style: English,DejaVu Sans,26,&H00FFFFFF,&H000000FF,&H90000000,&H70000000,0,0,0,0,100,100,0,0,1,2,1,2,140,140,48,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events=[]; cursor=0
        for i,(row,dur) in enumerate(zip(rows,durations)):
            st=cursor; en_t=cursor+dur
            def esc(t): return str(t).replace("\\","\\\\").replace("{","\\{").replace("}","\\}")
            events.append(f"Dialogue: 0,{ts(st)},{ts(en_t)},Arabic,,0,0,0,,{esc(row['arabic'])}")
            events.append(f"Dialogue: 1,{ts(st)},{ts(en_t)},Urdu,,0,0,0,,{esc(row['urdu'])}")
            events.append(f"Dialogue: 2,{ts(st)},{ts(en_t)},English,,0,0,0,,{esc(row['english'])}")
            cursor=en_t
        ass.write_text(header+"\n".join(events)+"\n",encoding="utf-8")
        JOBS[job_id].update(progress=48,message="Preparing cinematic nature background…")
        bg=download_pexels_video(folder)
        if not bg:
            img=folder/"landscape.jpg"; make_landscape(img)
            bg=folder/"landscape.mp4"
            subprocess.run(["ffmpeg","-y","-loop","1","-i",str(img),"-t",str(cursor),"-vf","scale=1920:1080,zoompan=z='min(zoom+0.00012,1.08)':d=1:s=1920x1080:fps=30,format=yuv420p","-r","30","-an","-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p",str(bg)],check=True,capture_output=True)
        JOBS[job_id].update(progress=65,message="Compositing video and synchronized verse captions…")
        output=folder/"Quran_Vision_Surah_"+str(req.surah)+".mp4"
        # Scale/crop background to 16:9, loop if source shorter than audio.
        vf=f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,subtitles='{ass.as_posix().replace(':','\\\\:')}'"
        subprocess.run(["ffmpeg","-y","-stream_loop","-1","-i",str(bg),"-i",str(full_audio),"-t",str(cursor),"-vf",vf,"-r","30","-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",str(output)],check=True,capture_output=True)
        JOBS[job_id].update(status="done",progress=100,message="Your video is ready.",file=f"/api/download/{job_id}",filename=output.name)
    except Exception as e:
        JOBS[job_id].update(status="error",progress=0,message=str(e))

@app.post("/api/generate")
def generate(req: GenerateRequest, background: BackgroundTasks):
    jid=uuid.uuid4().hex
    JOBS[jid]={"status":"queued","progress":0,"message":"Queued…"}
    background.add_task(render_job,jid,req)
    return {"job_id":jid}

@app.get("/api/status/{job_id}")
def status(job_id:str):
    if job_id not in JOBS: raise HTTPException(404,"Job not found or expired.")
    return JOBS[job_id]

@app.get("/api/download/{job_id}")
def download(job_id:str):
    job=JOBS.get(job_id)
    if not job or job.get("status")!="done": raise HTTPException(404,"Video is not ready.")
    path=WORK/job_id/Path(job["filename"]).name
    if not path.exists(): raise HTTPException(410,"Video file has expired on the host. Generate it again.")
    return FileResponse(path,media_type="video/mp4",filename=path.name)
