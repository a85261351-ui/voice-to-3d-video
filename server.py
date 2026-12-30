import os, sys, uuid, json, subprocess, threading, re
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse

ROOT=Path(__file__).parent
JOBS=Path(os.getenv("JOBS_DIR","/app/jobs")); JOBS.mkdir(parents=True,exist_ok=True)
app=FastAPI(title="Voice to 3D Story Video")
STATE={}
MODEL=os.getenv("WHISPER_MODEL","small")

HTML=r"""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Voice to Cartoon Video</title><style>
body{font-family:system-ui;background:#101827;color:#fff;max-width:720px;margin:8vh auto;padding:24px}
main{background:#1c2a40;padding:28px;border-radius:22px}h1{font-size:30px}
input,button{font:inherit;margin-top:18px}button{background:#ffb52e;border:0;border-radius:12px;padding:12px 22px;font-weight:700}
small{color:#b8c6d9}#status{margin-top:20px;white-space:pre-wrap}a{color:#ffd16b}
</style></head><body><main><h1>🎬 Voice → Cartoon Video</h1>
<p>अपना voice-over audio upload करें। बाकी काम अपने-आप होगा।</p>
<form id="f"><input type="file" name="audio" accept="audio/*" required><br><button>वीडियो बनाएं</button></form>
<div id="status"></div><script>
const f=document.querySelector('#f'),s=document.querySelector('#status');
f.onsubmit=async e=>{e.preventDefault();s.textContent='Upload हो रहा है…';let r=await fetch('/api/jobs',{method:'POST',body:new FormData(f)});let j=await r.json();if(!r.ok){s.textContent=j.detail||'Error';return}let id=j.id;s.textContent='Job शुरू हो गया…';
let timer=setInterval(async()=>{let x=await (await fetch('/api/jobs/'+id)).json();s.textContent=x.message||x.status;if(x.status==='done'){clearInterval(timer);s.innerHTML='तैयार! <a href="/api/jobs/'+id+'/download">MP4 डाउनलोड करें</a>'}if(x.status==='error'||x.status==='missing'){clearInterval(timer)}},3000)};
</script></main><p><small>पहली बार Whisper model download और 3D renderer setup में समय लग सकता है।</small></p></body></html>"""

@app.get("/",response_class=HTMLResponse)
def home(): return HTML

@app.post("/api/jobs")
async def create_job(background_tasks:BackgroundTasks,audio:UploadFile=File(...)):
    ext=Path(audio.filename or "voice.wav").suffix.lower()
    if ext not in {".mp3",".wav",".m4a",".aac",".ogg",".flac"}: return JSONResponse({"detail":"Audio format supported: mp3, wav, m4a, aac, ogg, flac"},status_code=400)
    if any(x["status"] in ("queued","working") for x in STATE.values()): return JSONResponse({"detail":"Ek video abhi ban raha hai, thodi der baad try karein."},status_code=429)
    jid=uuid.uuid4().hex[:12]; d=JOBS/jid; d.mkdir()
    src=d/("voice"+ext)
    with src.open("wb") as f:
        while True:
            b=await audio.read(1024*1024)
            if not b: break
            f.write(b)
    set_state(jid,"queued","Audio received")
    background_tasks.add_task(process,jid,src,d)
    return {"id":jid}

@app.get("/api/jobs/{jid}")
def job_status(jid:str):
    if jid in STATE: return STATE[jid]
    if re.fullmatch(r"[0-9a-f]{12}",jid) and (JOBS/jid/"status.json").exists():
        return {"status":"error","message":"Server restart ho gaya, dobara upload karein."} if json.loads((JOBS/jid/"status.json").read_text(encoding="utf-8"))["status"]!="done" else {"status":"done","message":"वीडियो तैयार है।"}
    return {"status":"missing","message":"Job नहीं मिली (server restart हुआ होगा), दोबारा upload करें।"}

@app.get("/api/jobs/{jid}/download")
def download(jid:str):
    p=JOBS/jid/"final_video.mp4"
    if not p.exists(): return JSONResponse({"detail":"Video is not ready"},status_code=404)
    return FileResponse(p,media_type="video/mp4",filename="final_video.mp4")

LOCK=threading.Lock()

def set_state(jid,status,message):
    STATE[jid]={"status":status,"message":message}
    try: (JOBS/jid/"status.json").write_text(json.dumps(STATE[jid],ensure_ascii=False),encoding="utf-8")
    except OSError: pass

