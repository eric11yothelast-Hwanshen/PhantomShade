#!/usr/bin/env python3
"""PhantomShade - sherpa-onnx KWS wake model download CLI.

Usage:
    python desktop-win/scripts/download_models.py                # download the default zh-en (Chinese & English)
    python desktop-win/scripts/download_models.py --model zh     # download the Chinese model only
    python desktop-win/scripts/download_models.py --model en     # download the English model only
    python desktop-win/scripts/download_models.py --list        # list available models
    python desktop-win/scripts/download_models.py --dir D:\\models  # custom model directory
    python desktop-win/scripts/download_models.py --force       # re-download (overwrite)

Models are placed under desktop-win/models/ (listed in .gitignore, never committed).
Custom wake words: edit models/keywords.txt (pinyin initials/finals separated by
spaces + @phrase), effective without retraining the model, e.g.:
    x iǎo yǐng @小影
    āi jìng lín @幻影精灵
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make the script directly executable: add desktop-win/ to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phantomshade.model_downloader import (  # noqa: E402
    MODELS,
    default_models_dir,
    download_model,
    model_status,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download sherpa-onnx offline voice wake (KWS) models",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--model", default="zh-en", choices=sorted(MODELS),
                        help="model key: zh-en/zh/en (KWS), sensevoice-int8 (ASR), silero-vad (VAD)")
    parser.add_argument("--asr", action="store_true", help="download both Silero VAD and SenseVoice-small int8 ASR")
    parser.add_argument("--dir", default=None, help="model directory (default: auto-detect)")
    parser.add_argument("--force", action="store_true", help="re-download (ignore installed version)")
    parser.add_argument("--list", action="store_true", help="only list available models and install status")
    args = parser.parse_args()

    models_dir = Path(args.dir) if args.dir else default_models_dir()

    if args.list:
        status = model_status(models_dir)
        print(f"Models directory: {models_dir}")
        print(f"KWS installed: {'yes' if status['installed'] else 'no'}"
              f" (integrity check: {'passed' if status['verified'] else 'unverified/failed'})")
        print(f"ASR installed: {'yes' if status.get('asrInstalled') else 'no'}"
              f" | VAD: {'yes' if status.get('vadInstalled') else 'no'}")
        print()
        for key, info in MODELS.items():
            mark = "<- default KWS" if key == "zh-en" else ("<- default ASR" if key == "sensevoice-int8" else "")
            print(f"  {key:16s}  {info['name']}  [{info['lang']}] {mark}")
        return 0

    def progress(done: int, total: int) -> None:
        pct = int(done * 100 / total) if total else 0
        print(f"\rDownloading {pct:3d}%  {done / 1048576:6.1f} / {total / 1048576:.1f} MB",
              end="", flush=True)

    if args.asr:
        from phantomshade.model_downloader import download_asr_bundle
        print("Downloading Silero VAD + SenseVoice-small int8 ASR bundle...")
        print(f"Directory: {models_dir}")
        try:
            result = download_asr_bundle(models_dir=models_dir, on_progress=progress, force=args.force)
        except KeyboardInterrupt:
            print("\nCancelled (the next run resumes automatically)")
            return 130
        except Exception as e:  # noqa: BLE001
            print(f"\nDownload failed: {e}")
            return 1
    else:
        print(f"Model: {MODELS[args.model]['name']} ({MODELS[args.model]['lang']})")
        print(f"Directory: {models_dir}")
        try:
            result = download_model(
                args.model, models_dir=models_dir, on_progress=progress, force=args.force
            )
        except KeyboardInterrupt:
            print("\nCancelled (the next run resumes automatically)")
            return 130
        except Exception as e:  # noqa: BLE001
            print(f"\nDownload failed: {e}")
            return 1

    print("\n✅ Download complete and integrity check passed")
    for k, v in (result or {}).items():
        print(f"  {k:13s}= {v}")
    print()
    print("Custom wake words: edit models/keywords.txt (no retraining needed), format:")
    print("    x iǎo yǐng @小影")
    print("    āi jìng lín @幻影精灵")
    return 0


if __name__ == "__main__":
    sys.exit(main())
