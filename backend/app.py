import json
import shutil
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .captions import build_custom_ass
from .jobs import jobs, run_job, update
from .llm import select_clips
from .processing import burn_captions, extract_audio, remove_fillers, transcribe, trim_clip

ROOT = Path("/tmp/clipify")
ROOT.mkdir(exist_ok=True)
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="Clipify")


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    job_id = uuid.uuid4().hex[:10]
    job_dir = ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "video.mp4").suffix or ".mp4"
    dest = job_dir / f"source{suffix}"
    with dest.open("wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)
    jobs[job_id] = {
        "state": "uploaded",
        "source": str(dest),
        "dir": str(job_dir),
        "filename": file.filename,
    }
    return {"job_id": job_id}


class AnalyzeReq(BaseModel):
    job_id: str
    prompt: str


@app.post("/api/analyze")
def analyze(req: AnalyzeReq, bg: BackgroundTasks):
    if req.job_id not in jobs:
        raise HTTPException(404, "unknown job_id")
    bg.add_task(run_job, req.job_id, "analyze", _do_analyze, req.prompt)
    return {"ok": True}


def _do_analyze(job_id: str, prompt: str):
    j = jobs[job_id]
    job_dir = Path(j["dir"])
    src = Path(j["source"])

    update(job_id, progress="extracting audio")
    audio = job_dir / "audio.wav"
    extract_audio(src, audio)

    update(job_id, progress="transcribing (this can take a while)")
    transcript_path = transcribe(audio, job_dir)

    update(job_id, progress="selecting clips with Claude")
    transcript = json.loads(transcript_path.read_text())
    candidates = select_clips(transcript, prompt)

    update(
        job_id,
        progress="ready",
        transcript=str(transcript_path),
        candidates=candidates,
    )


class RenderClipReq(BaseModel):
    job_id: str
    clip_index: int
    start: float
    end: float
    title: str
    remove_fillers: bool = True
    caption_style: dict | None = None


@app.post("/api/render")
def render(req: RenderClipReq, bg: BackgroundTasks):
    if req.job_id not in jobs:
        raise HTTPException(404, "unknown job_id")
    bg.add_task(run_job, req.job_id, f"render-{req.clip_index}", _do_render, req)
    return {"ok": True, "key": f"render-{req.clip_index}"}


def _safe_name(s: str) -> str:
    keep = "".join(c if c.isalnum() or c in " -_" else "_" for c in s).strip()
    return keep[:60].replace(" ", "_") or "clip"


def _do_render(job_id: str, req: RenderClipReq):
    j = jobs[job_id]
    job_dir = Path(j["dir"])
    src = Path(j["source"])
    safe_title = _safe_name(req.title)
    work = job_dir / f"clip_{req.clip_index}"
    work.mkdir(exist_ok=True)

    update(job_id, progress=f"clip {req.clip_index}: trimming")
    trimmed = work / "trimmed.mp4"
    trim_clip(src, trimmed, req.start, req.end)

    current = trimmed
    if req.remove_fillers or req.caption_style:
        update(job_id, progress=f"clip {req.clip_index}: transcribing trimmed")
        clip_audio = work / "audio.wav"
        extract_audio(current, clip_audio)
        clip_transcript = transcribe(clip_audio, work)

        if req.remove_fillers:
            update(job_id, progress=f"clip {req.clip_index}: removing fillers")
            no_fillers = work / "no_fillers.mp4"
            remove_fillers(current, clip_transcript, no_fillers)
            current = no_fillers
            # Re-transcribe after filler cuts so caption timestamps line up
            update(job_id, progress=f"clip {req.clip_index}: re-transcribing")
            clip_audio2 = work / "audio_final.wav"
            extract_audio(current, clip_audio2)
            clip_transcript = transcribe(clip_audio2, work)

        if req.caption_style:
            update(job_id, progress=f"clip {req.clip_index}: rendering captions")
            ass_path = work / "captions.ass"
            build_custom_ass(clip_transcript, ass_path, req.caption_style)
            captioned = work / "captioned.mp4"
            burn_captions(current, ass_path, captioned)
            current = captioned

    out_dir = job_dir / "out"
    out_dir.mkdir(exist_ok=True)
    final = out_dir / f"{req.clip_index:02d}_{safe_title}.mp4"
    shutil.copy(current, final)

    outputs = j.get("outputs", {})
    outputs[str(req.clip_index)] = {
        "path": str(final),
        "filename": final.name,
        "title": req.title,
    }
    update(job_id, outputs=outputs, progress=f"clip {req.clip_index}: done")


@app.get("/api/status/{job_id}")
def status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "unknown job_id")
    j = jobs[job_id]
    return {
        "state": j.get("state"),
        "progress": j.get("progress"),
        "candidates": j.get("candidates"),
        "outputs": j.get("outputs", {}),
        "error": j.get("error"),
    }


@app.get("/api/download/{job_id}/{filename}")
def download(job_id: str, filename: str):
    if job_id not in jobs:
        raise HTTPException(404)
    path = Path(jobs[job_id]["dir"]) / "out" / filename
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="video/mp4", filename=filename)


app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")
