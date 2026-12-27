import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPORTS_DIR = DATA_DIR / "exports"
THUMBS_DIR = DATA_DIR / "thumbs"
TMP_DIR = DATA_DIR / "tmp"
DEMO_ASSETS_DIR = DATA_DIR / "demo_assets"

PROJECTS_FILE = DATA_DIR / "projects.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
EXPORTS_FILE = DATA_DIR / "exports.json"

for d in (DATA_DIR, UPLOADS_DIR, EXPORTS_DIR, THUMBS_DIR, TMP_DIR, DEMO_ASSETS_DIR):
    d.mkdir(parents=True, exist_ok=True)

_LOCK = threading.RLock()

DEFAULT_SETTINGS: Dict[str, Any] = {
    "transcriptionProvider": "auto",  # auto | openai | deepgram | local
    "llmProvider": "auto",  # auto | openai | gemini
    "openaiApiKey": "",
    "geminiApiKey": "",
    "deepgramApiKey": "",
    "defaultAspectRatio": "9:16",
    "defaultCaptionStyle": "kinetic_amber",
    "defaultQuality": "1080p",
    "defaultBrandColor": "#e8a838",
    "burnHookTitle": True,
    "autoRemoveSilence": False,
    "clipTargetMin": 20,
    "clipTargetMax": 60,
}


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def get_settings(masked: bool = False) -> Dict[str, Any]:
    with _LOCK:
        stored = _read_json(SETTINGS_FILE, {})
        merged = {**DEFAULT_SETTINGS, **stored}
        if masked:
            out = dict(merged)
            for key in ("openaiApiKey", "geminiApiKey", "deepgramApiKey"):
                val = out.get(key) or ""
                out[f"{key}Set"] = bool(val)
                out[key] = (val[:4] + "..." + val[-4:]) if len(val) > 10 else ("***" if val else "")
            return out
        return merged


def update_settings(patch: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        current = get_settings(masked=False)
        for k, v in patch.items():
            if k not in DEFAULT_SETTINGS:
                continue
            if k in ("openaiApiKey", "geminiApiKey", "deepgramApiKey"):
                # Don't overwrite existing key with masked placeholder
                if isinstance(v, str) and ("..." in v or v == "***"):
                    continue
            current[k] = v
        _write_json(SETTINGS_FILE, current)
        return get_settings(masked=True)


def _normalize_project_paths(p: Dict[str, Any]) -> Dict[str, Any]:
    fp = p.get("filePath")
    if fp and not Path(fp).exists():
        candidate = UPLOADS_DIR / Path(fp).name
        if candidate.exists():
            p["filePath"] = str(candidate)
    tp = p.get("thumbPath")
    if tp and not Path(tp).exists():
        candidate = THUMBS_DIR / Path(tp).name
        if candidate.exists():
            p["thumbPath"] = str(candidate)
    return p


def list_projects() -> List[Dict[str, Any]]:
    with _LOCK:
        projects = [_normalize_project_paths(p) for p in _read_json(PROJECTS_FILE, [])]
        return sorted(projects, key=lambda p: p.get("createdAt", 0), reverse=True)


def get_project(project_id: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        for p in _read_json(PROJECTS_FILE, []):
            if p.get("id") == project_id:
                return _normalize_project_paths(p)
        return None


def upsert_project(project: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        projects = _read_json(PROJECTS_FILE, [])
        idx = next((i for i, p in enumerate(projects) if p.get("id") == project["id"]), None)
        project["updatedAt"] = time.time()
        if idx is None:
            project.setdefault("createdAt", time.time())
            projects.append(project)
        else:
            projects[idx] = project
        _write_json(PROJECTS_FILE, projects)
        return project


def delete_project(project_id: str) -> bool:
    with _LOCK:
        projects = _read_json(PROJECTS_FILE, [])
        target = next((p for p in projects if p.get("id") == project_id), None)
        if not target:
            return False
        remaining = [p for p in projects if p.get("id") != project_id]
        _write_json(PROJECTS_FILE, remaining)

        # Clean up owned files safely inside data dir
        for key in ("filePath", "thumbPath"):
            fp = target.get(key)
            if fp and Path(fp).exists():
                try:
                    resolved = Path(fp).resolve()
                    if str(resolved).startswith(str(DATA_DIR.resolve())):
                        resolved.unlink(missing_ok=True)
                except Exception:
                    pass
        return True


def list_exports() -> List[Dict[str, Any]]:
    with _LOCK:
        exports = _read_json(EXPORTS_FILE, [])
        return sorted(exports, key=lambda e: e.get("createdAt", 0), reverse=True)


def upsert_export(record: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        exports = _read_json(EXPORTS_FILE, [])
        idx = next((i for i, e in enumerate(exports) if e.get("id") == record["id"]), None)
        if idx is None:
            record.setdefault("createdAt", time.time())
            exports.append(record)
        else:
            exports[idx] = record
        _write_json(EXPORTS_FILE, exports)
        return record


def get_export(export_id: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        for e in _read_json(EXPORTS_FILE, []):
            if e.get("id") == export_id:
                return e
        return None
