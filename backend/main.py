import io
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .ai_pipeline import generate_clips, text_to_timed_words, transcribe_video
from .demo_seed import ensure_demo_project
from .store import (
    BASE_DIR,
    DATA_DIR,
    EXPORTS_DIR,
    THUMBS_DIR,
    UPLOADS_DIR,
    delete_project,
    get_export,
    get_project,
    get_settings,
    list_exports,
    list_projects,
    update_settings,
    upsert_export,
    upsert_project,
)
from .video_engine import (
    STYLE_PRESETS,
    export_clip_mp4,
    extract_thumbnail,
    extract_waveform_peaks,
    generate_fcpxml,
    generate_srt,
    generate_vtt,
    probe_video,
)

app = FastAPI(title="Cutline API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount media directories with clean read-only access
app.mount("/media/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/media/exports", StaticFiles(directory=str(EXPORTS_DIR)), name="exports")
app.mount("/media/thumbs", StaticFiles(directory=str(THUMBS_DIR)), name="thumbs")

_EXPORT_LOCK = threading.Lock()


@app.on_event("startup")
def _startup_seed() -> None:
    try:
        ensure_demo_project(force=False)
    except Exception as e:
        print(f"[cutline] Demo seed warning: {e}")


# ---------- Models ----------

class ImportUrlRequest(BaseModel):
    url: str
    title: Optional[str] = None
    prompt: Optional[str] = None


class FindClipsRequest(BaseModel):
    prompt: Optional[str] = None
    minSec: Optional[float] = 18
    maxSec: Optional[float] = 55
    replaceExisting: Optional[bool] = False


class UpdateTranscriptRequest(BaseModel):
    text: str


class UpdateClipRequest(BaseModel):
    title: Optional[str] = None
    hook: Optional[str] = None
    start: Optional[float] = None
    end: Optional[float] = None
    aspectRatio: Optional[str] = None
    layout: Optional[str] = None
    focusX: Optional[float] = None
    captionStyle: Optional[str] = None
    captionPosition: Optional[str] = None
    fontSizeMult: Optional[float] = None
    highlightColor: Optional[str] = None
    burnHookTitle: Optional[bool] = None
    starred: Optional[bool] = None
    words: Optional[List[Dict[str, Any]]] = None
    hashtags: Optional[List[str]] = None


class ExportClipRequest(BaseModel):
    aspectRatio: Optional[str] = None
    quality: Optional[str] = "1080p"
    layout: Optional[str] = None
    focusX: Optional[float] = None
    burnCaptions: Optional[bool] = True
    captionStyle: Optional[str] = None
    highlightColor: Optional[str] = None
    captionPosition: Optional[str] = None
    fontSizeMult: Optional[float] = None
    burnHookTitle: Optional[bool] = True
    hookTitle: Optional[str] = None


class BatchExportRequest(BaseModel):
    projectId: str
    clipIds: List[str]
    quality: Optional[str] = "1080p"
    burnCaptions: Optional[bool] = True


# ---------- Helpers ----------

def _hydrate_project(video_path: Path, title: str, source_type: str, source_url: str = "", prompt: Optional[str] = None) -> Dict[str, Any]:
    meta = probe_video(str(video_path))
    pid = f"proj_{uuid.uuid4().hex[:10]}"
    thumb_name = f"{pid}.jpg"
    thumb_path = extract_thumbnail(str(video_path), timestamp=min(2.0, meta["duration"] * 0.15), out_name=thumb_name)
    peaks = extract_waveform_peaks(str(video_path), num_peaks=160)

    tr = transcribe_video(str(video_path), meta["duration"])
    words = tr.get("words") or []
    clips = generate_clips(
        title=title,
        duration=meta["duration"],
        peaks=peaks,
        words=words,
        prompt_query=prompt,
    )

    for c in clips:
        try:
            ct = f"{c['id']}.jpg"
            extract_thumbnail(str(video_path), timestamp=c["start"] + min(1.5, (c["end"] - c["start"]) * 0.25), out_name=ct)
            c["thumbUrl"] = f"/media/thumbs/{ct}"
        except Exception:
            c["thumbUrl"] = f"/media/thumbs/{thumb_name}"

    project = {
        "id": pid,
        "title": title,
        "sourceType": source_type,
        "sourceUrl": source_url,
        "filePath": str(video_path),
        "videoUrl": f"/media/uploads/{video_path.name}",
        "thumbPath": thumb_path,
        "thumbUrl": f"/media/thumbs/{thumb_name}",
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "fps": meta["fps"],
        "hasAudio": meta["hasAudio"],
        "sizeBytes": meta["sizeBytes"],
        "waveform": peaks,
        "transcriptionProvider": tr.get("provider", "local-energy"),
        "transcriptText": tr.get("text", ""),
        "words": words,
        "clips": clips,
        "createdAt": time.time(),
    }
    return upsert_project(project)


def _run_export_job(export_id: str, project: Dict[str, Any], clip: Dict[str, Any], options: Dict[str, Any]) -> None:
    record = get_export(export_id)
    if not record:
        return
    record["status"] = "rendering"
    record["progress"] = 25
    upsert_export(record)
    try:
        with _EXPORT_LOCK:
            result = export_clip_mp4(project, clip, options, export_id)
        record.update({
            "status": "done",
            "progress": 100,
            "filePath": result["filePath"],
            "fileName": result["fileName"],
            "downloadUrl": result["downloadUrl"],
            "width": result["width"],
            "height": result["height"],
            "duration": result["duration"],
            "sizeBytes": result["sizeBytes"],
            "finishedAt": time.time(),
        })
        upsert_export(record)
    except Exception as e:
        record.update({"status": "error", "progress": 0, "error": str(e), "finishedAt": time.time()})
        upsert_export(record)


# ---------- Routes ----------

@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "service": "Cutline",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ytdlp": shutil.which("yt-dlp") is not None,
        "styles": list(STYLE_PRESETS.keys()),
    }


