"""sherpa-onnx KWS 喚醒模型下載器（純 stdlib：urllib + tarfile + hashlib）。

模型清單與網址依官方文件查證（2026-12）：
https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html
釋出 tag：kws-models

- zh-en：sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20（中英雙語，預設推薦）
- zh   ：sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01（中文）
- en   ：sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01（英文）

功能：
- 斷點續傳：以 <tarball>.part 暫存 + HTTP Range（伺服器不支援 Range 時自動重下）
- 完整性檢查：
  1. 下載完成後整檔 sha256（寫入 models/manifest.json）
  2. tar.bz2 成員完整迭代解壓（任何損毀會在此拋例外）
  3. 解壓後必要檔案存在（tokens.txt / encoder / decoder / joiner）
  4. verify_installed() 以 manifest 重算檔案 sha256 比對
- 解壓至 models/<模型名>/，並把範例 keywords.txt 複製為 models/keywords.txt
  （使用者可直接編輯自訂喚醒詞，免重訓模型）
"""
from __future__ import annotations

import hashlib
import json
import logging
import sys
import tarfile
import time
import urllib.request
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

RELEASE_BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models"

MODELS: dict[str, dict] = {
    "zh-en": {
        "name": "sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20",
        "url": f"{RELEASE_BASE}/sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2",
        "lang": "Chinese & English（中英雙語，推薦）",
    },
    "zh": {
        "name": "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01",
        "url": f"{RELEASE_BASE}/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01.tar.bz2",
        "lang": "Chinese（中文）",
    },
    "en": {
        "name": "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01",
        "url": f"{RELEASE_BASE}/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2",
        "lang": "English（英文）",
    },
}

MANIFEST_NAME = "manifest.json"
CHUNK_BYTES = 1 << 20  # 1 MB

ProgressFn = Callable[[int, int], None]


def default_models_dir() -> Path:
    """模型目錄：frozen 時在 exe 同目錄 models/，開發時在 desktop-win/models/。"""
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


# ── 下載（斷點續傳）─────────────────────────────────────────
def _download(url: str, dest: Path, on_progress: ProgressFn | None = None) -> str:
    """下載至 dest.part（續傳），完成後整檔 sha256 並改名為 dest。"""
    part = dest.parent / (dest.name + ".part")
    offset = part.stat().st_size if part.exists() else 0

    headers = {"User-Agent": "PhantomShade-model-downloader/0.1"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    req = urllib.request.Request(url, headers=headers)

    with urllib.request.urlopen(req, timeout=60) as resp:
        if resp.status == 206 and offset:
            # 斷點續傳：從 part 尾端繼續
            total = offset + int(resp.headers.get("Content-Length") or 0)
            mode = "ab"
            log.info("resume download %s from byte %s", dest.name, offset)
        else:
            # 伺服器不支援 Range（回 200）：整檔重下
            offset, total, mode = 0, int(resp.headers.get("Content-Length") or 0), "wb"
        with open(part, mode) as f:
            while True:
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

    sha = _sha256_of(part)  # 完成後整檔重算（續傳情況也能驗證）
    part.replace(dest)
    log.info("downloaded %s (%s bytes, sha256=%s...)", dest.name, total, sha[:12])
    return sha


# ── 完整性檢查 ───────────────────────────────────────────────
def _verify_tarball(path: Path) -> None:
    """迭代 tar.bz2 全部成員：強制完整解壓串流，任何損毀都會在此拋出例外。"""
    with tarfile.open(path, "r:bz2") as tf:
        for _member in tf:
            pass


def _extract(path: Path, dest_dir: Path) -> None:
    try:
        with tarfile.open(path, "r:bz2") as tf:
            tf.extractall(dest_dir, filter="data")
    except TypeError:  # Python < 3.12 無 filter 參數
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


# ── 模型路徑解析（voice_wake 共用）──────────────────────────
def resolve_model_paths(models_dir: Path | None = None) -> dict | None:
    """自動探測 models/ 下的 sherpa-onnx-kws-* 模型，回傳完整路徑組。

    優先選 chunk-16 / int8 版（體積小、延遲 320ms 可接受）；
    keywords.txt 優先使用 models/keywords.txt（使用者自訂版），
    退而求其次使用模型內附的範例（test_wavs/*keywords*.txt）。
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
    """models/keywords.txt 不存在時，複製模型範例 keywords.txt 供使用者編輯。"""
    kw = models_dir / "keywords.txt"
    if kw.is_file():
        return kw
    src = _pick(model_dir.glob("test_wavs/*keywords*.txt"))
    if src is None:
        return None
    kw.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    log.info("keywords.txt copied from %s", src)
    return kw


# ── manifest（完整性記錄）────────────────────────────────────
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
    """依 manifest 重算檔案 sha256，驗證已安裝模型完整性。"""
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
    """供 UI 顯示：是否已安裝、是否通過完整性檢查、解析後路徑。"""
    root = Path(models_dir) if models_dir else default_models_dir()
    paths = resolve_model_paths(root)
    return {
        "modelsDir": str(root),
        "installed": paths is not None,
        "verified": paths is not None and verify_installed(root),
        "paths": paths,
    }


# ── 主入口 ───────────────────────────────────────────────────
def download_model(
    name: str = "zh-en",
    models_dir: Path | None = None,
    on_progress: ProgressFn | None = None,
    force: bool = False,
    keep_tarball: bool = False,
) -> dict | None:
    """下載並安裝模型；已安裝且通過完整性檢查時直接回傳路徑（跳過下載）。"""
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
