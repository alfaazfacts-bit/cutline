import math
import struct
import subprocess
import time
import wave
from pathlib import Path
from typing import Any, Dict, List

from .store import DEMO_ASSETS_DIR, THUMBS_DIR, TMP_DIR, UPLOADS_DIR, list_projects, upsert_project
from .video_engine import extract_thumbnail, extract_waveform_peaks, probe_video

DEMO_ID = "demo_founders_ep14"

SEGMENTS: List[Dict[str, Any]] = [
    {
        "clipId": "clip_demo_hook",
        "title": "Why 90% of Viral Clips Fail in 1.5 Seconds",
        "hook": "Stop starting clips with 'Hey guys'",
        "reason": "Opens with a sharp contrarian claim and concrete number (1.5 seconds) that halts scrolling immediately, followed by a practical fix.",
        "score": 96,
        "breakdown": {"hook": 98, "flow": 95, "value": 94, "share": 97},
        "hashtags": ["#contentcreation", "#youtubeshorts", "#videoediting", "#hooks"],
        "focusX": 46,
        "layout": "crop",
        "captionStyle": "kinetic_amber",
        "text": (
            "Ninety percent of short clips fail before anyone even hears your best idea. "
            "Not because the story is weak, but because you wasted the first two seconds warming up. "
            "Never open a vertical video with hey guys or welcome back. "
            "Start directly inside the tension, cut the inhale, and let the viewer catch up."
        ),
        "start": 0.5,
        "end": 18.5,
    },
    {
        "clipId": "clip_demo_pricing",
        "title": "The Hidden Credit Trap in Editing SaaS",
        "hook": "Why rent your own footage back?",
        "reason": "Strong relatable frustration shared by creators paying monthly credits. High comment-bait potential and clear payoff.",
        "score": 92,
        "breakdown": {"hook": 93, "flow": 91, "value": 90, "share": 94},
        "hashtags": ["#creators", "#saas", "#podcasting", "#workflow"],
        "focusX": 54,
        "layout": "split_focus",
        "captionStyle": "coral_punch",
        "text": (
            "The craziest part about modern clipping apps is that they charge you twice for one mistake. "
            "Upload a two hour podcast, burn a hundred and twenty credits, and if you want to tweak a caption next week your clip already expired. "
            "Own your pipeline, keep your raw timelines local, and export without watermarks."
        ),
        "start": 19.0,
        "end": 37.0,
    },
    {
        "clipId": "clip_demo_audio",
        "title": "Viewers Forgive Soft Video, Never Bad Audio",
        "hook": "The one upgrade that triples retention",
        "reason": "Concise, repeatable rule-of-thumb backed by clear contrast. Ideal pacing for saves and reposts.",
        "score": 89,
        "breakdown": {"hook": 88, "flow": 90, "value": 92, "share": 85},
        "hashtags": ["#audioengineering", "#podcasttips", "#filmmaking", "#shorts"],
        "focusX": 48,
        "layout": "crop",
        "captionStyle": "studio_clean",
        "text": (
            "If you only have budget for one studio upgrade, skip the cinema camera and fix the room. "
            "People will happily watch slightly grainy footage if the voice feels warm and close. "
            "The second audio echoes or clips, they swipe away in less than a second."
        ),
        "start": 37.5,
        "end": 53.0,
    },
    {
        "clipId": "clip_demo_consistency",
        "title": "The Simple 3-Clip Formula for Weekly Growth",
        "hook": "Stop chasing ten mediocre uploads",
        "reason": "Actionable framework with numbers that viewers bookmark and share with their teams.",
        "score": 84,
        "breakdown": {"hook": 83, "flow": 86, "value": 89, "share": 79},
        "hashtags": ["#growthstrategy", "#contentstrategy", "#founders"],
        "focusX": 50,
        "layout": "fit_blur",
        "captionStyle": "editorial_serif",
        "text": (
            "You do not need ten mediocre clips a day to grow a real audience. "
            "Pull one bold opinion, one practical breakdown, and one story with a real mistake. "
            "Three sharp edits every week will outperform thirty rushed templates every single time."
        ),
        "start": 53.5,
        "end": 67.5,
    },
]


def _build_demo_words() -> List[Dict[str, Any]]:
    words: List[Dict[str, Any]] = []
    for seg in SEGMENTS:
        tokens = seg["text"].split()
        dur = seg["end"] - seg["start"] - 0.3
        step = dur / max(len(tokens), 1)
        for i, tok in enumerate(tokens):
            st = seg["start"] + i * step
            en = st + step * 0.94
            words.append({"word": tok, "start": round(st, 3), "end": round(en, 3)})
    return words


