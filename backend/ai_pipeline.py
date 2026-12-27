import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from .store import TMP_DIR, get_settings
from .video_engine import detect_high_energy_windows, extract_audio_wav

HOOK_WORDS = {
    "secret", "mistake", "never", "always", "stop", "truth", "actually", "nobody",
    "biggest", "million", "viral", "free", "simple", "why", "how", "lesson",
    "crazy", "insane", "future", "warning", "real", "problem", "strategy", "framework",
    "hook", "attention", "money", "growth", "fastest", "mistake", "changed", "rule",
}


def transcribe_video(video_path: str, duration: float, settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Transcribe video via Deepgram or OpenAI Whisper if keys are configured; otherwise return fallback status."""
    cfg = settings or get_settings(masked=False)
    provider = cfg.get("transcriptionProvider", "auto")
    openai_key = (cfg.get("openaiApiKey") or "").strip()
    deepgram_key = (cfg.get("deepgramApiKey") or "").strip()

    use_deepgram = provider == "deepgram" or (provider == "auto" and bool(deepgram_key))
    use_openai = provider == "openai" or (provider == "auto" and not use_deepgram and bool(openai_key))

    if use_deepgram and deepgram_key:
        wav_path = TMP_DIR / f"aud_{uuid.uuid4().hex[:8]}.wav"
        try:
            if extract_audio_wav(video_path, str(wav_path), sample_rate=16000):
                with wav_path.open("rb") as f:
                    resp = httpx.post(
                        "https://api.deepgram.com/v1/listen?model=nova-2&smart_format=true&punctuate=true&diarize=false",
                        headers={"Authorization": f"Token {deepgram_key}", "Content-Type": "audio/wav"},
                        content=f.read(),
                        timeout=120.0,
                    )
                resp.raise_for_status()
                data = resp.json()
                alt = data["results"]["channels"][0]["alternatives"][0]
                words = [
                    {
                        "word": w.get("punctuated_word") or w.get("word", ""),
                        "start": round(float(w["start"]), 3),
                        "end": round(float(w["end"]), 3),
                    }
                    for w in alt.get("words", [])
                ]
                return {"provider": "deepgram", "text": alt.get("transcript", ""), "words": words}
        except Exception as e:
            return {"provider": "fallback", "error": str(e), "text": "", "words": []}
        finally:
            wav_path.unlink(missing_ok=True)

    if use_openai and openai_key:
        wav_path = TMP_DIR / f"aud_{uuid.uuid4().hex[:8]}.wav"
        try:
            if extract_audio_wav(video_path, str(wav_path), sample_rate=16000):
                with wav_path.open("rb") as f:
                    resp = httpx.post(
                        "https://api.openai.com/v1/audio/transcriptions",
                        headers={"Authorization": f"Bearer {openai_key}"},
                        files={"file": ("audio.wav", f, "audio/wav")},
                        data={
                            "model": "whisper-1",
                            "response_format": "verbose_json",
                            "timestamp_granularities[]": "word",
                        },
                        timeout=180.0,
                    )
                resp.raise_for_status()
                data = resp.json()
                words = [
                    {
                        "word": w.get("word", "").strip(),
                        "start": round(float(w["start"]), 3),
                        "end": round(float(w["end"]), 3),
                    }
                    for w in data.get("words", [])
                ]
                return {"provider": "openai-whisper", "text": data.get("text", ""), "words": words}
        except Exception as e:
            return {"provider": "fallback", "error": str(e), "text": "", "words": []}
        finally:
            wav_path.unlink(missing_ok=True)

    return {"provider": "local-energy", "text": "", "words": []}


def text_to_timed_words(transcript_text: str, duration: float, offset: float = 0.0) -> List[Dict[str, Any]]:
    """Evenly distribute pasted/edited transcript text across a time window."""
    tokens = [t.strip() for t in transcript_text.split() if t.strip()]
    if not tokens or duration <= 0.1:
        return []
    step = duration / len(tokens)
    words = []
    for i, tok in enumerate(tokens):
        st = offset + i * step
        en = offset + (i + 1) * step
        words.append({"word": tok, "start": round(st, 3), "end": round(en, 3)})
    return words


def _score_text_hook(text: str, energy: float) -> Dict[str, Any]:
    toks = re.findall(r"[a-zA-Z]+", text.lower())
    hook_hits = sum(1 for t in toks if t in HOOK_WORDS)
    has_question = "?" in text
    has_number = bool(re.search(r"\d", text))

    hook = min(99, int(74 + hook_hits * 4 + (5 if has_question else 0) + (4 if has_number else 0) + energy * 10))
    flow = min(98, int(76 + energy * 14 + (3 if 12 <= len(toks) <= 140 else 0)))
    value = min(98, int(75 + hook_hits * 3 + (6 if has_number else 0) + energy * 8))
    trend = min(97, int(72 + energy * 16 + hook_hits * 2))
    overall = int(round(hook * 0.35 + flow * 0.25 + value * 0.25 + trend * 0.15))

    return {
        "score": max(65, min(99, overall)),
        "breakdown": {"hook": hook, "flow": flow, "value": value, "share": trend},
    }


def _find_clips_with_llm(
    words: List[Dict[str, Any]],
    duration: float,
    prompt_query: Optional[str],
    settings: Dict[str, Any],
) -> Optional[List[Dict[str, Any]]]:
    openai_key = (settings.get("openaiApiKey") or "").strip()
    gemini_key = (settings.get("geminiApiKey") or "").strip()
    provider = settings.get("llmProvider", "auto")

    if not words:
        return None

    # Compress word stream into timestamped lines
    lines = []
    chunk: List[str] = []
    chunk_start = words[0]["start"]
    for i, w in enumerate(words):
        chunk.append(w["word"])
        if len(chunk) >= 14 or re.search(r"[.!?]$", w["word"]) or i == len(words) - 1:
            lines.append(f"[{chunk_start:.1f}s - {w['end']:.1f}s] {' '.join(chunk)}")
            chunk = []
            if i + 1 < len(words):
                chunk_start = words[i + 1]["start"]
    transcript_block = "\n".join(lines[:220])

    goal = f"Focus specifically on moments matching: {prompt_query}" if prompt_query else "Select 3 to 5 highest-retention standalone viral short clips (18-55s each)."
    system_prompt = (
        "You are an expert short-form video editor. Given a timestamped transcript, return ONLY valid JSON "
        "with key 'clips' containing an array of objects: "
        "{title, hook, reason, start, end, score, hashtags, breakdown: {hook, flow, value, share}}."
    )
    user_prompt = f"Total duration: {duration:.1f}s.\n{goal}\n\nTranscript:\n{transcript_block}"

    use_openai = provider == "openai" or (provider == "auto" and bool(openai_key))
    use_gemini = provider == "gemini" or (provider == "auto" and not use_openai and bool(gemini_key))

    try:
        if use_openai and openai_key:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.4,
                },
                timeout=60.0,
            )
            resp.raise_for_status()
            parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
            return parsed.get("clips")

        if use_gemini and gemini_key:
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
                json={
                    "contents": [{"parts": [{"text": system_prompt + "\n\n" + user_prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
                },
                timeout=60.0,
            )
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            return parsed.get("clips")
    except Exception:
        return None
    return None


def generate_clips(
    title: str,
    duration: float,
    peaks: List[float],
    words: List[Dict[str, Any]],
    prompt_query: Optional[str] = None,
    min_sec: float = 20.0,
    max_sec: float = 55.0,
) -> List[Dict[str, Any]]:
    settings = get_settings(masked=False)

    # 1. Try LLM if API key & transcript exist
    llm_clips = _find_clips_with_llm(words, duration, prompt_query, settings)
    if llm_clips:
        out = []
        for idx, c in enumerate(llm_clips[:8]):
            st = max(0.0, float(c.get("start", 0)))
            en = min(duration, float(c.get("end", min(duration, st + 30))))
            if en <= st + 3:
                continue
            seg_words = [w for w in words if float(w["end"]) > st and float(w["start"]) < en]
            out.append({
                "id": f"clip_{uuid.uuid4().hex[:8]}",
                "title": str(c.get("title") or f"Highlight {idx + 1}"),
                "hook": str(c.get("hook") or c.get("title") or ""),
                "reason": str(c.get("reason") or "Strong opening hook and concise standalone insight."),
                "start": round(st, 2),
                "end": round(en, 2),
                "score": int(c.get("score") or 88),
                "breakdown": c.get("breakdown") or {"hook": 89, "flow": 86, "value": 88, "share": 85},
                "hashtags": c.get("hashtags") or ["#shorts", "#clips", "#creator"],
                "aspectRatio": settings.get("defaultAspectRatio", "9:16"),
                "layout": "crop",
                "focusX": 50,
                "captionStyle": settings.get("defaultCaptionStyle", "kinetic_amber"),
                "captionPosition": "bottom",
                "fontSizeMult": 1.0,
                "highlightColor": "",
                "burnHookTitle": bool(settings.get("burnHookTitle", True)),
                "words": seg_words,
                "starred": idx == 0,
            })
        if out:
            return sorted(out, key=lambda x: x["score"], reverse=True)

    # 2. If user searched with a prompt query on a transcript offline, do smart keyword match
    if prompt_query and words:
        q_terms = [t for t in re.findall(r"[a-zA-Z0-9]+", prompt_query.lower()) if len(t) > 2]
        if q_terms:
            hits = []
            for i, w in enumerate(words):
                wl = w["word"].lower()
                if any(q in wl for q in q_terms):
                    st = max(0.0, float(w["start"]) - 4.0)
                    en = min(duration, float(w["start"]) + 24.0)
                    if not any(not (en <= s + 5 or st >= e - 5) for s, e in hits):
                        hits.append((st, en))
            if hits:
                results = []
                for idx, (st, en) in enumerate(hits[:4]):
                    seg_words = [w for w in words if float(w["end"]) > st and float(w["start"]) < en]
                    snippet = " ".join(w["word"] for w in seg_words[:18])
                    scored = _score_text_hook(" ".join(w["word"] for w in seg_words), 0.72)
                    results.append({
                        "id": f"clip_{uuid.uuid4().hex[:8]}",
                        "title": f"Match: {prompt_query.strip()[:38]}",
                        "hook": snippet[:72] + ("..." if len(snippet) > 72 else ""),
                        "reason": f"Matched your prompt '{prompt_query}' with clean lead-in framing.",
                        "start": round(st, 2),
                        "end": round(en, 2),
                        "score": scored["score"],
                        "breakdown": scored["breakdown"],
                        "hashtags": ["#shorts", "#highlight", "#clip"],
                        "aspectRatio": settings.get("defaultAspectRatio", "9:16"),
                        "layout": "crop",
                        "focusX": 50,
                        "captionStyle": settings.get("defaultCaptionStyle", "kinetic_amber"),
                        "captionPosition": "bottom",
                        "fontSizeMult": 1.0,
                        "highlightColor": "",
                        "burnHookTitle": bool(settings.get("burnHookTitle", True)),
                        "words": seg_words,
                        "starred": idx == 0,
                    })
                return results

    # 3. Local energy-peak segmentation fallback (zero API keys required!)
    windows = detect_high_energy_windows(peaks, duration, min_sec=min_sec, max_sec=max_sec, max_clips=4)
    results = []
    for idx, (st, en, energy) in enumerate(windows):
        seg_words = [w for w in words if float(w["end"]) > st and float(w["start"]) < en]
        text = " ".join(w["word"] for w in seg_words)
        scored = _score_text_hook(text or title, energy)
        clean_title = (
            " ".join(w["word"] for w in seg_words[:6]).strip(".,!?")
            if seg_words
            else f"{Path(title).stem[:28]} — Peak #{idx + 1}"
        )
        results.append({
            "id": f"clip_{uuid.uuid4().hex[:8]}",
            "title": clean_title or f"Viral Moment #{idx + 1}",
            "hook": (text[:68] + "...") if len(text) > 68 else (text or f"High-energy peak starting at {st:.0f}s"),
            "reason": f"Detected strong audio RMS peak ({int(energy * 100)}% energy) with clean pacing suitable for vertical retention.",
            "start": st,
            "end": en,
            "score": scored["score"],
            "breakdown": scored["breakdown"],
            "hashtags": ["#shorts", "#reels", "#podcastclips"],
            "aspectRatio": settings.get("defaultAspectRatio", "9:16"),
            "layout": "crop",
            "focusX": 50,
            "captionStyle": settings.get("defaultCaptionStyle", "kinetic_amber"),
            "captionPosition": "bottom",
            "fontSizeMult": 1.0,
            "highlightColor": "",
            "burnHookTitle": bool(settings.get("burnHookTitle", True)),
            "words": seg_words,
            "starred": idx == 0,
        })

    return sorted(results, key=lambda x: x["score"], reverse=True)
