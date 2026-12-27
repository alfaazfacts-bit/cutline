import json
import math
import re
import subprocess
import uuid
import xml.sax.saxutils as saxutils
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .store import EXPORTS_DIR, THUMBS_DIR, TMP_DIR


def _run(cmd: List[str], timeout: int = 300) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({' '.join(cmd[:4])}): {proc.stderr[-600:]}")
    return proc


def probe_video(video_path: str) -> Dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path,
    ]
    res = _run(cmd, timeout=30)
    info = json.loads(res.stdout)
    streams = info.get("streams", [])
    fmt = info.get("format", {})

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fps = 30.0
    r_fps = v_stream.get("r_frame_rate", "30/1")
    if "/" in r_fps:
        num, den = r_fps.split("/", 1)
        try:
            fps = float(num) / max(float(den), 1.0)
        except ValueError:
            fps = 30.0

    duration = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    width = int(v_stream.get("width") or 1280)
    height = int(v_stream.get("height") or 720)
    size_bytes = int(fmt.get("size") or Path(video_path).stat().st_size)

    return {
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "codec": v_stream.get("codec_name", "h264"),
        "hasAudio": a_stream is not None,
        "sizeBytes": size_bytes,
    }


def extract_thumbnail(video_path: str, timestamp: float = 1.0, out_name: Optional[str] = None) -> str:
    filename = out_name or f"thumb_{uuid.uuid4().hex[:10]}.jpg"
    out_path = THUMBS_DIR / filename
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{max(0.0, timestamp):.2f}",
        "-i", video_path,
        "-frames:v", "1",
        "-vf", "scale=640:-2",
        "-q:v", "3",
        str(out_path),
    ]
    _run(cmd, timeout=30)
    return str(out_path)


def extract_audio_wav(video_path: str, out_wav: str, sample_rate: int = 16000) -> bool:
    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-vn",
            "-ac", "1",
            "-ar", str(sample_rate),
            "-f", "wav",
            out_wav,
        ]
        _run(cmd, timeout=120)
        return Path(out_wav).exists() and Path(out_wav).stat().st_size > 100
    except Exception:
        return False


def extract_waveform_peaks(video_path: str, num_peaks: int = 160) -> List[float]:
    """Decode audio to raw s16le mono 8kHz PCM via ffmpeg and compute normalized RMS peaks."""
    try:
        cmd = [
            "ffmpeg", "-v", "error",
            "-i", video_path,
            "-vn",
            "-ac", "1",
            "-ar", "8000",
            "-f", "s16le",
            "-",
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if proc.returncode != 0 or len(proc.stdout) < 400:
            return _fallback_waveform(num_peaks)

        samples = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32)
        if samples.size < num_peaks:
            return _fallback_waveform(num_peaks)

        chunk_size = samples.size // num_peaks
        trimmed = samples[: chunk_size * num_peaks].reshape((num_peaks, chunk_size))
        rms = np.sqrt(np.mean(trimmed ** 2, axis=1))
        peak_max = float(np.percentile(rms, 98)) or 1.0
        norm = np.clip(rms / peak_max, 0.06, 1.0)
        return [round(float(v), 3) for v in norm]
    except Exception:
        return _fallback_waveform(num_peaks)


def _fallback_waveform(num_peaks: int) -> List[float]:
    return [round(0.2 + 0.5 * abs(math.sin(i * 0.27)) * (0.6 + 0.4 * math.cos(i * 0.11)), 3) for i in range(num_peaks)]