@app.get("/api/styles")
def get_styles() -> Dict[str, Any]:
    return {"styles": STYLE_PRESETS}


@app.get("/api/settings")
def api_get_settings() -> Dict[str, Any]:
    return get_settings(masked=True)


@app.put("/api/settings")
def api_update_settings(patch: Dict[str, Any]) -> Dict[str, Any]:
    return update_settings(patch)


@app.get("/api/projects")
def api_list_projects() -> Dict[str, Any]:
    projects = list_projects()
    # Keep list payload compact while keeping full preview data
    summary = []
    for p in projects:
        summary.append({
            "id": p["id"],
            "title": p["title"],
            "sourceType": p.get("sourceType", "upload"),
            "thumbUrl": p.get("thumbUrl"),
            "videoUrl": p.get("videoUrl"),
            "duration": p.get("duration", 0),
            "width": p.get("width", 1280),
            "height": p.get("height", 720),
            "fps": p.get("fps", 30),
            "clipCount": len(p.get("clips", [])),
            "topScore": max((c.get("score", 0) for c in p.get("clips", [])), default=0),
            "createdAt": p.get("createdAt", 0),
        })
    return {"projects": summary}


@app.post("/api/projects/demo")
def api_restore_demo() -> Dict[str, Any]:
    return ensure_demo_project(force=False)


@app.get("/api/projects/{project_id}")
def api_get_project(project_id: str) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return proj


@app.delete("/api/projects/{project_id}")
def api_delete_project(project_id: str) -> Dict[str, Any]:
    if not delete_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return {"deleted": True, "id": project_id}


@app.post("/api/projects/upload")
async def api_upload_project(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    prompt: Optional[str] = Form(None),
) -> Dict[str, Any]:
    ext = Path(file.filename or "video.mp4").suffix.lower()
    if ext not in {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}:
        raise HTTPException(status_code=400, detail=f"Unsupported file format: {ext or 'unknown'}")

    dest_name = f"up_{uuid.uuid4().hex[:10]}{ext}"
    dest_path = UPLOADS_DIR / dest_name
    try:
        with dest_path.open("wb") as out:
            shutil.copyfileobj(file.file, out)
    finally:
        file.file.close()

    clean_title = (title or Path(file.filename or "Uploaded Video").stem).strip() or "Uploaded Video"
    try:
        project = _hydrate_project(dest_path, clean_title, source_type="upload", prompt=prompt)
    except Exception as e:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Could not process video: {e}")
    return project


@app.post("/api/projects/import-url")
def api_import_url(req: ImportUrlRequest) -> Dict[str, Any]:
    url = req.url.strip()
    if not re.match(r"^https?://", url):
        raise HTTPException(status_code=400, detail="Please enter a valid http:// or https:// video URL.")

    out_stem = f"url_{uuid.uuid4().hex[:10]}"
    out_tmpl = str(UPLOADS_DIR / f"{out_stem}.%(ext)s")

    # Download with yt-dlp (capped at 720p mp4 for snappy processing)
    cmd = [
        "python3", "-m", "yt_dlp",
        "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b[height<=720]/best",
        "--merge-output-format", "mp4",
        "--no-playlist",
        "--max-filesize", "300M",
        "-o", out_tmpl,
        url,
    ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip()[-400:] or "yt-dlp download failed")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="URL download timed out. Try uploading the video file directly.")
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not import URL (some sites block remote servers or require login): {e}")

    matches = list(UPLOADS_DIR.glob(f"{out_stem}.*"))
    if not matches:
        raise HTTPException(status_code=422, detail="Download completed but no video file was created.")
    video_path = matches[0]
    title = (req.title or f"Imported from {re.sub(r'^https?://(www\.)?', '', url).split('/')[0]}").strip()
    return _hydrate_project(video_path, title, source_type="url", source_url=url, prompt=req.prompt)


