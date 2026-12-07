"""sherpa-onnx KWS wake-model downloader (pure stdlib: urllib + tarfile + hashlib).

Model list and URLs verified against the official docs (2026-12):
https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html
Release tag: kws-models

- zh-en: sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20 (Chinese & English, default recommendation)
- zh   : sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01 (Chinese)
- en   : sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01 (English)

Features:
- Resumable download: staged as <tarball>.part + HTTP Range
  (falls back to a full re-download when the server does not support Range)
- Integrity checks:
  1. full-file sha256 after the download completes (written to models/manifest.json)
  2. complete member iteration of the tar.bz2 (any corruption raises here)
  3. required files exist after extraction (tokens.txt / encoder / decoder / joiner)
  4. verify_installed() recomputes file sha256 from the manifest and compares
- Extracts to models/<model-name>/ and copies the sample keywords.txt to
  models/keywords.txt (users can edit their own wake words, no retraining needed)
"""
from __future__ import annotations

import hashlib
import json
import logging
import sys
import tarfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)


class DownloadCancelled(Exception):
    """Raised inside download_model when cancel_download() was called."""


_cancel = threading.Event()


def cancel_download() -> bool:
    """Request cancellation of the in-flight model download (if any)."""
    if not _cancel.is_set():
        _cancel.set()
        return True
    return False


def reset_cancel() -> None:
    _cancel.clear()

RELEASE_BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models"

MODELS: dict[str, dict] = {
    "zh-en": {
        "name": "sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20",
        "url": f"{RELEASE_BASE}/sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2",
        "lang": "Chinese & English (bilingual, recommended)",
    },
    "zh": {
        "name": "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01",
        "url": f"{RELEASE_BASE}/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01.tar.bz2",
        "lang": "Chinese",
    },
    "en": {
        "name": "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01",
        "url": f"{RELEASE_BASE}/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2",
        "lang": "English",
    },
}

MANIFEST_NAME = "manifest.json"
CHUNK_BYTES = 1 << 20  # 1 MB

ProgressFn = Callable[[int, int], None]


