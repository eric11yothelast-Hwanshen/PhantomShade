# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec - single-file build of the PhantomShade desktop app.

Local: pip install pyinstaller && pyinstaller desktop-win/build.spec
CI: see .github/workflows/build.yml (windows-latest + Python 3.12)

Large model files (models/) are NOT bundled into the .exe: they are downloaded
at runtime by scripts/download_models.py into models/ next to the exe,
keeping the single file lightweight.
"""
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

_ROOT = Path(SPECPATH)  # desktop-win/

# PyInstaller's static analysis cannot see pkgutil/importlib dynamic loading
# (extensions and API fragments are discovered at runtime), so collect every
# submodule explicitly (v0.8.1 bridge hotfix).
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_extra_hidden = []
try:
    _extra_hidden += collect_submodules("phantomshade.ext")
except Exception:
    pass
try:
    _extra_hidden += collect_submodules("phantomshade.api_fragments")
except Exception:
    pass

_UI_DIR = _ROOT / "ui"
_ASSETS_DIR = _ROOT / "assets"
_HOOKS_DIR = _ROOT / "hooks"
_ICON_FILE = _ASSETS_DIR / "icon.ico"

# Native libs and data files of sherpa_onnx (_sherpa_onnx*.pyd + onnxruntime DLL)
# and sounddevice (PortAudio DLL)
_extra_binaries = []
_extra_datas = [(str(_UI_DIR), "ui")]
if _ASSETS_DIR.is_dir():
    _extra_datas.append((str(_ASSETS_DIR), "assets"))
if _HOOKS_DIR.is_dir():
    _extra_datas.append((str(_HOOKS_DIR), "hooks"))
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
        "cryptography",
        "zeroconf",
        "pystray",
        "pystray._win32",
        "PIL",
        "phantomshade.ext",
        "phantomshade.api_fragments",
        "phantomshade.api_fragments.app_shell_api",
    ]
    + _extra_hidden,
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
    icon=str(_ICON_FILE) if _ICON_FILE.is_file() else None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    upx=False,
)