@app.post("/api/projects/{project_id}/find-clips")
def api_find_clips(project_id: str, req: FindClipsRequest) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    new_clips = generate_clips(
        title=proj["title"],
        duration=float(proj["duration"]),
        peaks=proj.get("waveform") or [],
        words=proj.get("words") or [],
        prompt_query=req.prompt,
        min_sec=float(req.minSec or 18),
        max_sec=float(req.maxSec or 55),
    )
    for c in new_clips:
        try:
            ct = f"{c['id']}.jpg"
            extract_thumbnail(proj["filePath"], timestamp=c["start"] + min(1.5, (c["end"] - c["start"]) * 0.25), out_name=ct)
            c["thumbUrl"] = f"/media/thumbs/{ct}"
        except Exception:
            c["thumbUrl"] = proj.get("thumbUrl")

    if req.replaceExisting:
        proj["clips"] = new_clips
    else:
        proj["clips"] = new_clips + proj.get("clips", [])
    upsert_project(proj)
    return {"clips": proj["clips"], "added": len(new_clips)}


@app.put("/api/projects/{project_id}/transcript")
def api_update_transcript(project_id: str, req: UpdateTranscriptRequest) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    clean_text = req.text.strip()
    words = text_to_timed_words(clean_text, float(proj["duration"]), offset=0.0)
    proj["transcriptText"] = clean_text
    proj["words"] = words
    proj["transcriptionProvider"] = "manual-edit"

    # Re-slice words into each clip
    for c in proj.get("clips", []):
        st, en = float(c["start"]), float(c["end"])
        c["words"] = [w for w in words if w["end"] > st and w["start"] < en]

    return upsert_project(proj)


@app.post("/api/projects/{project_id}/clips")
def api_create_clip(project_id: str, req: UpdateClipRequest) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    dur = float(proj["duration"])
    st = max(0.0, float(req.start or 0.0))
    en = min(dur, float(req.end if req.end is not None else min(dur, st + 20.0)))
    if en <= st + 1.0:
        raise HTTPException(status_code=400, detail="Clip must be at least 1 second long")

    cid = f"clip_{uuid.uuid4().hex[:8]}"
    seg_words = [w for w in proj.get("words", []) if float(w["end"]) > st and float(w["start"]) < en]
    ct = f"{cid}.jpg"
    try:
        extract_thumbnail(proj["filePath"], timestamp=st + min(1.0, (en - st) * 0.2), out_name=ct)
        thumb_url = f"/media/thumbs/{ct}"
    except Exception:
        thumb_url = proj.get("thumbUrl")

    new_clip = {
        "id": cid,
        "title": req.title or f"Custom Clip ({st:.0f}s–{en:.0f}s)",
        "hook": req.hook or req.title or "Custom highlight",
        "reason": "Manually carved clip on the studio timeline.",
        "start": round(st, 2),
        "end": round(en, 2),
        "score": 87,
        "breakdown": {"hook": 87, "flow": 88, "value": 86, "share": 85},
        "hashtags": ["#shorts", "#custom"],
        "aspectRatio": req.aspectRatio or "9:16",
        "layout": req.layout or "crop",
        "focusX": float(req.focusX if req.focusX is not None else 50),
        "captionStyle": req.captionStyle or "kinetic_amber",
        "captionPosition": req.captionPosition or "bottom",
        "fontSizeMult": float(req.fontSizeMult or 1.0),
        "highlightColor": req.highlightColor or "",
        "burnHookTitle": True if req.burnHookTitle is None else req.burnHookTitle,
        "words": seg_words,
        "thumbUrl": thumb_url,
        "starred": False,
    }
    proj.setdefault("clips", []).insert(0, new_clip)
    upsert_project(proj)
    return new_clip


@app.put("/api/projects/{project_id}/clips/{clip_id}")
def api_update_clip(project_id: str, clip_id: str, req: UpdateClipRequest) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    clip = next((c for c in proj.get("clips", []) if c["id"] == clip_id), None)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    patch = req.dict(exclude_unset=True)
    dur = float(proj["duration"])
    for k, v in patch.items():
        if k == "start" and v is not None:
            clip["start"] = round(max(0.0, min(dur - 0.5, float(v))), 2)
        elif k == "end" and v is not None:
            clip["end"] = round(max(clip["start"] + 0.5, min(dur, float(v))), 2)
        else:
            clip[k] = v

    # Re-slice words from project if bounds changed and words weren't explicitly edited
    if ("start" in patch or "end" in patch) and "words" not in patch:
        st, en = float(clip["start"]), float(clip["end"])
        proj_words = proj.get("words") or []
        if proj_words:
            clip["words"] = [w for w in proj_words if float(w["end"]) > st and float(w["start"]) < en]

    upsert_project(proj)
    return clip


