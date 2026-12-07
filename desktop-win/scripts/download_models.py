#!/usr/bin/env python3
"""幻影 PhantomShade — sherpa-onnx KWS 喚醒模型下載 CLI。

用法：
    python desktop-win/scripts/download_models.py                # 下載預設 zh-en（中英雙語）
    python desktop-win/scripts/download_models.py --model zh     # 只下載中文模型
    python desktop-win/scripts/download_models.py --model en     # 只下載英文模型
    python desktop-win/scripts/download_models.py --list        # 列出可用模型
    python desktop-win/scripts/download_models.py --dir D:\\models  # 指定模型目錄
    python desktop-win/scripts/download_models.py --force       # 重新下載（覆蓋）

模型放置於 desktop-win/models/（已列於 .gitignore，不會誤推入倉庫）。
自訂喚醒詞：編輯 models/keywords.txt（拼音聲母韻母空格分隔 + @詞組），
免重訓模型即可生效，例如：
    x iǎo yǐng @小影
    āi jìng lín @幻影精靈
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 讓腳本可直接執行：把 desktop-win/ 加入 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phantomshade.model_downloader import (  # noqa: E402
    MODELS,
    default_models_dir,
    download_model,
    model_status,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="下載 sherpa-onnx 離線語音喚醒（KWS）模型",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--model", default="zh-en", choices=sorted(MODELS),
                        help="模型語系：zh-en=中英雙語（推薦）、zh=中文、en=英文")
    parser.add_argument("--dir", default=None, help="模型目錄（預設：自動偵測）")
    parser.add_argument("--force", action="store_true", help="重新下載（忽略已安裝版本）")
    parser.add_argument("--list", action="store_true", help="只列出可用模型與安裝狀態")
    args = parser.parse_args()

    models_dir = Path(args.dir) if args.dir else default_models_dir()

    if args.list:
        status = model_status(models_dir)
        print(f"模型目錄：{models_dir}")
        print(f"已安裝：{'是' if status['installed'] else '否'}"
              f"（完整性檢查：{'通過' if status['verified'] else '未驗證/失敗'}）")
        print()
        for key, info in MODELS.items():
            mark = "← 預設" if key == "zh-en" else ""
            print(f"  {key:6s}  {info['name']}  [{info['lang']}] {mark}")
        return 0

    def progress(done: int, total: int) -> None:
        pct = int(done * 100 / total) if total else 0
        print(f"\r下載中 {pct:3d}%  {done / 1048576:6.1f} / {total / 1048576:.1f} MB",
              end="", flush=True)

    print(f"模型：{MODELS[args.model]['name']}（{MODELS[args.model]['lang']}）")
    print(f"目錄：{models_dir}")
    try:
        result = download_model(
            args.model, models_dir=models_dir, on_progress=progress, force=args.force
        )
    except KeyboardInterrupt:
        print("\n已取消（下次執行會自動續傳）")
        return 130
    except Exception as e:  # noqa: BLE001
        print(f"\n下載失敗：{e}")
        return 1

    print("\n✅ 下載完成並通過完整性檢查")
    for k, v in (result or {}).items():
        print(f"  {k:13s}= {v}")
    print()
    print("自訂喚醒詞：編輯 models/keywords.txt（免重訓），格式：")
    print("    x iǎo yǐng @小影")
    print("    āi jìng lín @幻影精靈")
    return 0


if __name__ == "__main__":
    sys.exit(main())