def detect_high_energy_windows(
    peaks: List[float],
    duration: float,
    min_sec: float = 20.0,
    max_sec: float = 55.0,
    max_clips: int = 5,
) -> List[Tuple[float, float, float]]:
    """Return non-overlapping (start, end, normalized_energy) windows using audio RMS peaks."""
    if not peaks or duration <= 5:
        return [(0.0, min(duration, 30.0), 0.8)]

    if duration <= min_sec * 1.2:
        return [(0.0, round(duration, 2), round(float(np.mean(peaks)), 3))]

    n = len(peaks)
    sec_per_bin = duration / n
    win_len = max(25.0, min(max_sec, duration * 0.32))
    win_bins = max(4, min(n, int(win_len / sec_per_bin)))
    step = max(2, win_bins // 4)

    candidates = []
    for i in range(0, max(1, n - win_bins + 1), step):
        seg = peaks[i : i + win_bins]
        score = float(np.mean(seg)) * 0.7 + float(np.max(seg)) * 0.3
        # Slight bonus for strong opening hook energy
        hook_boost = float(np.mean(seg[: max(2, len(seg) // 5)])) * 0.2
        candidates.append((i * sec_per_bin, min(duration, (i + win_bins) * sec_per_bin), score + hook_boost))

    candidates.sort(key=lambda x: x[2], reverse=True)
    selected: List[Tuple[float, float, float]] = []
    for start, end, score in candidates:
        overlaps = any(not (end <= s + 3 or start >= e - 3) for s, e, _ in selected)
        if not overlaps:
            selected.append((round(start, 2), round(end, 2), round(score, 3)))
        if len(selected) >= max_clips:
            break

    selected.sort(key=lambda x: x[0])
    return selected


# ---------- Subtitle & ASS Caption Engine ----------

def _hex_to_ass_color(hex_color: str, alpha: int = 0) -> str:
    """Convert #RRGGBB to ASS &HAABBGGRR."""
    h = (hex_color or "#FFFFFF").lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _format_ass_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    secs = int(s % 60)
    cs = int(round((s - int(s)) * 100))
    if cs >= 100:
        cs = 99
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def _format_srt_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    secs = int(s % 60)
    ms = int(round((s - int(s)) * 1000))
    if ms >= 1000:
        ms = 999
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


STYLE_PRESETS: Dict[str, Dict[str, Any]] = {
    "kinetic_amber": {
        "label": "Kinetic Amber",
        "font": "Liberation Sans",
        "bold": -1,
        "italic": 0,
        "size_scale": 1.0,
        "uppercase": True,
        "primary": "#FFFFFF",
        "highlight": "#F5B041",
        "outline": "#0B0C0E",
        "back": "#000000",
        "outline_w": 5,
        "shadow": 2,
        "border_style": 1,
        "words_per_line": 3,
    },
    "studio_clean": {
        "label": "Studio Clean",
        "font": "Liberation Sans",
        "bold": -1,
        "italic": 0,
        "size_scale": 0.88,
        "uppercase": False,
        "primary": "#F6F5F1",
        "highlight": "#F5D08A",
        "outline": "#121316",
        "back": "#000000",
        "outline_w": 3,
        "shadow": 2,
        "border_style": 1,
        "words_per_line": 4,
    },
    "hormozi_pop": {
        "label": "Impact Lime",
        "font": "DejaVu Sans",
        "bold": -1,
        "italic": 0,
        "size_scale": 1.06,
        "uppercase": True,
        "primary": "#FFFFFF",
        "highlight": "#4ADE80",
        "outline": "#050506",
        "back": "#000000",
        "outline_w": 6,
        "shadow": 3,
        "border_style": 1,
        "words_per_line": 3,
    },
    "minimal_pill": {
        "label": "Minimal Box",
        "font": "Liberation Sans",
        "bold": -1,
        "italic": 0,
        "size_scale": 0.82,
        "uppercase": False,
        "primary": "#F4F3EF",
        "highlight": "#F5B041",
        "outline": "#14161A",
        "back": "#14161A",
        "outline_w": 12,
        "shadow": 0,
        "border_style": 3,
        "words_per_line": 5,
    },
    "editorial_serif": {
        "label": "Editorial Serif",
        "font": "DejaVu Serif",
        "bold": -1,
        "italic": -1,
        "size_scale": 0.9,
        "uppercase": False,
        "primary": "#FAF8F3",
        "highlight": "#E8A838",
        "outline": "#0E0E10",
        "back": "#000000",
        "outline_w": 3,
        "shadow": 3,
        "border_style": 1,
        "words_per_line": 4,
    },
    "coral_punch": {
        "label": "Coral Punch",
        "font": "Liberation Sans",
        "bold": -1,
        "italic": 0,
        "size_scale": 0.98,
        "uppercase": True,
        "primary": "#FFFFFF",
        "highlight": "#FF6B4A",
        "outline": "#0A0A0B",
        "back": "#000000",
        "outline_w": 5,
        "shadow": 2,
        "border_style": 1,
        "words_per_line": 3,
    },
}


def resolve_dimensions(aspect_ratio: str, quality: str) -> Tuple[int, int]:
    base_short = 1080 if quality == "1080p" else 720
    if aspect_ratio == "16:9":
        w = 1920 if quality == "1080p" else 1280
        h = 1080 if quality == "1080p" else 720
        return w, h
    if aspect_ratio == "1:1":
        return base_short, base_short
    if aspect_ratio == "4:5":
        w = base_short
        h = int(round(base_short * 5 / 4 / 2) * 2)
        return w, h
    # Default 9:16
    w = base_short
    h = int(round(base_short * 16 / 9 / 2) * 2)
    return w, h


def _group_words(words: List[Dict[str, Any]], words_per_line: int) -> List[List[Dict[str, Any]]]:
    groups: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    for w in words:
        text = str(w.get("word", "")).strip()
        if not text:
            continue
        cur.append(w)
        ends_sentence = bool(re.search(r"[.!?]$", text))
        if len(cur) >= words_per_line or (ends_sentence and len(cur) >= 2):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def generate_ass_file(
    words: List[Dict[str, Any]],
    clip_start: float,
    clip_end: float,
    out_w: int,
    out_h: int,
    style_id: str = "kinetic_amber",
    highlight_color_override: Optional[str] = None,
    position: str = "bottom",  # bottom | center | top
    font_size_mult: float = 1.0,
    hook_title: Optional[str] = None,
    burn_hook: bool = False,
) -> Path:
    preset = STYLE_PRESETS.get(style_id, STYLE_PRESETS["kinetic_amber"])
    primary_ass = _hex_to_ass_color(preset["primary"], 0)
    hl_hex = highlight_color_override or preset["highlight"]
    hl_ass = _hex_to_ass_color(hl_hex, 0)
    outline_ass = _hex_to_ass_color(preset["outline"], 0 if preset["border_style"] == 1 else 60)
    back_ass = _hex_to_ass_color(preset["back"], 90 if preset["border_style"] == 3 else 140)

    is_vertical = out_h >= out_w
    base_font = int((out_w * 0.068 if is_vertical else out_h * 0.068) * preset["size_scale"] * font_size_mult)
    base_font = max(28, min(base_font, 118))

    if position == "center":
        alignment = 5
        margin_v = 20
    elif position == "top":
        alignment = 8
        margin_v = int(out_h * 0.14)
    else:
        alignment = 2
        margin_v = int(out_h * (0.18 if is_vertical else 0.10))

    hook_font = max(28, int(out_w * 0.052 if is_vertical else out_h * 0.052))
    hook_margin_v = int(out_h * 0.08)

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {out_w}",
        f"PlayResY: {out_h}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Caption,{preset['font']},{base_font},{primary_ass},{hl_ass},{outline_ass},{back_ass},{preset['bold']},{preset['italic']},0,0,100,100,1,0,{preset['border_style']},{preset['outline_w']},{preset['shadow']},{alignment},48,48,{margin_v},1",
        f"Style: Hook,{preset['font']},{hook_font},&H000D0E10,&H000D0E10,{hl_ass},&H00000000,-1,0,0,0,100,100,0,0,3,14,0,8,56,56,{hook_margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    if burn_hook and hook_title:
        ht = _ass_escape(hook_title.strip())
        if len(ht) > 68:
            ht = ht[:65] + "..."
        lines.append(f"Dialogue: 2,0:00:00.00,0:00:03.60,Hook,,0,0,0,,{{\\fad(180,350)}}{ht}")

    clip_words = [
        w for w in words
        if float(w.get("end", 0)) > clip_start and float(w.get("start", 0)) < clip_end
    ]

    groups = _group_words(clip_words, preset["words_per_line"])
    for group in groups:
        for active_idx, active_w in enumerate(group):
            st = max(0.0, float(active_w["start"]) - clip_start)
            en = min(clip_end - clip_start, float(active_w["end"]) - clip_start)
            if en <= st + 0.02:
                en = st + 0.12
            # If next word starts soon, bridge cleanly to avoid flicker
            if active_idx + 1 < len(group):
                nxt = max(0.0, float(group[active_idx + 1]["start"]) - clip_start)
                if 0 < nxt - en < 0.22:
                    en = nxt

            rendered_parts = []
            for j, w in enumerate(group):
                raw_text = str(w["word"]).strip()
                if preset["uppercase"]:
                    raw_text = raw_text.upper()
                esc = _ass_escape(raw_text)
                if j == active_idx:
                    rendered_parts.append(f"{{\\c{hl_ass}\\fscx108\\fscy108}}{esc}{{\\c{primary_ass}\\fscx100\\fscy100}}")
                else:
                    rendered_parts.append(esc)
            dialogue_text = " ".join(rendered_parts)
            lines.append(
                f"Dialogue: 1,{_format_ass_time(st)},{_format_ass_time(en)},Caption,,0,0,0,,{dialogue_text}"
            )

    ass_path = TMP_DIR / f"sub_{uuid.uuid4().hex[:10]}.ass"
    ass_path.write_text("\n".join(lines), encoding="utf-8")
    return ass_path


def generate_srt(words: List[Dict[str, Any]], clip_start: float, clip_end: float) -> str:
    clip_words = [
        w for w in words
        if float(w.get("end", 0)) > clip_start and float(w.get("start", 0)) < clip_end
    ]
    groups = _group_words(clip_words, 6)
    blocks = []
    for idx, g in enumerate(groups, start=1):
        st = max(0.0, float(g[0]["start"]) - clip_start)
        en = min(clip_end - clip_start, float(g[-1]["end"]) - clip_start)
        text = " ".join(str(w["word"]).strip() for w in g)
        blocks.append(f"{idx}\n{_format_srt_time(st)} --> {_format_srt_time(en)}\n{text}\n")
    return "\n".join(blocks)


def generate_vtt(words: List[Dict[str, Any]], clip_start: float, clip_end: float) -> str:
    srt = generate_srt(words, clip_start, clip_end)
    vtt_body = re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", srt)
    return "WEBVTT\n\n" + vtt_body


def generate_fcpxml(project: Dict[str, Any], clip: Dict[str, Any]) -> str:
    """Generate a Premiere/DaVinci-compatible FCPXML snippet for the selected clip."""
    fps = max(1, int(round(project.get("fps") or 30)))
    start_f = int(round(float(clip["start"]) * fps))
    dur_f = max(1, int(round((float(clip["end"]) - float(clip["start"])) * fps)))
    title = saxutils.escape(clip.get("title") or "Cutline Clip")
    src_name = saxutils.escape(Path(project.get("filePath") or "source.mp4").name)
    src_path = saxutils.escape(f"file://{project.get('filePath') or ''}")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.9">
  <resources>
    <format id="r1" name="FFVideoFormatRateUndefined" frameDuration="1/{fps}s" width="1080" height="1920"/>
    <asset id="r2" name="{src_name}" src="{src_path}" start="0s" hasVideo="1" hasAudio="1"/>
  </resources>
  <library>
    <event name="Cutline Exports">
      <project name="{title}">
        <sequence format="r1" duration="{dur_f}/{fps}s">
          <spine>
            <asset-clip name="{title}" ref="r2" offset="0s" start="{start_f}/{fps}s" duration="{dur_f}/{fps}s"/>
          </spine>
        </sequence>
      </project>
    </event>
  </library>
</fcpxml>
"""


def _build_video_filter(
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    layout: str,
    focus_x: float,
    ass_path: Optional[Path],
) -> str:
    """Build ffmpeg filter_complex string for smart reframing + optional ASS burn."""
    fx = max(0.0, min(1.0, focus_x / 100.0))

    if layout == "fit_blur":
        base = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},gblur=sigma=24,eq=brightness=-0.12[bgout];"
            f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fgout];"
            f"[bgout][fgout]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]"
        )
    elif layout == "split_focus" and out_h > out_w:
        half_h = out_h // 2
        # Left speaker top, right speaker bottom — ideal for two-person podcasts
        base = (
            f"[0:v]split=2[left][right];"
            f"[left]crop=iw*0.48:ih:iw*0.04:0,scale={out_w}:{half_h}:force_original_aspect_ratio=increase,crop={out_w}:{half_h}[top];"
            f"[right]crop=iw*0.48:ih:iw*0.48:0,scale={out_w}:{half_h}:force_original_aspect_ratio=increase,crop={out_w}:{half_h}[bot];"
            f"[top][bot]vstack=inputs=2,setsar=1[v0]"
        )
    else:
        # Smooth centered/custom focal-point crop
        target_ratio = out_w / out_h
        src_ratio = src_w / max(src_h, 1)
        if src_ratio > target_ratio:
            crop_h = src_h
            crop_w = int(round(src_h * target_ratio / 2) * 2)
            crop_w = min(src_w, max(2, crop_w))
            x_off = int(round((src_w - crop_w) * fx))
            base = f"[0:v]crop={crop_w}:{crop_h}:{x_off}:0,scale={out_w}:{out_h},setsar=1[v0]"
        else:
            crop_w = src_w
            crop_h = int(round(src_w / target_ratio / 2) * 2)
            crop_h = min(src_h, max(2, crop_h))
            y_off = int(round((src_h - crop_h) * 0.35))
            base = f"[0:v]crop={crop_w}:{crop_h}:0:{y_off},scale={out_w}:{out_h},setsar=1[v0]"

    if ass_path is not None:
        # Escape path for ffmpeg filter parser
        escaped = str(ass_path.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        return f"{base};[v0]ass='{escaped}'[vout]"
    return f"{base};[v0]null[vout]"


def export_clip_mp4(
    project: Dict[str, Any],
    clip: Dict[str, Any],
    options: Dict[str, Any],
    export_id: str,
) -> Dict[str, Any]:
    """Render a watermark-free H.264 MP4 clip with optional burned-in animated ASS captions."""
    src_path = project["filePath"]
    start = max(0.0, float(clip["start"]))
    end = min(float(project["duration"]), float(clip["end"]))
    duration = max(1.0, end - start)

    aspect_ratio = options.get("aspectRatio") or clip.get("aspectRatio") or "9:16"
    quality = options.get("quality") or "1080p"
    layout = options.get("layout") or clip.get("layout") or "crop"
    focus_x = float(options.get("focusX", clip.get("focusX", 50)))
    burn_captions = bool(options.get("burnCaptions", True))
    caption_style = options.get("captionStyle") or clip.get("captionStyle") or "kinetic_amber"
    highlight_color = options.get("highlightColor") or clip.get("highlightColor")
    caption_pos = options.get("captionPosition") or clip.get("captionPosition") or "bottom"
    font_size_mult = float(options.get("fontSizeMult") or clip.get("fontSizeMult") or 1.0)
    burn_hook = bool(options.get("burnHookTitle", True))
    hook_title = options.get("hookTitle") or clip.get("hook") or clip.get("title")

    out_w, out_h = resolve_dimensions(aspect_ratio, quality)
    ass_path: Optional[Path] = None
    words = clip.get("words") or project.get("words") or []
    if burn_captions and (words or (burn_hook and hook_title)):
        ass_path = generate_ass_file(
            words=words,
            clip_start=start,
            clip_end=end,
            out_w=out_w,
            out_h=out_h,
            style_id=caption_style,
            highlight_color_override=highlight_color,
            position=caption_pos,
            font_size_mult=font_size_mult,
            hook_title=hook_title,
            burn_hook=burn_hook,
        )

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", (clip.get("title") or "clip").lower()).strip("-")[:36] or "clip"
    out_filename = f"{safe_slug}_{export_id[:8]}.mp4"
    out_path = EXPORTS_DIR / out_filename

    fc = _build_video_filter(
        src_w=int(project.get("width") or 1280),
        src_h=int(project.get("height") or 720),
        out_w=out_w,
        out_h=out_h,
        layout=layout,
        focus_x=focus_x,
        ass_path=ass_path,
    )

    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start:.3f}",
        "-i", src_path,
        "-t", f"{duration:.3f}",
        "-filter_complex", fc,
        "-map", "[vout]",
    ]
    if project.get("hasAudio", True):
        cmd += ["-map", "0:a?", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    else:
        cmd += ["-an"]

    cmd += [
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21" if quality == "1080p" else "23",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_path),
    ]

    try:
        _run(cmd, timeout=300)
    finally:
        if ass_path and ass_path.exists():
            ass_path.unlink(missing_ok=True)

    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    return {
        "filePath": str(out_path),
        "fileName": out_filename,
        "downloadUrl": f"/media/exports/{out_filename}",
        "width": out_w,
        "height": out_h,
        "duration": round(duration, 2),
        "sizeBytes": size_bytes,
    }