@app.delete("/api/projects/{project_id}/clips/{clip_id}")
def api_delete_clip(project_id: str, clip_id: str) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    proj["clips"] = [c for c in proj.get("clips", []) if c["id"] != clip_id]
    upsert_project(proj)
    return {"deleted": True, "clipId": clip_id}


@app.post("/api/projects/{project_id}/clips/{clip_id}/export")
def api_export_clip(
    project_id: str,
    clip_id: str,
    req: ExportClipRequest,
    background_tasks: BackgroundTasks,
) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    clip = next((c for c in proj.get("clips", []) if c["id"] == clip_id), None)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    export_id = f"exp_{uuid.uuid4().hex[:10]}"
    opts = req.dict(exclude_unset=True)
    record = {
        "id": export_id,
        "projectId": project_id,
        "projectTitle": proj["title"],
        "clipId": clip_id,
        "clipTitle": clip["title"],
        "aspectRatio": opts.get("aspectRatio") or clip.get("aspectRatio") or "9:16",
        "quality": opts.get("quality") or "1080p",
        "captionStyle": opts.get("captionStyle") or clip.get("captionStyle") or "kinetic_amber",
        "burnCaptions": opts.get("burnCaptions", True),
        "status": "queued",
        "progress": 5,
        "createdAt": time.time(),
    }
    upsert_export(record)
    background_tasks.add_task(_run_export_job, export_id, proj, clip, opts)
    return record


@app.get("/api/projects/{project_id}/clips/{clip_id}/subtitles/{fmt}")
def api_download_subtitles(project_id: str, clip_id: str, fmt: str) -> PlainTextResponse:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    clip = next((c for c in proj.get("clips", []) if c["id"] == clip_id), None)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    words = clip.get("words") or proj.get("words") or []
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "-", clip["title"].lower()).strip("-")[:36] or "clip"

    if fmt == "srt":
        content = generate_srt(words, float(clip["start"]), float(clip["end"]))
        return PlainTextResponse(content, headers={"Content-Disposition": f'attachment; filename="{safe_name}.srt"'})
    if fmt == "vtt":
        content = generate_vtt(words, float(clip["start"]), float(clip["end"]))
        return PlainTextResponse(content, headers={"Content-Disposition": f'attachment; filename="{safe_name}.vtt"'})
    if fmt == "fcpxml":
        content = generate_fcpxml(proj, clip)
        return PlainTextResponse(
            content,
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.fcpxml"'},
        )
    raise HTTPException(status_code=400, detail="Format must be srt, vtt, or fcpxml")


@app.get("/api/exports")
def api_list_exports() -> Dict[str, Any]:
    return {"exports": list_exports()}


@app.get("/api/exports/{export_id}")
def api_get_export(export_id: str) -> Dict[str, Any]:
    rec = get_export(export_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Export not found")
    return rec


@app.get("/api/exports/{export_id}/download")
def api_download_export(export_id: str) -> FileResponse:
    rec = get_export(export_id)
    if not rec or rec.get("status") != "done":
        raise HTTPException(status_code=404, detail="Rendered file not ready")
    fp = Path(rec["filePath"])
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Export file missing on disk")
    return FileResponse(str(fp), media_type="video/mp4", filename=rec.get("fileName") or fp.name)


@app.post("/api/exports/batch-zip")
def api_batch_zip(req: BatchExportRequest) -> StreamingResponse:
    done = [
        e for e in list_exports()
        if e.get("projectId") == req.projectId
        and e.get("clipId") in req.clipIds
        and e.get("status") == "done"
        and e.get("filePath")
        and Path(e["filePath"]).exists()
    ]
    if not done:
        raise HTTPException(status_code=400, detail="Render at least one selected clip before downloading ZIP.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        seen = set()
        for e in done:
            fp = Path(e["filePath"])
            if fp.name in seen:
                continue
            seen.add(fp.name)
            zf.write(str(fp), arcname=fp.name)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="cutline-clips.zip"'},
    )


# ---------- Production SPA Serving ----------

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("media/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = FRONTEND_DIST / full_path
        if full_path and target.exists() and target.is_file():
            return FileResponse(str(target))
        index = FRONTEND_DIST / "index.html"
        if index.exists():
            return FileResponse(str(index))
        raise HTTPException(status_code=404, detail="Frontend not built")