def transcribe(src,out):
    # runs in its own process so Whisper's memory is freed before Blender starts
    from faster_whisper import WhisperModel
    wm=WhisperModel(MODEL,device="cpu",compute_type="int8",cpu_threads=1)
    segs,info=wm.transcribe(src,beam_size=1,vad_filter=True)
    segments=[{"start":float(s.start),"end":float(s.end),"text":s.text.strip()} for s in segs if s.text.strip()]
    Path(out).write_text(json.dumps({"language":info.language,"duration":float(info.duration),"segments":segments},ensure_ascii=False,indent=2),encoding="utf-8")

def run(cmd,label,**kw):
    r=subprocess.run(cmd,capture_output=True,text=True,errors="replace",**kw)
    if r.returncode:
        why="memory khatam ho gayi" if r.returncode==-9 else (r.stdout+r.stderr)[-1500:]
        raise RuntimeError(label+" failed: "+why)

def process(jid,src,d):
    with LOCK:  # one video at a time
        build(jid,src,d)

def build(jid,src,d):
    try:
        set_state(jid,"working","Voice-over समझा जा रहा है…")
        run([sys.executable,str(ROOT/"server.py"),str(src),str(d/"transcript.json")],"Whisper")
        data=json.loads((d/"transcript.json").read_text(encoding="utf-8"))
        segments=data["segments"]
        if not segments: raise RuntimeError("Voice-over में speech नहीं मिली।")
        plan=make_plan(segments,data["duration"])
        (d/"scene_plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2))
        set_state(jid,"working","Cartoon scenes render हो रहे हैं…")
        planpath=d/"scene_plan.json"
        run([sys.executable,str(ROOT/"render_scene.py"),str(planpath),str(d)],"Renderer")
        set_state(jid,"working","Voice-over और subtitles जोड़े जा रहे हैं…")
        # Rendered scene clips are concatenated, then narration is mixed in.
        clips=sorted(d.glob("clip_*.mp4"))
        if not clips: raise RuntimeError("3D renderer ने कोई scene clip नहीं बनाया।")
        concat=d/"clips.txt"
        concat.write_text("".join("file '"+p.name+"'\n" for p in clips))
        silent=d/"visuals.mp4"
        run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(silent)],"Video join",cwd=d)
        # subtitles generated from Whisper transcript
        srt=d/"captions.srt"
        srt.write_text(to_srt(segments),encoding="utf-8")
        out=d/"final_video.mp4"
        run(["ffmpeg","-y","-i",str(silent),"-i",str(src),"-vf",f"subtitles={srt.name}:force_style='FontName=Noto Sans Devanagari,FontSize=14,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=40'","-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","ultrafast","-threads","1","-crf","22","-c:a","aac","-b:a","192k","-pix_fmt","yuv420p",str(out)],"Final video",cwd=d)
        set_state(jid,"done","वीडियो तैयार है।")
    except Exception as e:
        set_state(jid,"error","Error: "+str(e))

def make_plan(segments,total):
    # Merge transcript into ~5-second beats. Cues select reusable 3D sets/actions.
    beats=[]; cur=[]; st=segments[0]["start"]; end=st
    for s in segments:
        if cur and s["end"]-st>5.8:
            beats.append({"start":st,"end":end,"text":" ".join(x["text"] for x in cur)})
            cur=[]; st=s["start"]
        cur.append(s); end=s["end"]
    if cur: beats.append({"start":st,"end":end,"text":" ".join(x["text"] for x in cur)})
    # scenes are back to back from 0 to the end of the audio, pauses included
    cuts=[0]+[round(b["start"]*10) for b in beats[1:]]+[int(total*10)+1]
    out=[]
    for i,b in enumerate(beats):
        t=b["text"].lower()
        env="night" if any(k in t for k in ["रात","अंधेरा","जंगल","रात में","midnight","night"]) else "room"
        action="point" if any(k in t for k in ["देख","दिख","इशारा","बताया","point"]) else "talk"
        if any(k in t for k in ["भाग","दौड़","भागा","भागी","चला गया","भागने"]): action="run"
        if any(k in t for k in ["डर","भूत","चुड़ैल","खौफ","डरावना","हैरान","चौंक"]): action="surprise"
        out.append({"index":i,"frames":max(1,cuts[i+1]-cuts[i]),"duration":(cuts[i+1]-cuts[i])/10,"text":b["text"],"environment":env,"action":action})
    return out

def to_srt(segs):
    def ts(x):
        ms=int(x*1000); h=ms//3600000; ms%=3600000; m=ms//60000; ms%=60000; s=ms//1000; ms%=1000
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    return "\n\n".join(f"{i}\n{ts(x['start'])} --> {ts(x['end'])}\n{x['text']}" for i,x in enumerate(segs,1))

if __name__=="__main__": transcribe(sys.argv[1],sys.argv[2])
