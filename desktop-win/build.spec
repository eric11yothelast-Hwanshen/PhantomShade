# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec — 單檔打包幻影桌面端。

本機：pip install pyinstaller && pyinstaller desktop-win/build.spec
CI：見 .github/workflows/build.yml（windows-latest + Python 3.12）
"""
from pathlib import Path

_ROOT = Path(SPECPATH)  # desktop-win/
_UI_DIR = _ROOT / "ui"

a = Analysis(
    [str(_ROOT / "main.py")],
    pathex=[str(_ROOT)],
    binaries=[],
    datas=[(str(_UI_DIR), "ui")],
    hiddenimports=[
        "webview",
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
        "clr_loader",
        "clr",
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
