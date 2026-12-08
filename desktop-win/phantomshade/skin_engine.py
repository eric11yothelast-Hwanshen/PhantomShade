"""Skin Pack engine for PhantomShade (#14-#17, #25, v0.8.0 #31-#34, #39, #42, #44).

Manages built-in animated vector character packs (`assets/skins/`) and user packs
under `%LOCALAPPDATA%/PhantomShade/skins/<pack_name>/skin.json`:
- Standard manifest validation with clear error messages (supports image/svg/sprite/spritesheet/emoji/live2d)
- Built-in 'default' emoji fallback + 4 animated SVG packs (Phantom Ghost, Pixel Cat, Cyber Orb, Light Spirit)
- Library metadata store: search, categories (builtin/custom/favorites), tags, disable/enable, set default
- OOM-safe image/GIF/APNG/WebP/SVG/Sprite Sheet asset inspector + uploader builder
- Agent Reaction Mapping (PreToolUse/Building/Error/Success -> state + sounds/)
- Persona Quotes per character & category (bilingual zh-TW/en, editable)
- Character TTS voice profile sync (voiceName/rate/pitch)
- One-click blank Skin Pack template exporter (annotated skin.json + sample SVG/PNG)
"""
from __future__ import annotations

import base64
import copy
import io
import json
import logging
import os
import random
import re
import shutil
import struct
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Any, Callable

from .config import data_dir
from .tts_engine import DEFAULT_TTS_PROFILE, normalize_tts_profile

log = logging.getLogger(__name__)

STANDARD_STATES: tuple[str, ...] = (
    "idle",
    "thinking",
    "coding",
    "building",
    "listening",
    "processing",
    "error",
    "done",
    "sleeping",
    "dragging",
    "petting",
)

SOUND_EVENTS: tuple[str, ...] = (
    "wake",
    "done",
    "error",
    "approval",
    "petting",
)

AGENT_REACTION_EVENTS: tuple[str, ...] = (
    "PreToolUse",
    "Building",
    "Error",
    "Success",
)

DEFAULT_REACTION_MAP: dict[str, dict[str, str]] = {
    "PreToolUse": {"state": "coding", "sound": ""},
    "Building": {"state": "building", "sound": ""},
    "Error": {"state": "error", "sound": ""},
    "Success": {"state": "done", "sound": ""},
}

PERSONA_CATEGORIES: tuple[str, ...] = (
    "morning",
    "coding",
    "error",
    "idle",
    "petting",
    "shake",
)

DEFAULT_PERSONA_QUOTES: dict[str, dict[str, list[str]]] = {
    "morning": {
        "zh-TW": [
            "早安！PhantomShade 已就緒，今天也一起寫出好程式吧！",
            "新的一天開始了，記得先喝杯水再上工喔～",
            "早安呀！靈能核心穩定運作中。",
        ],
        "en": [
            "Good morning! PhantomShade is ready—let's build something great!",
            "A fresh new day! Grab a glass of water before diving in~",
            "Morning! Energy core calibrated and ready.",
        ],
    },
    "coding": {
        "zh-TW": [
            "專注編碼中～這段架構看起來很俐落！",
            "默默幫你守護每一次存檔與 commit ✨",
            "Keep going！Bug 看到我們都會繞路走！",
        ],
        "en": [
            "Deep in code~ this architecture is looking super clean!",
            "Guarding every save and commit beside you ✨",
            "Keep shipping! Bugs won't stand a chance.",
        ],
    },
    "error": {
        "zh-TW": [
            "遇到小狀況了嗎？深呼吸，我們一起一行一行排查～",
            "別灰心，每個紅字都是通往綠燈的線索！",
            "休息十秒再回頭看，靈感馬上就會出現！",
        ],
        "en": [
            "Hit a snag? Deep breath—let's trace it step by step~",
            "No worries, every red error is a clue toward green!",
            "Take a 10-second breather and the fix will jump right out.",
        ],
    },
    "idle": {
        "zh-TW": [
            "在桌面旁邊安靜待機中，有事隨時點我喔。",
            "悄悄觀察工作進度～需要幫忙說一聲！",
            "記得偶爾眨眨眼、看看遠方讓眼睛休息一下。",
        ],
        "en": [
            "Floating calmly on standby—click or ping me anytime!",
            "Quietly watching over your workspace~",
            "Remember to blink and rest your eyes once in a while.",
        ],
    },
    "petting": {
        "zh-TW": [
            "嘿嘿，摸頭好癢又好舒服！✨",
            "心情能量加滿了，繼續陪你衝刺！💙",
            "開心到快飄出邊框啦～",
        ],
        "en": [
            "Hehe, that tickles! ✨",
            "Energy recharged! Ready to code! ⚡",
            "Floating 2cm higher from happiness! 🌟",
        ],
    },
    "shake": {
        "zh-TW": [
            "哇哇哇！晃太快要頭暈了啦～",
            "地震警報？！抓緊桌面中！",
            "輕一點嘛～轉得我都看到星星了！",
        ],
        "en": [
            "Whoa whoa! Getting dizzy from that shake~",
            "Earthquake?! Holding onto the taskbar!",
            "Easy there—I'm seeing stars!",
        ],
    },
}

SUPPORTED_IMAGE_EXTS: frozenset[str] = frozenset({
    ".png", ".webp", ".svg", ".gif", ".apng", ".jpg", ".jpeg",
})

SUPPORTED_SOUND_EXTS: frozenset[str] = frozenset({
    ".wav", ".mp3", ".ogg",
})

MAX_ASSET_BYTES = 2 * 1024 * 1024  # 2 MB per asset / pack budget guard
MAX_DECODE_PREVIEW_PX = 512

_SAFE_PACK_ID_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_DANGEROUS_SVG_RE = re.compile(r"<\s*script\b|javascript:|on[a-z]+\s*=", re.IGNORECASE)


class SkinValidationError(ValueError):
    """Raised when a skin.json manifest or skin pack archive is invalid."""


