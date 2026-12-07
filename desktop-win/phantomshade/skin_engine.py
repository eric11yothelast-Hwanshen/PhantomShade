"""Skin Pack engine for PhantomShade (#14, #15, #16, #17, #25).

Manages %LOCALAPPDATA%/PhantomShade/skins/<pack_name>/skin.json packs:
- Standard manifest validation with clear error messages
- Built-in 'default' emoji skin pack (always available as fallback)
- Hot-reload skin switching without restarting the app
- Safe .zip and folder import (validate before landing; zero residue on failure)
- Full 11-state mapping with automatic fallback to 'idle'
- Multi-format image (PNG/WebP/SVG/GIF/APNG) + Sprite Sheet frame timing math
- Live2D placeholder schema + renderer registration hook
- Sound pack mapping (.wav/.mp3/.ogg) with silent skip for missing files
"""
from __future__ import annotations

import copy
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import Any, Callable

from .config import data_dir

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

SUPPORTED_IMAGE_EXTS: frozenset[str] = frozenset({
    ".png", ".webp", ".svg", ".gif", ".apng", ".jpg", ".jpeg",
})

SUPPORTED_SOUND_EXTS: frozenset[str] = frozenset({
    ".wav", ".mp3", ".ogg",
})

_SAFE_PACK_ID_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class SkinValidationError(ValueError):
    """Raised when a skin.json manifest or skin pack archive is invalid."""


def builtin_default_manifest() -> dict[str, Any]:
    """Built-in 'default' skin pack wrapping the classic Ghost emoji + CSS look."""
    return {
        "name": "Default Ghost",
        "author": "PhantomShade",
        "version": "1.0.0",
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
        "sounds": {},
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


def _resolve_file_uri(pack_dir: Path | None, rel: str) -> str | None:
    if pack_dir is None or not _is_safe_relpath(rel):
        return None
    target = (pack_dir / rel).resolve()
    try:
        target.relative_to(pack_dir.resolve())
    except ValueError:
        return None
    if not target.is_file():
        return None
    return target.as_uri()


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
        if ext in SUPPORTED_IMAGE_EXTS:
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
            stype = "image"
        elif "model" in entry:
            stype = "live2d"
        else:
            raise SkinValidationError(
                f"states.{state_name}: cannot infer type (provide 'type', 'src', 'sheet', or 'emoji')"
            )

    if stype not in ("emoji", "image", "spritesheet", "live2d"):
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

    if stype == "image":
        src = entry.get("src") or entry.get("file")
        if not isinstance(src, str) or not _is_safe_relpath(src):
            raise SkinValidationError(f"states.{state_name}: image mode requires valid relative 'src' path")
        ext = Path(src).suffix.lower()
        if ext not in SUPPORTED_IMAGE_EXTS:
            raise SkinValidationError(
                f"states.{state_name}: unsupported image extension '{ext}' (allowed: {sorted(SUPPORTED_IMAGE_EXTS)})"
            )
        out: dict[str, Any] = {
            "type": "image",
            "src": src,
            "url": _resolve_file_uri(pack_dir, src),
            "glow": str(entry.get("glow", "")),
            "animation": str(entry.get("animation", "float")),
        }
        if "fps" in entry:
            try:
                fps = float(entry["fps"])
                if fps <= 0:
                    raise ValueError
                out["fps"] = fps
            except (TypeError, ValueError):
                raise SkinValidationError(f"states.{state_name}: 'fps' must be a positive number")
        return out

    if stype == "spritesheet":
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
    if preview and Path(preview).suffix.lower() in SUPPORTED_IMAGE_EXTS:
        if not _is_safe_relpath(preview):
            raise SkinValidationError("'preview' path must be a safe relative path")
        preview_url = _resolve_file_uri(pack_dir, preview)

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

    return {
        "name": data["name"].strip(),
        "author": data["author"].strip(),
        "version": data["version"].strip(),
        "preview": preview,
        "previewUrl": preview_url,
        "states": states,
        "sounds": sounds,
        "defaults": dict(raw_defaults),
        "live2d": live2d,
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


class SkinEngine:
    """Loads, validates, hot-switches, imports, and deletes desktop pet skin packs."""

    def __init__(
        self,
        skins_dir: Path | None = None,
        on_skin_changed: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._skins_dir_override = skins_dir
        self._lock = threading.RLock()
        self._active_id = "default"
        self._on_skin_changed = on_skin_changed
        self._live2d_renderers: list[Callable[[dict[str, Any]], Any]] = []
        self._cache: dict[str, dict[str, Any]] = {}
        self.reload()

    @property
    def skins_dir(self) -> Path:
        if self._skins_dir_override is not None:
            return self._skins_dir_override
        return data_dir() / "skins"

    def register_live2d_renderer(self, renderer: Callable[[dict[str, Any]], Any]) -> None:
        """Extension hook reserved for future Live2D renderer plugins (#16)."""
        with self._lock:
            self._live2d_renderers.append(renderer)

    def has_live2d_renderer(self) -> bool:
        with self._lock:
            return bool(self._live2d_renderers)

    def reload(self) -> None:
        """Scan skins/ directory and populate valid packs alongside built-in 'default'."""
        with self._lock:
            packs: dict[str, dict[str, Any]] = {}
            default_manifest = validate_skin_manifest(builtin_default_manifest(), pack_dir=None)
            default_manifest["id"] = "default"
            default_manifest["builtin"] = True
            default_manifest["dir"] = None
            packs["default"] = default_manifest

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
                        norm["dir"] = str(child)
                        packs[child.name] = norm
                    except Exception as exc:
                        log.warning("Skipping invalid skin pack '%s': %s", child.name, exc)

            self._cache = packs
            if self._active_id not in self._cache:
                self._active_id = "default"

    def list_skins(self) -> list[dict[str, Any]]:
        """Return UI-friendly metadata for all available skin packs."""
        with self._lock:
            out = []
            for pid, pack in self._cache.items():
                out.append({
                    "id": pid,
                    "name": pack["name"],
                    "author": pack["author"],
                    "version": pack["version"],
                    "preview": pack["preview"],
                    "previewUrl": pack["previewUrl"],
                    "stateCount": len(pack["states"]),
                    "soundCount": len(pack["sounds"]),
                    "builtin": bool(pack.get("builtin", False)),
                    "active": pid == self._active_id,
                    "hasLive2d": bool(pack.get("live2d")),
                })
            return out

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
        """Hot-switch active skin without restarting; falls back to 'default' if missing."""
        with self._lock:
            if pack_id not in self._cache:
                self.reload()
            target_id = pack_id if pack_id in self._cache else "default"
            self._active_id = target_id
            payload = self.get_skin(target_id)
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
        """Delete a custom skin pack; auto-switches to 'default' if currently active (#15)."""
        if pack_id == "default":
            raise SkinValidationError("Cannot delete the built-in default skin")
        with self._lock:
            pack = self._cache.get(pack_id)
            if not pack or pack.get("builtin"):
                return False
            was_active = self._active_id == pack_id
            pack_dir = Path(pack["dir"]) if pack.get("dir") else None

        if was_active:
            self.set_active_skin("default")

        if pack_dir and pack_dir.is_dir():
            shutil.rmtree(pack_dir, ignore_errors=True)
        self.reload()
        return True

    def _unique_pack_id(self, base: str) -> str:
        sdir = self.skins_dir
        if not (sdir / base).exists():
            return base
        idx = 2
        while (sdir / f"{base}-{idx}").exists():
            idx += 1
        return f"{base}-{idx}"