def default_models_dir() -> Path:
    """Models directory: next to the exe when frozen, desktop-win/models/ in development."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "models"
    return Path(__file__).resolve().parents[1] / "models"


# ── sha256 ───────────────────────────────────────────────────
def _sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(CHUNK_BYTES)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


# ── download (resumable) ─────────────────────────────────────
def _download(url: str, dest: Path, on_progress: ProgressFn | None = None) -> str:
    """Download to dest.part (resumable); on completion compute the full sha256 and rename to dest."""
    part = dest.parent / (dest.name + ".part")
    offset = part.stat().st_size if part.exists() else 0

    headers = {"User-Agent": "PhantomShade-model-downloader/0.1"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    req = urllib.request.Request(url, headers=headers)

    with urllib.request.urlopen(req, timeout=60) as resp:
        if resp.status == 206 and offset:
            # Resume: continue from the end of the .part file
            total = offset + int(resp.headers.get("Content-Length") or 0)
            mode = "ab"
            log.info("resume download %s from byte %s", dest.name, offset)
        else:
            # Server does not support Range (returns 200): re-download the whole file
            offset, total, mode = 0, int(resp.headers.get("Content-Length") or 0), "wb"
        with open(part, mode) as f:
            while True:
                if _cancel.is_set():
                    f.close()
                    log.info("download cancelled by user: %s", dest.name)
                    raise DownloadCancelled(dest.name)
                block = resp.read(CHUNK_BYTES)
                if not block:
                    break
                f.write(block)
                if on_progress:
                    try:
                        on_progress(offset + f.tell(), total)
                    except Exception:
                        pass

    if total and part.stat().st_size != total:
        part.unlink(missing_ok=True)
        raise IOError(
            f"download incomplete: {part.stat().st_size} bytes != expected {total}"
        )

    sha = _sha256_of(part)  # recompute the whole file after completion (also validates resumes)
    part.replace(dest)
    log.info("downloaded %s (%s bytes, sha256=%s...)", dest.name, total, sha[:12])
    return sha


# ── integrity checks ──────────────────────────────────────────
def _verify_tarball(path: Path) -> None:
    """Iterate every member of the tar.bz2: forces a full decompression stream, any corruption raises here."""
    with tarfile.open(path, "r:bz2") as tf:
        for _member in tf:
            pass


def _extract(path: Path, dest_dir: Path) -> None:
    try:
        with tarfile.open(path, "r:bz2") as tf:
            tf.extractall(dest_dir, filter="data")
    except TypeError:  # Python < 3.12 has no filter parameter
        with tarfile.open(path, "r:bz2") as tf:
            tf.extractall(dest_dir)


def _pick(iterable) -> Path | None:
    items = sorted(iterable)
    return items[0] if items else None


def _check_required(model_dir: Path) -> None:
    tokens = model_dir / "tokens.txt"
    if not tokens.is_file():
        raise FileNotFoundError(f"tokens.txt not found in {model_dir}")
    for pattern in ("encoder*.onnx", "decoder*.onnx", "joiner*.onnx"):
        if not list(model_dir.glob(pattern)):
            raise FileNotFoundError(f"{pattern} not found in {model_dir}")


# ── model path resolution (shared with voice_wake) ────────────
def resolve_model_paths(models_dir: Path | None = None) -> dict | None:
    """Auto-detect a sherpa-onnx-kws-* model under models/ and return the full path set.

    Prefers the chunk-16 / int8 variants (small size; 320ms latency is acceptable);
    keywords.txt prefers models/keywords.txt (the user-customized version),
    falling back to the sample bundled with the model (test_wavs/*keywords*.txt).
    """
    root = Path(models_dir) if models_dir else default_models_dir()
    for d in sorted(root.glob("sherpa-onnx-kws-*")):
        if not d.is_dir() or not (d / "tokens.txt").is_file():
            continue
        enc = (
            _pick(d.glob("encoder*chunk-16*int8.onnx"))
            or _pick(d.glob("encoder*.int8.onnx"))
            or _pick(d.glob("encoder*.onnx"))
        )
        dec = _pick(d.glob("decoder*chunk-16*.onnx")) or _pick(d.glob("decoder*.onnx"))
        joi = (
            _pick(d.glob("joiner*chunk-16*int8.onnx"))
            or _pick(d.glob("joiner*.int8.onnx"))
            or _pick(d.glob("joiner*.onnx"))
        )
        if not (enc and dec and joi):
            continue
        kw = root / "keywords.txt"
        if not kw.is_file():
            alt = _pick(d.glob("test_wavs/*keywords*.txt"))
            if alt is None:
                continue
            kw = alt
        return {
            "tokens": str(d / "tokens.txt"),
            "encoder": str(enc),
            "decoder": str(dec),
            "joiner": str(joi),
            "keywordsFile": str(kw),
            "modelDir": str(d),
        }
    return None


def ensure_keywords(models_dir: Path, model_dir: Path) -> Path | None:
    """If models/keywords.txt does not exist, copy the model's sample keywords.txt for the user to edit."""
    kw = models_dir / "keywords.txt"
    if kw.is_file():
        return kw
    src = _pick(model_dir.glob("test_wavs/*keywords*.txt"))
    if src is None:
        return None
    kw.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    log.info("keywords.txt copied from %s", src)
    return kw


# ── manifest (integrity record) ───────────────────────────────
def _manifest_path(models_dir: Path) -> Path:
    return models_dir / MANIFEST_NAME


def _load_manifest(models_dir: Path) -> dict:
    p = _manifest_path(models_dir)
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            log.warning("manifest.json broken, ignoring")
    return {"models": {}}


def _update_manifest(models_dir: Path, name: str, info: dict, tarball_sha: str, model_dir: Path) -> None:
    manifest = _load_manifest(models_dir)
    files: dict[str, str] = {}
    candidates = [model_dir / "tokens.txt"] + sorted(model_dir.glob("*.onnx"))
    for f in candidates:
        if f.is_file():
            files[str(f.relative_to(models_dir))] = _sha256_of(f)
    manifest["models"][name] = {
        "url": info["url"],
        "tarballSha256": tarball_sha,
        "downloadedAt": int(time.time()),
        "files": files,
    }
    _manifest_path(models_dir).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def verify_installed(models_dir: Path | None = None, name: str | None = None) -> bool:
    """Recompute file sha256 from the manifest to verify installed model integrity."""
    root = Path(models_dir) if models_dir else default_models_dir()
    manifest = _load_manifest(root)
    models = manifest.get("models", {})
    if name:
        models = {name: models.get(name)} if name in models else {}
    if not models:
        return False
    ok_any = False
    for mname, rec in models.items():
        files = rec.get("files", {})
        if not files:
            continue
        ok = True
        for rel, expect in files.items():
            f = root / rel
            if not f.is_file() or _sha256_of(f) != expect:
                log.warning("integrity check failed: %s", rel)
                ok = False
                break
        if ok:
            ok_any = True
    return ok_any


def model_status(models_dir: Path | None = None) -> dict:
    """For UI display: installed?, integrity-verified?, resolved paths."""
    root = Path(models_dir) if models_dir else default_models_dir()
    paths = resolve_model_paths(root)
    return {
        "modelsDir": str(root),
        "installed": paths is not None,
        "verified": paths is not None and verify_installed(root),
        "paths": paths,
    }


# ── main entry ────────────────────────────────────────────────
def download_model(
    name: str = "zh-en",
    models_dir: Path | None = None,
    on_progress: ProgressFn | None = None,
    force: bool = False,
    keep_tarball: bool = False,
) -> dict | None:
    """Download and install a model; if already installed and verified, return the paths directly (skip download)."""
    if name not in MODELS:
        raise ValueError(f"unknown model: {name} (choose from {sorted(MODELS)})")
    info = MODELS[name]
    root = Path(models_dir) if models_dir else default_models_dir()
    root.mkdir(parents=True, exist_ok=True)

    if not force and verify_installed(root, name) and resolve_model_paths(root):
        log.info("model %s already installed and verified, skip download", name)
        return resolve_model_paths(root)

    tarball = root / f"{info['name']}.tar.bz2"
    log.info("downloading %s ...", info["url"])
    tarball_sha = _download(info["url"], tarball, on_progress)

    log.info("verifying tarball integrity ...")
    _verify_tarball(tarball)

    log.info("extracting to %s ...", root)
    _extract(tarball, root)
    model_dir = root / info["name"]
    _check_required(model_dir)

    if not keep_tarball:
        tarball.unlink(missing_ok=True)

    _update_manifest(root, name, info, tarball_sha, model_dir)
    ensure_keywords(root, model_dir)

    log.info("model %s ready at %s", name, model_dir)
    return resolve_model_paths(root)