def default_builtin_skins_dir() -> Path:
    """Resolve bundled `assets/skins/` directory in both dev and PyInstaller frozen builds."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cand = Path(meipass) / "assets" / "skins"
            if cand.is_dir():
                return cand
    return Path(__file__).resolve().parent.parent / "assets" / "skins"


def builtin_default_manifest() -> dict[str, Any]:
    """Built-in 'default' skin pack wrapping the classic Ghost emoji + CSS look."""
    return {
        "name": "Default Ghost",
        "nameI18n": {"en": "Default Ghost", "zh-TW": "經典幽靈 (Emoji)"},
        "author": "PhantomShade",
        "version": "1.0.0",
        "category": "builtin",
        "tags": ["builtin", "emoji", "classic"],
        "preview": "👻",
        "defaults": {
            "scale": 1.0,
            "glowColor": "",
        },
        "states": {
            "idle":       {"type": "emoji", "emoji": "👻", "glow": "#60a5fa", "animation": "float"},
            "thinking":   {"type": "emoji", "emoji": "🤔", "glow": "#fbbf24", "animation": "float-fast"},
            "coding":     {"type": "emoji", "emoji": "👻", "glow": "#34d399", "animation": "float"},
            "building":   {"type": "emoji", "emoji": "⚙️", "glow": "#fb923c", "animation": "float-rapid"},
            "listening":  {"type": "emoji", "emoji": "👂", "glow": "#22d3ee", "animation": "float-med"},
            "processing": {"type": "emoji", "emoji": "✨", "glow": "#f472b6", "animation": "float-fast"},
            "error":      {"type": "emoji", "emoji": "😵", "glow": "#f87171", "animation": "shake"},
            "done":       {"type": "emoji", "emoji": "🎉", "glow": "#a78bfa", "animation": "float"},
            "sleeping":   {"type": "emoji", "emoji": "😴", "glow": "#818cf8", "animation": "sleep"},
            "dragging":   {"type": "emoji", "emoji": "😆", "glow": "#38bdf8", "animation": "none"},
            "petting":    {"type": "emoji", "emoji": "🥰", "glow": "#f472b6", "animation": "bounce"},
        },
        "reactions": copy.deepcopy(DEFAULT_REACTION_MAP),
        "sounds": {},
        "persona": {"quotes": copy.deepcopy(DEFAULT_PERSONA_QUOTES)},
        "voice": {"ttsProfile": dict(DEFAULT_TTS_PROFILE)},
    }


def sanitize_pack_id(raw: str) -> str:
    """Turn a folder/pack name into a safe single-segment directory ID."""
    cleaned = _SAFE_PACK_ID_RE.sub("-", (raw or "").strip()).strip(".-")
    if not cleaned or cleaned.lower() == "default":
        return "custom-skin"
    return cleaned[:64]


def _is_safe_relpath(rel: str) -> bool:
    if not isinstance(rel, str) or not rel.strip():
        return False
    p = Path(rel)
    if p.is_absolute():
        return False
    norm = os.path.normpath(rel).replace("\\", "/")
    if norm.startswith("../") or norm == ".." or "/../" in norm:
        return False
    return True


def _resolve_file_path(pack_dir: Path | None, rel: str) -> Path | None:
    if pack_dir is None or not _is_safe_relpath(rel):
        return None
    target = (pack_dir / rel).resolve()
    try:
        target.relative_to(pack_dir.resolve())
    except ValueError:
        return None
    if not target.is_file():
        return None
    return target


def _resolve_file_uri(pack_dir: Path | None, rel: str) -> str | None:
    target = _resolve_file_path(pack_dir, rel)
    return target.as_uri() if target is not None else None


def _file_to_data_url(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    try:
        raw = path.read_bytes()
        if not raw or len(raw) > MAX_ASSET_BYTES:
            return None
        ext = path.suffix.lower()
        mime_map = {
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".apng": "image/apng",
            ".webp": "image/webp",
            ".gif": "image/gif",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }
        mime = mime_map.get(ext)
        if not mime:
            return None
        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    except Exception:
        return None


def _normalize_tags(raw: Any) -> list[str]:
    if isinstance(raw, str):
        items = [x.strip() for x in raw.split(",")]
    elif isinstance(raw, list):
        items = [str(x or "").strip() for x in raw]
    else:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for it in items:
        clean = it[:24]
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            out.append(clean)
        if len(out) >= 16:
            break
    return out


def _normalize_reactions(raw: Any) -> dict[str, dict[str, str]]:
    out = copy.deepcopy(DEFAULT_REACTION_MAP)
    if not isinstance(raw, dict):
        return out
    for ev_key, val in raw.items():
        if not isinstance(ev_key, str) or ev_key.startswith("_") or not ev_key.strip():
            continue
        ev = ev_key.strip()
        if isinstance(val, str):
            out[ev] = {"state": val.strip() or "idle", "sound": ""}
            continue
        if not isinstance(val, dict):
            raise SkinValidationError(f"reactions.{ev}: must be an object or state name string")
        state = str(val.get("state") or "idle").strip() or "idle"
        sound = str(val.get("sound") or "").strip()
        if sound:
            if not _is_safe_relpath(sound):
                raise SkinValidationError(f"reactions.{ev}.sound: must be a safe relative path")
            ext = Path(sound).suffix.lower()
            if ext not in SUPPORTED_SOUND_EXTS:
                raise SkinValidationError(
                    f"reactions.{ev}.sound: unsupported extension '{ext}'"
                )
        out[ev] = {"state": state, "sound": sound}
    return out


def _normalize_persona_quotes(raw_persona: Any) -> dict[str, dict[str, list[str]]]:
    out: dict[str, dict[str, list[str]]] = copy.deepcopy(DEFAULT_PERSONA_QUOTES)
    if not isinstance(raw_persona, dict):
        return out
    raw_quotes = raw_persona.get("quotes") if "quotes" in raw_persona else raw_persona
    if not isinstance(raw_quotes, dict):
        return out
    for cat, val in raw_quotes.items():
        if not isinstance(cat, str) or cat.startswith("_") or not cat.strip():
            continue
        ckey = cat.strip()
        bucket = out.setdefault(ckey, {"zh-TW": [], "en": []})
        if isinstance(val, list):
            clean = [str(x).strip()[:240] for x in val if str(x or "").strip()]
            if clean:
                bucket["zh-TW"] = list(clean)
                bucket["en"] = list(clean)
        elif isinstance(val, dict):
            for loc_key in ("zh-TW", "en"):
                loc_vals = val.get(loc_key)
                if isinstance(loc_vals, list):
                    clean = [str(x).strip()[:240] for x in loc_vals if str(x or "").strip()]
                    if clean:
                        bucket[loc_key] = clean
    return out


def _normalize_state_entry(
    state_name: str,
    raw: Any,
    pack_dir: Path | None = None,
) -> dict[str, Any]:
    """Validate and normalize a single state entry in skin.json."""
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            raise SkinValidationError(f"states.{state_name}: asset string cannot be empty")
        ext = Path(s).suffix.lower()
        if ext == ".svg":
            raw = {"type": "svg", "src": s}
        elif ext in SUPPORTED_IMAGE_EXTS:
            raw = {"type": "image", "src": s}
        else:
            raw = {"type": "emoji", "emoji": s}

    if not isinstance(raw, dict):
        raise SkinValidationError(
            f"states.{state_name}: must be a string or object, got {type(raw).__name__}"
        )

    entry = dict(raw)
    stype = entry.get("type")
    if not stype:
        if "sheet" in entry:
            stype = "spritesheet"
        elif "emoji" in entry:
            stype = "emoji"
        elif "src" in entry or "file" in entry:
            src_hint = str(entry.get("src") or entry.get("file") or "")
            stype = "svg" if Path(src_hint).suffix.lower() == ".svg" else "image"
        elif "model" in entry:
            stype = "live2d"
        else:
            raise SkinValidationError(
                f"states.{state_name}: cannot infer type (provide 'type', 'src', 'sheet', or 'emoji')"
            )

    if stype not in ("emoji", "image", "svg", "sprite", "spritesheet", "live2d"):
        raise SkinValidationError(f"states.{state_name}: unsupported type '{stype}'")

    if stype == "emoji":
        emoji = entry.get("emoji")
        if not isinstance(emoji, str) or not emoji.strip():
            raise SkinValidationError(f"states.{state_name}: emoji mode requires non-empty 'emoji' string")
        return {
            "type": "emoji",
            "emoji": emoji.strip(),
            "glow": str(entry.get("glow", "")),
            "animation": str(entry.get("animation", "float")),
        }

    if stype in ("image", "svg"):
        src = entry.get("src") or entry.get("file")
        if not isinstance(src, str) or not _is_safe_relpath(src):
            raise SkinValidationError(f"states.{state_name}: {stype} mode requires valid relative 'src' path")
        ext = Path(src).suffix.lower()
        if ext not in SUPPORTED_IMAGE_EXTS:
            raise SkinValidationError(
                f"states.{state_name}: unsupported image extension '{ext}' (allowed: {sorted(SUPPORTED_IMAGE_EXTS)})"
            )
        if stype == "svg" and ext != ".svg":
            raise SkinValidationError(f"states.{state_name}: svg mode requires a .svg file, got '{ext}'")
        resolved_path = _resolve_file_path(pack_dir, src)
        out: dict[str, Any] = {
            # Render SVG via image channel in existing ui/pet.js while preserving declaredType="svg"
            "type": "image",
            "declaredType": stype,
            "format": "svg" if ext == ".svg" else ext.lstrip("."),
            "src": src,
            "url": resolved_path.as_uri() if resolved_path else None,
            "glow": str(entry.get("glow", "")),
            "animation": str(entry.get("animation", "float")),
        }
        if ext == ".svg" and resolved_path is not None:
            data_url = _file_to_data_url(resolved_path)
            if data_url:
                out["dataUrl"] = data_url
        if "fps" in entry:
            try:
                fps = float(entry["fps"])
                if fps <= 0:
                    raise ValueError
                out["fps"] = fps
            except (TypeError, ValueError):
                raise SkinValidationError(f"states.{state_name}: 'fps' must be a positive number")
        return out

    if stype in ("spritesheet", "sprite"):
        sheet = entry.get("sheet") or entry.get("src")
        if not isinstance(sheet, str) or not _is_safe_relpath(sheet):
            raise SkinValidationError(f"states.{state_name}: spritesheet requires valid relative 'sheet' path")
        ext = Path(sheet).suffix.lower()
        if ext not in SUPPORTED_IMAGE_EXTS:
            raise SkinValidationError(f"states.{state_name}: unsupported sheet extension '{ext}'")
        for dim_key in ("frameW", "frameH"):
            val = entry.get(dim_key)
            if not isinstance(val, int) or isinstance(val, bool) or val <= 0:
                raise SkinValidationError(f"states.{state_name}: '{dim_key}' must be a positive integer")
        fps_raw = entry.get("fps", 12)
        if isinstance(fps_raw, bool) or not isinstance(fps_raw, (int, float)) or fps_raw <= 0:
            raise SkinValidationError(f"states.{state_name}: 'fps' must be a positive number")
        loop_raw = entry.get("loopCount", 0)
        if isinstance(loop_raw, bool) or not isinstance(loop_raw, int) or loop_raw < 0:
            raise SkinValidationError(f"states.{state_name}: 'loopCount' must be a non-negative integer")
        frames_raw = entry.get("frames", 0)
        if isinstance(frames_raw, bool) or not isinstance(frames_raw, int) or frames_raw < 0:
            raise SkinValidationError(f"states.{state_name}: 'frames' must be a non-negative integer")
        row_raw = entry.get("row", 0)
        if isinstance(row_raw, bool) or not isinstance(row_raw, int) or row_raw < 0:
            raise SkinValidationError(f"states.{state_name}: 'row' must be a non-negative integer")
        return {
            "type": "spritesheet",
            "declaredType": stype,
            "sheet": sheet,
            "url": _resolve_file_uri(pack_dir, sheet),
            "frameW": entry["frameW"],
            "frameH": entry["frameH"],
            "fps": float(fps_raw),
            "loopCount": loop_raw,
            "frames": frames_raw,
            "row": row_raw,
            "glow": str(entry.get("glow", "")),
            "animation": str(entry.get("animation", "none")),
        }

    # live2d placeholder
    model = entry.get("model", "")
    if model and not _is_safe_relpath(str(model)):
        raise SkinValidationError(f"states.{state_name}: live2d 'model' must be a safe relative path")
    return {
        "type": "live2d",
        "model": str(model),
        "url": _resolve_file_uri(pack_dir, str(model)) if model else None,
        "motion": str(entry.get("motion", state_name)),
    }


def validate_skin_manifest(
    data: Any,
    pack_dir: Path | None = None,
) -> dict[str, Any]:
    """Validate skin.json dict and return a normalized manifest.

    Raises SkinValidationError with a descriptive message on any schema violation.
    """
    if not isinstance(data, dict):
        raise SkinValidationError("skin.json root must be a JSON object")

    for req in ("name", "author", "version"):
        val = data.get(req)
        if not isinstance(val, str) or not val.strip():
            raise SkinValidationError(f"Missing or invalid required field '{req}' (must be non-empty string)")

    raw_states = data.get("states")
    if not isinstance(raw_states, dict) or not raw_states:
        raise SkinValidationError("Missing or invalid required field 'states' (must be non-empty object)")

    states: dict[str, dict[str, Any]] = {}
    for st_name, st_val in raw_states.items():
        if not isinstance(st_name, str) or not st_name.strip():
            raise SkinValidationError("State key in 'states' must be a non-empty string")
        if st_name.startswith("_"):
            continue
        states[st_name.strip()] = _normalize_state_entry(st_name.strip(), st_val, pack_dir)

    if "idle" not in states:
        raise SkinValidationError("'states' must define at least the 'idle' state")

    # Optional preview
    preview = data.get("preview", "")
    if preview is None:
        preview = ""
    if not isinstance(preview, str):
        raise SkinValidationError("'preview' must be a string")
    preview_url = None
    preview_data_url = None
    preview_ext = Path(preview).suffix.lower() if preview else ""
    if preview and preview_ext in SUPPORTED_IMAGE_EXTS:
        if not _is_safe_relpath(preview):
            raise SkinValidationError("'preview' path must be a safe relative path")
        p_path = _resolve_file_path(pack_dir, preview)
        preview_url = p_path.as_uri() if p_path else None
        if preview_ext == ".svg" and p_path is not None:
            preview_data_url = _file_to_data_url(p_path)

    # Optional sounds
    raw_sounds = data.get("sounds")
    if raw_sounds is None:
        raw_sounds = {}
    if not isinstance(raw_sounds, dict):
        raise SkinValidationError("'sounds' must be an object mapping event names to audio file paths")
    sounds: dict[str, str] = {}
    for ev_name, rel_path in raw_sounds.items():
        if not isinstance(ev_name, str) or not ev_name.strip():
            raise SkinValidationError("Sound event key must be a non-empty string")
        if ev_name.startswith("_"):
            continue
        if not isinstance(rel_path, str) or not _is_safe_relpath(rel_path):
            raise SkinValidationError(f"sounds.{ev_name}: must be a safe relative path")
        ext = Path(rel_path).suffix.lower()
        if ext not in SUPPORTED_SOUND_EXTS:
            raise SkinValidationError(
                f"sounds.{ev_name}: unsupported audio extension '{ext}' (allowed: {sorted(SUPPORTED_SOUND_EXTS)})"
            )
        sounds[ev_name.strip()] = rel_path

    # Optional defaults
    raw_defaults = data.get("defaults")
    if raw_defaults is None:
        raw_defaults = {}
    if not isinstance(raw_defaults, dict):
        raise SkinValidationError("'defaults' must be an object")

    # Optional Live2D placeholder (#16)
    raw_live2d = data.get("live2d")
    live2d: dict[str, Any] | None = None
    if raw_live2d is not None:
        if not isinstance(raw_live2d, dict):
            raise SkinValidationError("'live2d' must be an object (e.g. {\"model\": \"model.model3.json\"})")
        model_path = raw_live2d.get("model", "")
        if not isinstance(model_path, str) or not _is_safe_relpath(model_path):
            raise SkinValidationError("live2d.model must be a safe relative path")
        live2d = {
            "model": model_path,
            "url": _resolve_file_uri(pack_dir, model_path),
        }

    # Optional v0.8.0 metadata: nameI18n, category, tags, reactions, persona, voice
    raw_i18n = data.get("nameI18n")
    name_i18n: dict[str, str] = {}
    if isinstance(raw_i18n, dict):
        for lk, lv in raw_i18n.items():
            if isinstance(lk, str) and isinstance(lv, str) and lv.strip():
                name_i18n[lk.strip()] = lv.strip()

    raw_cat = str(data.get("category") or "custom").strip().lower()
    category = raw_cat if raw_cat in ("builtin", "custom") else "custom"
    tags = _normalize_tags(data.get("tags"))
    reactions = _normalize_reactions(data.get("reactions"))
    persona_quotes = _normalize_persona_quotes(data.get("persona"))
    raw_voice = data.get("voice") if isinstance(data.get("voice"), dict) else {}
    tts_profile = normalize_tts_profile(raw_voice.get("ttsProfile"))

    return {
        "name": data["name"].strip(),
        "nameI18n": name_i18n,
        "author": data["author"].strip(),
        "version": data["version"].strip(),
        "category": category,
        "tags": tags,
        "preview": preview,
        "previewUrl": preview_url,
        "previewDataUrl": preview_data_url,
        "previewFormat": preview_ext.lstrip(".") if preview_ext else "emoji",
        "states": states,
        "sounds": sounds,
        "defaults": {k: v for k, v in raw_defaults.items() if not str(k).startswith("_")},
        "live2d": live2d,
        "reactions": reactions,
        "persona": {"quotes": persona_quotes},
        "voice": {"ttsProfile": tts_profile},
    }


def compute_sprite_frame(
    elapsed_ms: float,
    frame_count: int,
    fps: float,
    loop_count: int = 0,
) -> int:
    """Pure-logic sprite sheet frame index calculator (#16).

    - frame_count <= 1 or fps <= 0 -> returns 0
    - loop_count == 0 -> infinite looping
    - loop_count > 0 -> clamps to last frame (frame_count - 1) after loop_count cycles
    """
    if frame_count <= 1 or fps <= 0 or elapsed_ms <= 0:
        return 0
    total_frames = int((elapsed_ms / 1000.0) * fps)
    if loop_count > 0:
        max_steps = loop_count * frame_count
        if total_frames >= max_steps:
            return frame_count - 1
    return total_frames % frame_count


def _detect_apng(raw: bytes) -> bool:
    """Return True if PNG bytes contain an `acTL` animation control chunk before `IDAT`."""
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    pos = 8
    limit = min(len(raw), 64 * 1024)
    while pos + 8 <= limit:
        try:
            length = struct.unpack(">I", raw[pos:pos + 4])[0]
            ctype = raw[pos + 4:pos + 8]
        except struct.error:
            return False
        if ctype == b"acTL":
            return True
        if ctype == b"IDAT" or ctype == b"IEND":
            return False
        pos += 12 + length
    return False


def inspect_image_asset(
    source: str | Path | bytes,
    filename: str = "",
    max_bytes: int = MAX_ASSET_BYTES,
) -> dict[str, Any]:
    """Validate and inspect a PNG/WebP/SVG/GIF/APNG/JPEG/Sprite Sheet asset safely (#33).

    Uses Pillow header/verify + bounded downsampling (<= 512px) inspired by
    AssistantAvatarHelper's OOM-safe pattern so corrupt files return inline errors
    instead of crashing or rendering blank.
    """
    raw: bytes
    name = filename
    if isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
        name = name or "upload.png"
    else:
        p = Path(source)
        name = name or p.name
        if not p.is_file():
            return {"ok": False, "error": f"Asset file not found: {p}"}
        try:
            raw = p.read_bytes()
        except Exception as exc:
            return {"ok": False, "error": f"Failed to read asset: {exc}"}

    if not raw:
        return {"ok": False, "error": "Asset file is empty"}
    if len(raw) > max_bytes:
        return {"ok": False, "error": f"Asset exceeds {max_bytes // (1024 * 1024)} MB limit"}

    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED_IMAGE_EXTS:
        return {
            "ok": False,
            "error": f"Unsupported file extension '{ext or 'none'}' (allowed: {sorted(SUPPORTED_IMAGE_EXTS)})",
        }

    # SVG validation (XML well-formed + XSS guard)
    if ext == ".svg":
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return {"ok": False, "error": "SVG must be valid UTF-8 text"}
        if _DANGEROUS_SVG_RE.search(text):
            return {"ok": False, "error": "SVG rejected: script tags or inline event handlers are disallowed"}
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            return {"ok": False, "error": f"Corrupt or invalid SVG XML: {exc}"}
        if not str(root.tag).lower().endswith("svg"):
            return {"ok": False, "error": "Invalid SVG root element"}
        data_url = f"data:image/svg+xml;base64,{base64.b64encode(raw).decode('ascii')}"
        return {
            "ok": True,
            "format": "svg",
            "ext": ext,
            "filename": Path(name).name,
            "bytes": len(raw),
            "width": 192,
            "height": 192,
            "animated": "<animate" in text or "@keyframes" in text,
            "frames": 1,
            "suggestSpritesheet": False,
            "suggestedFrameW": 0,
            "suggestedFrameH": 0,
            "suggestedFrames": 0,
            "dataUrl": data_url,
            "svgText": text,
        }

    # Binary raster inspection (PNG / APNG / GIF / WebP / JPEG)
    try:
        from PIL import Image, ImageOps
    except ImportError:
        # Minimal header check fallback when Pillow is absent
        sig_ok = (
            (ext in (".png", ".apng") and raw.startswith(b"\x89PNG\r\n\x1a\n"))
            or (ext == ".gif" and raw[:6] in (b"GIF87a", b"GIF89a"))
            or (ext == ".webp" and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
            or (ext in (".jpg", ".jpeg") and raw.startswith(b"\xff\xd8"))
        )
        if not sig_ok:
            return {"ok": False, "error": f"Corrupt or invalid {ext} image header"}
        mime = "image/apng" if ext == ".apng" else f"image/{'jpeg' if ext == '.jpg' else ext.lstrip('.')}"
        return {
            "ok": True,
            "format": ext.lstrip("."),
            "ext": ext,
            "filename": Path(name).name,
            "bytes": len(raw),
            "width": 192,
            "height": 192,
            "animated": ext in (".gif", ".apng"),
            "frames": 1,
            "suggestSpritesheet": False,
            "suggestedFrameW": 0,
            "suggestedFrameH": 0,
            "suggestedFrames": 0,
            "dataUrl": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}",
        }

    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.verify()
    except Exception as exc:
        return {"ok": False, "error": f"Corrupt or unreadable image ({ext}): {exc}"}

    try:
        with Image.open(io.BytesIO(raw)) as im:
            w, h = im.size
            if w <= 0 or h <= 0 or w > 8192 or h > 8192:
                return {"ok": False, "error": f"Image dimensions out of bounds: {w}x{h}"}
            n_frames = int(getattr(im, "n_frames", 1) or 1)
            is_animated = bool(getattr(im, "is_animated", False) or n_frames > 1)
            if ext in (".png", ".apng") and _detect_apng(raw):
                is_animated = True

            suggest_sheet = (not is_animated) and w >= h * 2 and h >= 16 and (w % h == 0)
            suggested_frames = (w // h) if suggest_sheet else 0

            # Preserve original bytes for animated images/sheets so animations keep playing
            mime = {
                ".png": "image/apng" if is_animated and _detect_apng(raw) else "image/png",
                ".apng": "image/apng",
                ".gif": "image/gif",
                ".webp": "image/webp",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
            }.get(ext, "image/png")

            if not is_animated and not suggest_sheet and max(w, h) > MAX_DECODE_PREVIEW_PX:
                fixed = ImageOps.exif_transpose(im)
                fixed.thumbnail((MAX_DECODE_PREVIEW_PX, MAX_DECODE_PREVIEW_PX), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                fixed.save(buf, format="PNG")
                preview_bytes = buf.getvalue()
                mime = "image/png"
            else:
                preview_bytes = raw

            data_url = f"data:{mime};base64,{base64.b64encode(preview_bytes).decode('ascii')}"
            fmt = "apng" if (ext == ".apng" or (ext == ".png" and is_animated)) else ext.lstrip(".")
            return {
                "ok": True,
                "format": fmt,
                "ext": ext,
                "filename": Path(name).name,
                "bytes": len(raw),
                "width": int(w),
                "height": int(h),
                "animated": is_animated,
                "frames": n_frames,
                "suggestSpritesheet": suggest_sheet,
                "suggestedFrameW": int(h) if suggest_sheet else 0,
                "suggestedFrameH": int(h) if suggest_sheet else 0,
                "suggestedFrames": int(suggested_frames),
                "dataUrl": data_url,
            }
    except Exception as exc:
        return {"ok": False, "error": f"Failed decoding image ({ext}): {exc}"}


def filter_skins(
    skins: list[dict[str, Any]],
    category: str = "all",
    query: str = "",
    tag: str = "",
    include_disabled: bool = True,
) -> list[dict[str, Any]]:
    """Pure filter helper for Skin Gallery (#32)."""
    cat = str(category or "all").strip().lower()
    q = str(query or "").strip().lower()
    t = str(tag or "").strip().lower()

    out: list[dict[str, Any]] = []
    for item in skins:
        if not include_disabled and item.get("disabled"):
            continue
        is_builtin = bool(item.get("builtin"))
        if cat == "builtin" and not is_builtin:
            continue
        if cat == "custom" and is_builtin:
            continue
        if cat in ("favorites", "favorite", "fav") and not item.get("favorite"):
            continue

        tags_low = [str(x).lower() for x in (item.get("tags") or [])]
        if t and t not in tags_low:
            continue

        if q:
            i18n_vals = " ".join(str(v) for v in (item.get("nameI18n") or {}).values())
            haystack = " ".join([
                str(item.get("id", "")),
                str(item.get("name", "")),
                str(item.get("author", "")),
                i18n_vals,
                " ".join(tags_low),
            ]).lower()
            if q not in haystack:
                continue
        out.append(item)
    return out


def _make_sample_sprite_png(frame_w: int = 48, frame_h: int = 48, frames: int = 4) -> bytes:
    """Generate a tiny valid 4-frame RGBA PNG sprite strip using pure stdlib zlib/struct."""
    width = frame_w * frames
    height = frame_h
    colors = [
        (167, 139, 250, 255),
        (56, 189, 248, 255),
        (52, 211, 153, 255),
        (244, 114, 182, 255),
    ]
    rows: list[bytes] = []
    cx_local = frame_w / 2.0
    cy_local = frame_h / 2.0
    r_outer = frame_w * 0.34
    for y in range(height):
        row = bytearray([0])  # PNG filter type 0
        dy = y - cy_local
        for f_idx in range(frames):
            col = colors[f_idx % len(colors)]
            bob = -3.0 if (f_idx % 2 == 1) else 0.0
            for x in range(frame_w):
                dx = x - cx_local
                dist2 = dx * dx + (dy - bob) * (dy - bob)
                if dist2 <= r_outer * r_outer:
                    # Eye cutouts
                    in_left_eye = abs(x - (cx_local - 6)) <= 2 and abs(y - (cy_local + bob - 3)) <= 3
                    in_right_eye = abs(x - (cx_local + 6)) <= 2 and abs(y - (cy_local + bob - 3)) <= 3
                    if in_left_eye or in_right_eye:
                        row.extend((15, 23, 42, 255))
                    else:
                        row.extend(col)
                else:
                    row.extend((0, 0, 0, 0))
        rows.append(bytes(row))

    raw_data = zlib.compress(b"".join(rows), level=6)

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", raw_data) + _chunk(b"IEND", b"")


def _sample_template_svg(title: str, color: str, badge_svg: str = "") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 192 192" width="192" height="192">\n'
        '  <style>\n'
        '    @keyframes bob { 0%,100% { transform: translateY(0px); } 50% { transform: translateY(-5px); } }\n'
        '    .body { animation: bob 2.6s ease-in-out infinite; }\n'
        '  </style>\n'
        '  <g class="body">\n'
        f'    <circle cx="96" cy="98" r="50" fill="{color}" stroke="#e2e8f0" stroke-width="3"/>\n'
        '    <g class="pet-eye" data-gaze="eye">\n'
        '      <circle cx="80" cy="90" r="8" fill="#0f172a"/>\n'
        '      <circle cx="112" cy="90" r="8" fill="#0f172a"/>\n'
        '      <g class="pet-pupil" data-gaze="pupil">\n'
        '        <circle cx="81" cy="89" r="3" fill="#ffffff"/>\n'
        '        <circle cx="113" cy="89" r="3" fill="#ffffff"/>\n'
        '      </g>\n'
        '    </g>\n'
        '    <path d="M88 106 Q96 112 104 106" fill="none" stroke="#0f172a" stroke-width="3" stroke-linecap="round"/>\n'
        f'    {badge_svg}\n'
        '  </g>\n'
        f'  <!-- {title} -->\n'
        '</svg>\n'
    )


def export_skin_template(
    target_dir: str | Path,
    pack_name: str = "My Custom Pet",
) -> dict[str, Any]:
    """Export an annotated blank skin pack template folder with sample SVG & PNG strip (#44)."""
    base_dir = Path(target_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    slug = sanitize_pack_id(pack_name)
    dest = base_dir / f"{slug}-template"
    idx = 2
    while dest.exists():
        dest = base_dir / f"{slug}-template-{idx}"
        idx += 1

    dest.mkdir(parents=True, exist_ok=True)
    (dest / "sounds").mkdir(exist_ok=True)

    sample_svgs = {
        "idle.svg": _sample_template_svg("Idle breathing sample", "#a78bfa"),
        "thinking.svg": _sample_template_svg("Thinking sample", "#fbbf24", '<circle cx="148" cy="44" r="7" fill="#fde68a"/>'),
        "coding.svg": _sample_template_svg("Coding sample", "#34d399", '<text x="96" y="132" text-anchor="middle" font-size="14" fill="#0f172a">&lt;/&gt;</text>'),
        "building.svg": _sample_template_svg("Building sample", "#fb923c"),
        "error.svg": _sample_template_svg("Error sample", "#f87171"),
        "sleeping.svg": _sample_template_svg("Sleeping sample", "#818cf8"),
    }
    for fname, content in sample_svgs.items():
        (dest / fname).write_text(content, encoding="utf-8")

    (dest / "sample_sprite.png").write_bytes(_make_sample_sprite_png(48, 48, 4))

    manifest = {
        "_comment_overview": "PhantomShade Skin Pack Template (v0.8.0) — edit fields below and import folder or zip in Skin Studio.",
        "name": pack_name.strip() or "My Custom Pet",
        "nameI18n": {
            "en": pack_name.strip() or "My Custom Pet",
            "zh-TW": "我的自訂桌寵",
        },
        "author": "Your Name",
        "version": "1.0.0",
        "category": "custom",
        "tags": ["custom", "template"],
        "_comment_preview": "Relative path to icon/preview image shown in the Skin Studio gallery card.",
        "preview": "idle.svg",
        "_comment_defaults": "Default scale (0.5..2.5) and hex glowColor (#RRGGBB or empty for auto).",
        "defaults": {
            "scale": 1.0,
            "glowColor": "#a78bfa",
        },
        "_comment_states": "Map pet states (idle required; thinking/coding/building/listening/processing/error/done/sleeping/dragging/petting optional; missing states fall back to idle). Types: svg | image | spritesheet | emoji.",
        "states": {
            "idle": {"type": "svg", "src": "idle.svg", "glow": "#60a5fa", "animation": "float"},
            "thinking": {"type": "svg", "src": "thinking.svg", "glow": "#fbbf24", "animation": "float-fast"},
            "coding": {"type": "svg", "src": "coding.svg", "glow": "#34d399", "animation": "float"},
            "building": {"type": "svg", "src": "building.svg", "glow": "#fb923c", "animation": "float-rapid"},
            "listening": {"type": "sprite", "sheet": "sample_sprite.png", "frameW": 48, "frameH": 48, "frames": 4, "fps": 8, "loopCount": 0, "glow": "#22d3ee"},
            "error": {"type": "svg", "src": "error.svg", "glow": "#f87171", "animation": "shake"},
            "done": {"type": "svg", "src": "idle.svg", "glow": "#a78bfa", "animation": "bounce"},
            "sleeping": {"type": "svg", "src": "sleeping.svg", "glow": "#818cf8", "animation": "sleep"},
        },
        "_comment_reactions": "Map AI Agent hook events (PreToolUse / Building / Error / Success) to a state + optional sounds/*.wav|mp3|ogg file.",
        "reactions": {
            "PreToolUse": {"state": "coding", "sound": ""},
            "Building": {"state": "building", "sound": ""},
            "Error": {"state": "error", "sound": ""},
            "Success": {"state": "done", "sound": ""},
        },
        "_comment_sounds": "Optional event sound files under sounds/ (e.g. wake/done/error/approval/petting). Missing files are silently skipped.",
        "sounds": {},
        "_comment_persona": "Optional character quotes by category (morning/coding/error/idle/petting/shake) in zh-TW and en.",
        "persona": {
            "quotes": {
                "morning": {
                    "zh-TW": ["早安！自訂角色包已就緒！"],
                    "en": ["Good morning! Custom skin pack ready!"],
                },
                "coding": {
                    "zh-TW": ["一起寫出超棒的程式碼吧！"],
                    "en": ["Let's write awesome code together!"],
                },
                "error": {
                    "zh-TW": ["慢慢排查，很快就會修好！"],
                    "en": ["Step by step—we'll fix this soon!"],
                },
                "idle": {
                    "zh-TW": ["待機呼吸中～"],
                    "en": ["Breathing softly on standby~"],
                },
            }
        },
        "_comment_voice": "Optional character TTS voice profile (voiceName empty = system default; rate/pitch in 0.5..2.0).",
        "voice": {
            "ttsProfile": {
                "voiceName": "",
                "rate": 1.0,
                "pitch": 1.0,
            }
        },
    }
    (dest / "skin.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (dest / "README_TEMPLATE.txt").write_text(
        "PhantomShade Skin Pack Template / 皮膚包製作範本\n"
        "================================================\n\n"
        "[zh-TW]\n"
        "1. 編輯 skin.json：修改 name / author / tags，並替換各狀態的 SVG、PNG/GIF/WebP 或 Sprite Sheet。\n"
        "2. 建議圖片大小 <= 2 MB，支援 .svg / .png / .apng / .gif / .webp / .jpg。\n"
        "3. SVG 若加上 <g class=\"pet-pupil\" data-gaze=\"pupil\">，桌寵即可自動追蹤滑鼠注視 (±12°)。\n"
        "4. 音效檔（.wav/.mp3/.ogg）請放進 sounds/ 資料夾並在 reactions 或 sounds 設定相對路徑。\n"
        "5. 完成後直接在「皮膚工坊 -> 匯入資料夾」或壓縮為 .zip 匯入即可。\n\n"
        "[EN]\n"
        "1. Edit skin.json: customize name / author / tags and swap SVG, PNG/GIF/WebP, or Sprite Sheet assets.\n"
        "2. Keep individual assets <= 2 MB (.svg, .png, .apng, .gif, .webp, .jpg supported).\n"
        "3. Include <g class=\"pet-pupil\" data-gaze=\"pupil\"> in SVGs to enable +/-12 deg cursor eye tracking.\n"
        "4. Put optional .wav/.mp3/.ogg files in sounds/ and reference them in reactions or sounds.\n"
        "5. Import this folder directly (or zip it) inside Skin Studio.\n",
        encoding="utf-8",
    )
    (dest / "sounds" / "README.txt").write_text(
        "Place optional .wav, .mp3, or .ogg sound effects here and link them in skin.json.\n",
        encoding="utf-8",
    )

    files = sorted(str(p.relative_to(dest)).replace("\\", "/") for p in dest.rglob("*") if p.is_file())
    return {
        "ok": True,
        "path": str(dest),
        "packName": manifest["name"],
        "files": files,
    }


class SkinEngine:
    """Loads, validates, hot-switches, imports, customizes, and deletes desktop pet skin packs."""

    def __init__(
        self,
        skins_dir: Path | None = None,
        on_skin_changed: Callable[[dict[str, Any]], None] | None = None,
        builtin_skins_dir: Path | None = None,
        include_bundled: bool | None = None,
        meta_store_path: Path | None = None,
        tts_engine: Any = None,
    ) -> None:
        self._skins_dir_override = skins_dir
        self._builtin_dir_override = builtin_skins_dir
        # Preserve backwards compatibility when tests instantiate SkinEngine(skins_dir=isolated_dir)
        self._include_bundled = (
            bool(include_bundled)
            if include_bundled is not None
            else (skins_dir is None or builtin_skins_dir is not None)
        )
        self._meta_store_override = meta_store_path
        self._tts_engine = tts_engine
        self._lock = threading.RLock()
        self._active_id = "default"
        self._on_skin_changed = on_skin_changed
        self._live2d_renderers: list[Callable[[dict[str, Any]], Any]] = []
        self._cache: dict[str, dict[str, Any]] = {}
        self._meta: dict[str, Any] = self._default_meta()
        self.reload()
        default_id = str(self._meta.get("defaultSkin") or "")
        if default_id and default_id in self._cache and default_id not in self._meta.get("disabled", []):
            self._active_id = default_id
        self._sync_tts_profile()

    @property
    def skins_dir(self) -> Path:
        if self._skins_dir_override is not None:
            return self._skins_dir_override
        return data_dir() / "skins"

    @property
    def builtin_skins_dir(self) -> Path:
        if self._builtin_dir_override is not None:
            return self._builtin_dir_override
        return default_builtin_skins_dir()

    @property
    def meta_path(self) -> Path:
        if self._meta_store_override is not None:
            return self._meta_store_override
        if self._skins_dir_override is not None:
            return self._skins_dir_override.parent / "skin_library_meta.json"
        return data_dir() / "skin_library_meta.json"

    @staticmethod
    def _default_meta() -> dict[str, Any]:
        return {
            "favorites": [],
            "disabled": [],
            "defaultSkin": "",
            "overrides": {},
            "reactionOverrides": {},
            "personaOverrides": {},
            "voiceOverrides": {},
        }

    def _load_meta(self) -> dict[str, Any]:
        base = self._default_meta()
        p = self.meta_path
        try:
            if p.is_file():
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    if isinstance(raw.get("favorites"), list):
                        base["favorites"] = [str(x) for x in raw["favorites"] if x]
                    if isinstance(raw.get("disabled"), list):
                        base["disabled"] = [str(x) for x in raw["disabled"] if x and x != "default"]
                    if isinstance(raw.get("defaultSkin"), str):
                        base["defaultSkin"] = raw["defaultSkin"].strip()
                    for dict_k in ("overrides", "reactionOverrides", "personaOverrides", "voiceOverrides"):
                        if isinstance(raw.get(dict_k), dict):
                            base[dict_k] = copy.deepcopy(raw[dict_k])
        except Exception:
            log.debug("failed loading skin_library_meta.json", exc_info=True)
        return base

    def _save_meta(self) -> None:
        p = self.meta_path
        tmp: Path | None = None
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix="skinmeta.", suffix=".tmp", dir=str(p.parent))
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(self._meta, ensure_ascii=False, indent=2))
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, p)
            tmp = None
        except Exception:
            log.debug("failed saving skin_library_meta.json", exc_info=True)
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass

    def bind_tts_engine(self, tts_engine: Any) -> None:
        """Bind a TtsEngine so skin switching updates active character voice profile (#42)."""
        with self._lock:
            self._tts_engine = tts_engine
        self._sync_tts_profile()

    def _sync_tts_profile(self, pack_id: str | None = None) -> None:
        eng = self._tts_engine
        if eng is None or not hasattr(eng, "apply_profile"):
            return
        try:
            profile = self.get_voice_profile(pack_id)
            eng.apply_profile(profile)
        except Exception:
            log.debug("TTS profile sync skipped", exc_info=True)

    def register_live2d_renderer(self, renderer: Callable[[dict[str, Any]], Any]) -> None:
        """Extension hook reserved for future Live2D renderer plugins (#16)."""
        with self._lock:
            self._live2d_renderers.append(renderer)

    def has_live2d_renderer(self) -> bool:
        with self._lock:
            return bool(self._live2d_renderers)

    def _apply_meta_overlays(self, pid: str, norm: dict[str, Any]) -> None:
        ov = self._meta.get("overrides", {}).get(pid)
        if isinstance(ov, dict):
            if isinstance(ov.get("name"), str) and ov["name"].strip():
                norm["name"] = ov["name"].strip()
            if isinstance(ov.get("tags"), list):
                norm["tags"] = _normalize_tags(ov["tags"])

        r_ov = self._meta.get("reactionOverrides", {}).get(pid)
        if isinstance(r_ov, dict):
            try:
                norm["reactions"] = _normalize_reactions(r_ov)
            except SkinValidationError:
                pass

        p_ov = self._meta.get("personaOverrides", {}).get(pid)
        if isinstance(p_ov, dict):
            norm["persona"] = {"quotes": _normalize_persona_quotes(p_ov)}

        v_ov = self._meta.get("voiceOverrides", {}).get(pid)
        if isinstance(v_ov, dict):
            norm["voice"] = {"ttsProfile": normalize_tts_profile(v_ov)}

        norm["favorite"] = pid in self._meta.get("favorites", [])
        norm["disabled"] = (pid != "default") and (pid in self._meta.get("disabled", []))
        norm["isDefault"] = pid == (self._meta.get("defaultSkin") or "default")

    def _load_bundled_packs(self, packs: dict[str, dict[str, Any]]) -> None:
        if not self._include_bundled:
            return
        bdir = self.builtin_skins_dir
        if not bdir.is_dir():
            return
        ordered_ids: list[str] = []
        manifest_idx = bdir / "manifest.json"
        if manifest_idx.is_file():
            try:
                raw_idx = json.loads(manifest_idx.read_text(encoding="utf-8"))
                for row in raw_idx.get("packs", []) if isinstance(raw_idx, dict) else []:
                    if isinstance(row, dict) and row.get("id"):
                        ordered_ids.append(str(row["id"]))
            except Exception:
                log.debug("assets/skins/manifest.json parse failed", exc_info=True)
        for child in sorted(bdir.iterdir()):
            if child.is_dir() and child.name not in ordered_ids:
                ordered_ids.append(child.name)

        for pid in ordered_ids:
            if pid == "default" or pid in packs:
                continue
            child = bdir / pid
            manifest_file = child / "skin.json"
            if not child.is_dir() or not manifest_file.is_file():
                continue
            try:
                raw = json.loads(manifest_file.read_text(encoding="utf-8"))
                norm = validate_skin_manifest(raw, pack_dir=child)
                norm["id"] = pid
                norm["builtin"] = True
                norm["bundled"] = True
                norm["deletable"] = False
                norm["category"] = "builtin"
                norm["dir"] = str(child)
                self._apply_meta_overlays(pid, norm)
                packs[pid] = norm
            except Exception as exc:
                log.warning("Skipping invalid bundled skin '%s': %s", pid, exc)

    def reload(self) -> None:
        """Scan bundled and user skins/ directories and populate valid packs alongside 'default'."""
        with self._lock:
            self._meta = self._load_meta()
            packs: dict[str, dict[str, Any]] = {}

            default_manifest = validate_skin_manifest(builtin_default_manifest(), pack_dir=None)
            default_manifest["id"] = "default"
            default_manifest["builtin"] = True
            default_manifest["bundled"] = True
            default_manifest["deletable"] = False
            default_manifest["category"] = "builtin"
            default_manifest["dir"] = None
            self._apply_meta_overlays("default", default_manifest)
            packs["default"] = default_manifest

            self._load_bundled_packs(packs)

            sdir = self.skins_dir
            if sdir.is_dir():
                for child in sorted(sdir.iterdir()):
                    if not child.is_dir():
                        continue
                    manifest_file = child / "skin.json"
                    if not manifest_file.is_file():
                        continue
                    try:
                        raw = json.loads(manifest_file.read_text(encoding="utf-8"))
                        norm = validate_skin_manifest(raw, pack_dir=child)
                        norm["id"] = child.name
                        norm["builtin"] = False
                        norm["bundled"] = False
                        norm["deletable"] = True
                        norm["category"] = "custom"
                        norm["dir"] = str(child)
                        self._apply_meta_overlays(child.name, norm)
                        packs[child.name] = norm
                    except Exception as exc:
                        log.warning("Skipping invalid skin pack '%s': %s", child.name, exc)

            self._cache = packs
            if self._active_id not in self._cache or self._cache[self._active_id].get("disabled"):
                self._active_id = "default"

    def list_skins(
        self,
        category: str = "all",
        query: str = "",
        tag: str = "",
        include_disabled: bool = True,
    ) -> list[dict[str, Any]]:
        """Return UI-friendly metadata for available skin packs with optional filter (#32)."""
        with self._lock:
            all_items: list[dict[str, Any]] = []
            for pid, pack in self._cache.items():
                quotes = (pack.get("persona") or {}).get("quotes") or {}
                q_counts = {
                    cat: len((loc_map or {}).get("zh-TW", [])) + len((loc_map or {}).get("en", []))
                    for cat, loc_map in quotes.items()
                    if isinstance(loc_map, dict)
                }
                all_items.append({
                    "id": pid,
                    "name": pack["name"],
                    "nameI18n": dict(pack.get("nameI18n") or {}),
                    "author": pack["author"],
                    "version": pack["version"],
                    "category": pack.get("category", "builtin" if pack.get("builtin") else "custom"),
                    "tags": list(pack.get("tags") or []),
                    "preview": pack["preview"],
                    "previewUrl": pack["previewUrl"],
                    "previewDataUrl": pack.get("previewDataUrl"),
                    "previewFormat": pack.get("previewFormat", "emoji"),
                    "stateCount": len(pack["states"]),
                    "soundCount": len(pack["sounds"]),
                    "builtin": bool(pack.get("builtin", False)),
                    "bundled": bool(pack.get("bundled", False)),
                    "deletable": bool(pack.get("deletable", not pack.get("builtin", False))),
                    "active": pid == self._active_id,
                    "favorite": bool(pack.get("favorite", False)),
                    "disabled": bool(pack.get("disabled", False)),
                    "isDefault": bool(pack.get("isDefault", pid == "default")),
                    "hasLive2d": bool(pack.get("live2d")),
                    "voiceProfile": dict((pack.get("voice") or {}).get("ttsProfile") or DEFAULT_TTS_PROFILE),
                    "reactions": copy.deepcopy(pack.get("reactions") or DEFAULT_REACTION_MAP),
                    "personaQuoteCounts": q_counts,
                })
            return filter_skins(
                all_items,
                category=category,
                query=query,
                tag=tag,
                include_disabled=include_disabled,
            )

    def get_active_skin_id(self) -> str:
        with self._lock:
            return self._active_id

    def get_skin(self, pack_id: str | None = None) -> dict[str, Any]:
        """Return full normalized skin payload (falls back to 'default' if not found)."""
        with self._lock:
            pid = pack_id or self._active_id
            pack = self._cache.get(pid) or self._cache["default"]
            return copy.deepcopy(pack)

    def set_active_skin(self, pack_id: str) -> dict[str, Any]:
        """Hot-switch active skin without restarting; falls back to 'default' if missing/disabled."""
        with self._lock:
            if pack_id not in self._cache:
                self.reload()
            cand = self._cache.get(pack_id)
            target_id = pack_id if (cand is not None and not cand.get("disabled")) else "default"
            self._active_id = target_id
            payload = self.get_skin(target_id)
        self._sync_tts_profile(target_id)
        if self._on_skin_changed:
            try:
                self._on_skin_changed(payload)
            except Exception:
                log.exception("on_skin_changed callback failed")
        return payload

    def resolve_state(self, state_name: str, pack_id: str | None = None) -> dict[str, Any]:
        """Resolve a state's render descriptor; unknown or missing states fall back to 'idle' (#17)."""
        pack = self.get_skin(pack_id)
        states = pack["states"]
        if state_name in states:
            return copy.deepcopy(states[state_name])
        return copy.deepcopy(states["idle"])

    def get_svg_text(self, pack_id: str | None = None, state_name: str = "idle") -> str | None:
        """Read safe inline SVG markup for live Studio/cursor-gaze rendering."""
        pack = self.get_skin(pack_id)
        pack_dir_str = pack.get("dir")
        if not pack_dir_str:
            return None
        st = self.resolve_state(state_name, pack["id"])
        rel = st.get("src") or ""
        if not rel or Path(rel).suffix.lower() != ".svg":
            return None
        target = _resolve_file_path(Path(pack_dir_str), rel)
        if target is None:
            return None
        try:
            txt = target.read_text(encoding="utf-8")
            if _DANGEROUS_SVG_RE.search(txt):
                return None
            return txt
        except Exception:
            return None

    def resolve_sound(self, event_name: str, pack_id: str | None = None) -> str | None:
        """Resolve a sound event to a file:// URI, or None if unmapped or file is missing (#25)."""
        pack = self.get_skin(pack_id)
        rel = pack["sounds"].get(event_name)
        if not rel:
            return None
        pack_dir_str = pack.get("dir")
        if not pack_dir_str:
            return None
        return _resolve_file_uri(Path(pack_dir_str), rel)

    # ── #32 Library Actions: Favorite / Disable / Default / Rename / Tags ──

    def toggle_favorite(self, pack_id: str) -> bool:
        with self._lock:
            pid = str(pack_id or "").strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            favs = list(self._meta.get("favorites", []))
            if pid in favs:
                favs.remove(pid)
                now_fav = False
            else:
                favs.append(pid)
                now_fav = True
            self._meta["favorites"] = favs
            self._save_meta()
            self._apply_meta_overlays(pid, self._cache[pid])
            return now_fav

    def set_disabled(self, pack_id: str, disabled: bool) -> dict[str, Any]:
        with self._lock:
            pid = str(pack_id or "").strip()
            if pid == "default" and disabled:
                raise SkinValidationError("Cannot disable the built-in default skin")
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            dis_list = list(self._meta.get("disabled", []))
            want = bool(disabled)
            if want and pid not in dis_list:
                dis_list.append(pid)
            elif not want and pid in dis_list:
                dis_list.remove(pid)
            self._meta["disabled"] = dis_list
            if want and self._meta.get("defaultSkin") == pid:
                self._meta["defaultSkin"] = "default"
            self._save_meta()
            self._apply_meta_overlays(pid, self._cache[pid])
            need_switch = want and self._active_id == pid

        if need_switch:
            self.set_active_skin("default")
        return self.get_skin(pid)

    def set_default_skin(self, pack_id: str) -> dict[str, Any]:
        with self._lock:
            pid = str(pack_id or "").strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            if self._cache[pid].get("disabled"):
                raise SkinValidationError("Enable the skin pack before setting it as default")
            self._meta["defaultSkin"] = pid
            self._save_meta()
            for k, p in self._cache.items():
                self._apply_meta_overlays(k, p)
        return self.set_active_skin(pid)

    def update_skin_meta(
        self,
        pack_id: str,
        name: str | None = None,
        tags: list[str] | str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            pid = str(pack_id or "").strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            ov = dict(self._meta.setdefault("overrides", {}).get(pid) or {})
            if name is not None:
                clean_name = str(name).strip()[:64]
                if not clean_name:
                    raise SkinValidationError("Skin name cannot be empty")
                ov["name"] = clean_name
            if tags is not None:
                ov["tags"] = _normalize_tags(tags)
            self._meta["overrides"][pid] = ov
            self._save_meta()
            self._apply_meta_overlays(pid, self._cache[pid])
            return self.get_skin(pid)

    # ── #34 Agent Reaction Mapping ────────────────────────────

    def get_reaction_map(self, pack_id: str | None = None) -> dict[str, dict[str, str]]:
        pack = self.get_skin(pack_id)
        return copy.deepcopy(pack.get("reactions") or DEFAULT_REACTION_MAP)

    def set_reaction_map(
        self,
        pack_id: str,
        mapping: dict[str, Any],
    ) -> dict[str, dict[str, str]]:
        with self._lock:
            pid = str(pack_id or self._active_id).strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            norm = _normalize_reactions(mapping)
            self._meta.setdefault("reactionOverrides", {})[pid] = norm
            self._save_meta()
            self._apply_meta_overlays(pid, self._cache[pid])
            return copy.deepcopy(norm)

    def reset_reaction_map(self, pack_id: str | None = None) -> dict[str, dict[str, str]]:
        with self._lock:
            pid = str(pack_id or self._active_id).strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            self._meta.get("reactionOverrides", {}).pop(pid, None)
            self._save_meta()
            # Re-read base manifest reactions
            self.reload()
            return self.get_reaction_map(pid)

    def resolve_agent_reaction(
        self,
        event_name: str,
        pack_id: str | None = None,
    ) -> dict[str, Any]:
        """Resolve an Agent event (PreToolUse/Building/Error/Success) to animation + optional sound."""
        pack = self.get_skin(pack_id)
        reactions = pack.get("reactions") or DEFAULT_REACTION_MAP
        ev = str(event_name or "").strip()
        entry = reactions.get(ev) or DEFAULT_REACTION_MAP.get(ev) or {"state": "idle", "sound": ""}
        target_state = str(entry.get("state") or "idle")
        state_asset = self.resolve_state(target_state, pack["id"])

        sound_rel = str(entry.get("sound") or "").strip()
        sound_url: str | None = None
        if sound_rel and pack.get("dir"):
            sound_url = _resolve_file_uri(Path(pack["dir"]), sound_rel)
            if sound_url is None and not sound_rel.startswith("sounds/"):
                sound_url = _resolve_file_uri(Path(pack["dir"]), f"sounds/{sound_rel}")
        return {
            "event": ev,
            "state": target_state,
            "stateAsset": state_asset,
            "sound": sound_rel,
            "soundUrl": sound_url,
        }

    # ── #39 Persona Quotes ────────────────────────────────────

    def get_persona_quotes(self, pack_id: str | None = None) -> dict[str, dict[str, list[str]]]:
        pack = self.get_skin(pack_id)
        quotes = (pack.get("persona") or {}).get("quotes")
        return copy.deepcopy(quotes if isinstance(quotes, dict) else DEFAULT_PERSONA_QUOTES)

    def add_persona_quote(
        self,
        pack_id: str,
        category: str,
        text: str,
        locale: str = "zh-TW",
    ) -> dict[str, dict[str, list[str]]]:
        with self._lock:
            pid = str(pack_id or self._active_id).strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            cat = str(category or "idle").strip()
            loc = "zh-TW" if str(locale).lower().startswith("zh") else "en"
            clean = str(text or "").strip()[:240]
            if not clean:
                raise SkinValidationError("Quote text cannot be empty")
            quotes = self.get_persona_quotes(pid)
            bucket = quotes.setdefault(cat, {"zh-TW": [], "en": []})
            loc_list = bucket.setdefault(loc, [])
            if clean not in loc_list:
                loc_list.append(clean)
            self._meta.setdefault("personaOverrides", {})[pid] = {"quotes": quotes}
            self._save_meta()
            self._apply_meta_overlays(pid, self._cache[pid])
            return self.get_persona_quotes(pid)

    def remove_persona_quote(
        self,
        pack_id: str,
        category: str,
        index: int,
        locale: str = "zh-TW",
    ) -> dict[str, dict[str, list[str]]]:
        with self._lock:
            pid = str(pack_id or self._active_id).strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            cat = str(category or "idle").strip()
            loc = "zh-TW" if str(locale).lower().startswith("zh") else "en"
            quotes = self.get_persona_quotes(pid)
            loc_list = (quotes.get(cat) or {}).get(loc)
            if isinstance(loc_list, list) and 0 <= int(index) < len(loc_list):
                loc_list.pop(int(index))
                self._meta.setdefault("personaOverrides", {})[pid] = {"quotes": quotes}
                self._save_meta()
                self._apply_meta_overlays(pid, self._cache[pid])
            return self.get_persona_quotes(pid)

    def pick_persona_quote(
        self,
        category: str = "idle",
        pack_id: str | None = None,
        locale: str = "zh-TW",
        rng: random.Random | None = None,
    ) -> str:
        quotes = self.get_persona_quotes(pack_id)
        cat = str(category or "idle").strip()
        loc = "zh-TW" if str(locale).lower().startswith("zh") else "en"
        bucket = quotes.get(cat) or quotes.get("idle") or DEFAULT_PERSONA_QUOTES["idle"]
        candidates = bucket.get(loc) or bucket.get("en") or bucket.get("zh-TW") or []
        if not candidates:
            candidates = DEFAULT_PERSONA_QUOTES.get(cat, DEFAULT_PERSONA_QUOTES["idle"]).get(loc, ["..."])
        chooser = rng or random
        return str(chooser.choice(candidates))

    # ── #42 Character Voice Profile ───────────────────────────

    def get_voice_profile(self, pack_id: str | None = None) -> dict[str, Any]:
        pack = self.get_skin(pack_id)
        vp = (pack.get("voice") or {}).get("ttsProfile")
        return normalize_tts_profile(vp)

    def set_voice_profile(self, pack_id: str, profile: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            pid = str(pack_id or self._active_id).strip()
            if pid not in self._cache:
                raise SkinValidationError(f"Unknown skin pack: {pack_id}")
            norm = normalize_tts_profile(profile)
            self._meta.setdefault("voiceOverrides", {})[pid] = norm
            self._save_meta()
            self._apply_meta_overlays(pid, self._cache[pid])
            is_active = pid == self._active_id
        if is_active:
            self._sync_tts_profile(pid)
        return norm

    # ── #33 Custom Asset Builder & Import / Export ────────────

    def create_skin_from_assets(
        self,
        name: str,
        state_assets: dict[str, dict[str, Any]],
        author: str = "User",
        tags: list[str] | str | None = None,
    ) -> dict[str, Any]:
        """Build and install a custom skin pack from inspected file paths or base64 uploads (#33)."""
        clean_name = str(name or "").strip()
        if not clean_name:
            raise SkinValidationError("Skin pack name cannot be empty")
        if not isinstance(state_assets, dict) or "idle" not in state_assets:
            raise SkinValidationError("At least an 'idle' state asset is required")

        pack_id = self._unique_pack_id(sanitize_pack_id(clean_name))
        staging = Path(tempfile.mkdtemp(prefix="phantom_build_skin_"))
        try:
            states_manifest: dict[str, Any] = {}
            preview_file = ""
            for st_name, spec in state_assets.items():
                if not isinstance(spec, dict):
                    continue
                if spec.get("type") == "emoji" and spec.get("emoji"):
                    states_manifest[st_name] = {
                        "type": "emoji",
                        "emoji": str(spec["emoji"]).strip(),
                        "glow": str(spec.get("glow", "")),
                    }
                    continue

                raw_bytes: bytes | None = None
                orig_name = str(spec.get("filename") or f"{st_name}.png")
                if spec.get("path"):
                    src_p = Path(str(spec["path"]))
                    insp = inspect_image_asset(src_p, orig_name)
                    if not insp.get("ok"):
                        raise SkinValidationError(f"{st_name}: {insp.get('error', 'invalid image')}")
                    raw_bytes = src_p.read_bytes()
                    orig_name = src_p.name
                elif spec.get("dataBase64"):
                    b64 = str(spec["dataBase64"])
                    if "," in b64 and b64.startswith("data:"):
                        b64 = b64.split(",", 1)[1]
                    try:
                        raw_bytes = base64.b64decode(b64, validate=True)
                    except Exception as exc:
                        raise SkinValidationError(f"{st_name}: invalid base64 payload ({exc})") from exc
                    insp = inspect_image_asset(raw_bytes, orig_name)
                    if not insp.get("ok"):
                        raise SkinValidationError(f"{st_name}: {insp.get('error', 'invalid image')}")
                else:
                    continue

                ext = Path(orig_name).suffix.lower()
                dest_fname = f"{sanitize_pack_id(st_name)}{ext}"
                (staging / dest_fname).write_bytes(raw_bytes)
                if not preview_file or st_name == "idle":
                    preview_file = dest_fname

                if spec.get("spritesheet") or spec.get("type") in ("sprite", "spritesheet"):
                    fw = int(spec.get("frameW") or insp.get("suggestedFrameW") or insp.get("height") or 64)
                    fh = int(spec.get("frameH") or insp.get("suggestedFrameH") or insp.get("height") or 64)
                    fps = float(spec.get("fps") or 12)
                    frames = int(spec.get("frames") or insp.get("suggestedFrames") or 0)
                    states_manifest[st_name] = {
                        "type": "spritesheet",
                        "sheet": dest_fname,
                        "frameW": max(1, fw),
                        "frameH": max(1, fh),
                        "fps": max(1.0, fps),
                        "frames": max(0, frames),
                        "loopCount": int(spec.get("loopCount") or 0),
                    }
                elif ext == ".svg":
                    states_manifest[st_name] = {"type": "svg", "src": dest_fname}
                else:
                    states_manifest[st_name] = {"type": "image", "src": dest_fname}

            manifest = {
                "name": clean_name,
                "author": str(author or "User").strip() or "User",
                "version": "1.0.0",
                "category": "custom",
                "tags": _normalize_tags(tags) or ["custom"],
                "preview": preview_file or "👻",
                "states": states_manifest,
                "reactions": copy.deepcopy(DEFAULT_REACTION_MAP),
                "sounds": {},
            }
            validate_skin_manifest(manifest, pack_dir=staging)
            (staging / "skin.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            dest = self.skins_dir / pack_id
            self.skins_dir.mkdir(parents=True, exist_ok=True)
            shutil.copytree(staging, dest)
            self.reload()
            return self.get_skin(pack_id)
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def import_folder(self, folder_path: str | Path) -> dict[str, Any]:
        """Validate a folder containing skin.json and copy it into skins/<id>/ (#15)."""
        src = Path(folder_path)
        if not src.is_dir():
            raise SkinValidationError(f"Source folder does not exist: {src}")
        manifest_path = src / "skin.json"
        if not manifest_path.is_file():
            raise SkinValidationError("Folder does not contain skin.json")
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise SkinValidationError(f"Invalid JSON in skin.json: {exc}") from exc

        norm = validate_skin_manifest(raw, pack_dir=src)
        pack_id = self._unique_pack_id(sanitize_pack_id(src.name or norm["name"]))
        dest = self.skins_dir / pack_id
        self.skins_dir.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copytree(src, dest)
        except Exception as exc:
            shutil.rmtree(dest, ignore_errors=True)
            raise SkinValidationError(f"Failed to copy skin folder: {exc}") from exc
        self.reload()
        return self.get_skin(pack_id)

    def import_zip(self, zip_path: str | Path) -> dict[str, Any]:
        """Validate a .zip skin pack in a temp dir before landing in skins/ (#15).

        Bad/corrupt archives or invalid manifests leave zero residue in skins/.
        """
        zp = Path(zip_path)
        if not zp.is_file():
            raise SkinValidationError(f"Zip file does not exist: {zp}")

        staging = Path(tempfile.mkdtemp(prefix="phantom_skin_stage_"))
        try:
            try:
                with zipfile.ZipFile(zp, "r") as zf:
                    for info in zf.infolist():
                        # Zip-slip protection
                        if not _is_safe_relpath(info.filename.rstrip("/")):
                            if info.filename.strip("/"):
                                raise SkinValidationError(f"Unsafe path in zip archive: {info.filename}")
                        target = (staging / info.filename).resolve()
                        try:
                            target.relative_to(staging.resolve())
                        except ValueError:
                            raise SkinValidationError(f"Zip path escapes staging dir: {info.filename}")
                    zf.extractall(staging)
            except SkinValidationError:
                raise
            except zipfile.BadZipFile as exc:
                raise SkinValidationError(f"Corrupt or invalid zip archive: {exc}") from exc
            except Exception as exc:
                raise SkinValidationError(f"Failed to read zip archive: {exc}") from exc

            # Support both root skin.json and single top-level folder containing skin.json
            pack_root = staging
            if not (pack_root / "skin.json").is_file():
                subdirs = [p for p in staging.iterdir() if p.is_dir() and not p.name.startswith("__MACOSX")]
                if len(subdirs) == 1 and (subdirs[0] / "skin.json").is_file():
                    pack_root = subdirs[0]
                else:
                    raise SkinValidationError("Zip archive does not contain skin.json at root or single subfolder")

            try:
                raw = json.loads((pack_root / "skin.json").read_text(encoding="utf-8"))
            except Exception as exc:
                raise SkinValidationError(f"Invalid JSON in skin.json: {exc}") from exc

            norm = validate_skin_manifest(raw, pack_dir=pack_root)
            base_name = zp.stem if pack_root == staging else pack_root.name
            pack_id = self._unique_pack_id(sanitize_pack_id(base_name or norm["name"]))
            dest = self.skins_dir / pack_id
            self.skins_dir.mkdir(parents=True, exist_ok=True)
            shutil.copytree(pack_root, dest)
            self.reload()
            return self.get_skin(pack_id)
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def delete_skin(self, pack_id: str) -> bool:
        """Delete a custom skin pack; rejects built-in packs and auto-switches to 'default' (#15, #32)."""
        if pack_id == "default":
            raise SkinValidationError("Cannot delete the built-in default skin")
        with self._lock:
            pack = self._cache.get(pack_id)
            if not pack:
                return False
            if pack.get("builtin"):
                raise SkinValidationError("Cannot delete a built-in skin pack (disable it instead)")
            was_active = self._active_id == pack_id
            pack_dir = Path(pack["dir"]) if pack.get("dir") else None

        if was_active:
            self.set_active_skin("default")

        if pack_dir and pack_dir.is_dir():
            shutil.rmtree(pack_dir, ignore_errors=True)
        with self._lock:
            for key in ("favorites", "disabled"):
                lst = self._meta.get(key, [])
                if pack_id in lst:
                    lst.remove(pack_id)
            if self._meta.get("defaultSkin") == pack_id:
                self._meta["defaultSkin"] = "default"
            for dict_k in ("overrides", "reactionOverrides", "personaOverrides", "voiceOverrides"):
                self._meta.get(dict_k, {}).pop(pack_id, None)
            self._save_meta()
        self.reload()
        return True

    def _unique_pack_id(self, base: str) -> str:
        sdir = self.skins_dir
        if not (sdir / base).exists() and base not in self._cache:
            return base
        idx = 2
        while (sdir / f"{base}-{idx}").exists() or f"{base}-{idx}" in self._cache:
            idx += 1
        return f"{base}-{idx}"
