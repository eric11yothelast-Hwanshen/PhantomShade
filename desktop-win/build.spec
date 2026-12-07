# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec — 單檔打包幻影桌面端。

本機：pip install pyinstaller && pyinstaller desktop-win/build.spec
CI：見 .github/workflows/build.yml（windows-latest + Python 3.12）

模型大檔（models/）不打包進 .exe：由 scripts/download_models.py
於執行期下載至 exe 同目錄 models/，維持單檔輕量。
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

_ROOT = Path(SPECPATH)  # desktop-win/
_UI_DIR = _ROOT / "ui"

# sherpa-onnx（_sherpa_onnx*.pyd + onnxruntime DLL）與
# sounddevice（PortAudio DLL）的原生庫與資料檔
_extra_binaries = []
_extra_datas = [(str(_UI_DIR), "ui")]
for _pkg in ("sherpa_onnx", "sounddevice"):
    try:
        _extra_binaries += collect_dynamic_libs(_pkg)
        _extra_datas += collect_data_files(_pkg)
    except Exception:
        pass

a = Analysis(
    [str(_ROOT / "main.py")],
    pathex=[str(_ROOT)],
    binaries=_extra_binaries,
    datas=_extra_datas,
    hiddenimports=[
        "webview",
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
        "sherpa_onnx",
        "sounddevice",
        "websockets",
        "zeroconf",
        "pystray",
        "pystray._win32",
        "PIL",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc"],
    no_warnings=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    a.zipfiles,
    name="PhantomShade",
    icon=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    upx=False,
)