def _generate_speech_cadence_wav(out_wav: Path, duration: float = 68.0, sr: int = 16000) -> None:
    """Create a subtle, pleasant ambient + rhythmic cadence audio bed synced to demo words."""
    words = _build_demo_words()
    n_samples = int(duration * sr)
    # Precompute simple envelope per 10ms frame
    frame_len = sr // 100
    n_frames = n_samples // frame_len
    env = [0.04] * n_frames
    for w in words:
        f0 = max(0, int(w["start"] * 100))
        f1 = min(n_frames, int(w["end"] * 100))
        emph = 1.0 if (any(c.isupper() for c in w["word"][1:]) or len(w["word"]) >= 6 or w["word"].endswith((".", "!"))) else 0.72
        for f in range(f0, f1):
            phase = (f - f0) / max(1, f1 - f0)
            env[f] = max(env[f], 0.08 + emph * 0.65 * math.sin(phase * math.pi))

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        # Soft warm chord pad modulated by speaking cadence
        for i in range(n_samples):
            t = i / sr
            fi = min(n_frames - 1, i // frame_len)
            e = env[fi]
            # Subtle warm harmonic hum (low volume so never harsh)
            sig = (
                0.42 * math.sin(2 * math.pi * 110.0 * t)
                + 0.25 * math.sin(2 * math.pi * 164.81 * t)
                + 0.18 * math.sin(2 * math.pi * 220.0 * t)
                + 0.10 * math.sin(2 * math.pi * 277.18 * t)
            )
            sample = max(-1.0, min(1.0, sig * e * 0.22))
            frames += struct.pack("<h", int(sample * 32767))
        wf.writeframes(bytes(frames))


def _build_demo_mp4(target_mp4: Path) -> None:
    wide = DEMO_ASSETS_DIR / "wide.jpg"
    host = DEMO_ASSETS_DIR / "host.jpg"
    cohost = DEMO_ASSETS_DIR / "cohost.jpg"

    if not (wide.exists() and host.exists() and cohost.exists()):
        raise FileNotFoundError("Demo studio frames missing in data/demo_assets")

    wav_path = TMP_DIR / "demo_audio.wav"
    _generate_speech_cadence_wav(wav_path, duration=68.0)

    # Multi-cam sequence matching each segment for realistic podcast cutting
    shots = [
        (host, 9.0, "zoompan=z='min(zoom+0.0005,1.08)':d=270:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
        (cohost, 9.5, "zoompan=z='min(zoom+0.0005,1.08)':d=285:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
        (wide, 9.5, "zoompan=z='min(zoom+0.0004,1.06)':d=285:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
        (host, 9.0, "zoompan=z='if(lte(on,1),1.07,max(1.0,zoom-0.0004))':d=270:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
        (cohost, 8.0, "zoompan=z='min(zoom+0.0005,1.07)':d=240:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
        (wide, 8.0, "zoompan=z='min(zoom+0.0004,1.06)':d=240:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
        (host, 7.5, "zoompan=z='min(zoom+0.0005,1.07)':d=225:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
        (wide, 7.5, "zoompan=z='if(lte(on,1),1.06,max(1.0,zoom-0.0004))':d=225:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"),
    ]

    inputs: List[str] = []
    filters: List[str] = []
    concat_labels: List[str] = []
    for i, (img, dur, zp) in enumerate(shots):
        inputs += ["-loop", "1", "-t", f"{dur:.1f}", "-i", str(img)]
        filters.append(f"[{i}:v]scale=1600:-1,{zp},format=yuv420p[v{i}]")
        concat_labels.append(f"[v{i}]")

    inputs += ["-i", str(wav_path)]
    audio_idx = len(shots)
    filter_complex = ";".join(filters) + f";{''.join(concat_labels)}concat=n={len(shots)}:v=1:a=0[vout]"

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", f"{audio_idx}:a",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        "-movflags", "+faststart",
        str(target_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    wav_path.unlink(missing_ok=True)


def ensure_demo_project(force: bool = False) -> Dict[str, Any]:
    existing = next((p for p in list_projects() if p.get("id") == DEMO_ID), None)
    demo_mp4 = UPLOADS_DIR / "demo_founders_ep14.mp4"
    if existing and demo_mp4.exists() and not force:
        return existing

    if not demo_mp4.exists() or force:
        _build_demo_mp4(demo_mp4)

    meta = probe_video(str(demo_mp4))
    thumb_path = extract_thumbnail(str(demo_mp4), timestamp=2.0, out_name="demo_founders_ep14.jpg")
    peaks = extract_waveform_peaks(str(demo_mp4), num_peaks=160)
    all_words = _build_demo_words()

    clips: List[Dict[str, Any]] = []
    for idx, seg in enumerate(SEGMENTS):
        seg_words = [w for w in all_words if w["end"] > seg["start"] and w["start"] < seg["end"]]
        # Extract unique clip thumb
        clip_thumb_name = f"{seg['clipId']}.jpg"
        try:
            extract_thumbnail(str(demo_mp4), timestamp=seg["start"] + 1.5, out_name=clip_thumb_name)
        except Exception:
            pass
        clips.append({
            "id": seg["clipId"],
            "title": seg["title"],
            "hook": seg["hook"],
            "reason": seg["reason"],
            "start": seg["start"],
            "end": seg["end"],
            "score": seg["score"],
            "breakdown": seg["breakdown"],
            "hashtags": seg["hashtags"],
            "aspectRatio": "9:16",
            "layout": seg["layout"],
            "focusX": seg["focusX"],
            "captionStyle": seg["captionStyle"],
            "captionPosition": "bottom",
            "fontSizeMult": 1.0,
            "highlightColor": "",
            "burnHookTitle": True,
            "words": seg_words,
            "thumbUrl": f"/media/thumbs/{clip_thumb_name}",
            "starred": idx == 0,
        })

    project: Dict[str, Any] = {
        "id": DEMO_ID,
        "title": "Founders Unfiltered — Ep. 14: Building Better Shorts",
        "sourceType": "demo",
        "sourceUrl": "",
        "filePath": str(demo_mp4),
        "videoUrl": f"/media/uploads/{demo_mp4.name}",
        "thumbPath": thumb_path,
        "thumbUrl": f"/media/thumbs/{Path(thumb_path).name}",
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "fps": meta["fps"],
        "hasAudio": meta["hasAudio"],
        "sizeBytes": meta["sizeBytes"],
        "waveform": peaks,
        "transcriptionProvider": "studio-demo",
        "transcriptText": " ".join(w["word"] for w in all_words),
        "words": all_words,
        "clips": clips,
        "createdAt": time.time(),
    }
    return upsert_project(project)
