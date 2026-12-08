#!/usr/bin/env python3
"""Verify cross-platform version consistency across PhantomShade (#72, #80, #101).

Checks all canonical and packaging/frontend version declarations (>= 7 locations):
  1. desktop-win/phantomshade/version.py (`APP_VERSION = "X.Y.Z"`)
  2. desktop-win/phantomshade/__init__.py (`__version__ = "X.Y.Z"`)
  3. android-app/app/src/main/java/com/hwanshen/phantomshade/Version.kt (`APP_VERSION = "X.Y.Z"`)
  4. android-app/app/build.gradle (`versionName "X.Y.Z"` and positive `versionCode`)
  5. CHANGELOG.md (top `## vX.Y.Z` heading matches)
  6. desktop-win/packaging/PhantomShade.iss (`#define MyAppVersion "X.Y.Z"`)
  7. Frontend display version (`ui/app.html` `data-app-version` OR `#sidebar-ver` wired via
     `ui/app.js` + `PetApi.get_about()` returning `version`)
  8. SPA shell snapshot version (`api_fragments/app_shell_api.py` / `PetApi.get_shell_state()` `version`)

Optional CLI flag:
  --tag vX.Y.Z   Also assert that the release tag matches all checked locations.

Exits 0 on full match, 1 on any mismatch or missing file.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _extract(path: Path, pattern: str, label: str) -> str:
    if not path.is_file():
        raise ValueError(f"Missing file for {label}: {path}")
    text = path.read_text(encoding="utf-8")
    m = re.search(pattern, text, re.MULTILINE)
    if not m:
        raise ValueError(f"Could not find {label} in {path}")
    return m.group(1).strip()


def _probe_runtime_api_versions(repo_root: Path) -> tuple[str | None, str | None]:
    """Safely invoke PetApi.get_about() and PetApi.get_shell_state() in an isolated temp dir."""
    desktop_dir = repo_root / "desktop-win"
    if not desktop_dir.is_dir():
        return None, None
    old_local = os.environ.get("LOCALAPPDATA")
    added_sys_path = False
    with tempfile.TemporaryDirectory(prefix="ps_ver_probe_") as td:
        os.environ["LOCALAPPDATA"] = td
        if str(desktop_dir) not in sys.path:
            sys.path.insert(0, str(desktop_dir))
            added_sys_path = True
        try:
            from phantomshade.api import PetApi
            from phantomshade.config_schema import build_defaults
            from phantomshade.state_server import StateServer

            cfg = build_defaults()
            srv = StateServer(cfg=cfg, db_path=Path(td) / "probe_history.db")
            try:
                api = PetApi(srv, cfg)
                about_ver = json.loads(api.get_about()).get("version")
                shell_ver = json.loads(api.get_shell_state()).get("version")
                return (
                    str(about_ver).strip() if about_ver else None,
                    str(shell_ver).strip() if shell_ver else None,
                )
            finally:
                srv.stop()
        except Exception:
            return None, None
        finally:
            if added_sys_path and str(desktop_dir) in sys.path:
                sys.path.remove(str(desktop_dir))
            if old_local is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = old_local


def _check_frontend_versions(repo_root: Path, version_py_val: str | None) -> tuple[dict[str, str], list[str]]:
    """Verify desktop frontend display version (`app.html`/`app.js`/`get_about`/`get_shell_state`)."""
    found: dict[str, str] = {}
    errors: list[str] = []

    app_html = repo_root / "desktop-win" / "ui" / "app.html"
    app_js = repo_root / "desktop-win" / "ui" / "app.js"
    api_py = repo_root / "desktop-win" / "phantomshade" / "api.py"
    shell_api_py = repo_root / "desktop-win" / "phantomshade" / "api_fragments" / "app_shell_api.py"

    if not app_html.is_file():
        errors.append(f"Missing file for frontend(app.html): {app_html}")
        return found, errors

    html_text = app_html.read_text(encoding="utf-8")
    m_attr = re.search(r'data-app-version\s*=\s*"([^"]+)"', html_text)
    if m_attr:
        found["app.html"] = m_attr.group(1).strip()
    else:
        if 'id="sidebar-ver"' not in html_text:
            errors.append(f"{app_html}: missing both data-app-version and #sidebar-ver display placeholder")
        if not app_js.is_file():
            errors.append(f"Missing file for frontend(app.js): {app_js}")
        else:
            js_text = app_js.read_text(encoding="utf-8")
            if "sidebar-ver" not in js_text or "_state.version" not in js_text:
                errors.append(f"{app_js}: missing #sidebar-ver <- _state.version binding")

        if not api_py.is_file():
            errors.append(f"Missing file for frontend(api.py): {api_py}")
        else:
            api_text = api_py.read_text(encoding="utf-8")
            if not re.search(r'def get_about\(self\).*?"version"\s*:\s*APP_VERSION', api_text, re.S):
                errors.append(f"{api_py}: get_about() does not return APP_VERSION")
            elif version_py_val:
                found["frontend(get_about)"] = version_py_val

    if shell_api_py.is_file():
        shell_text = shell_api_py.read_text(encoding="utf-8")
        if not re.search(r'def get_shell_state\(self\).*?"version"\s*:\s*APP_VERSION', shell_text, re.S):
            errors.append(f"{shell_api_py}: get_shell_state() does not return APP_VERSION")
        elif version_py_val:
            found["frontend(get_shell_state)"] = version_py_val
    else:
        errors.append(f"Missing file for frontend(app_shell_api.py): {shell_api_py}")

    # When checking the live repository itself, also run the real PetApi methods in an isolated temp dir
    try:
        is_live_repo = repo_root.resolve() == REPO_ROOT.resolve()
    except OSError:
        is_live_repo = False
    if is_live_repo:
        about_rt, shell_rt = _probe_runtime_api_versions(repo_root)
        if about_rt:
            found["frontend(get_about)"] = about_rt
        if shell_rt:
            found["frontend(get_shell_state)"] = shell_rt

    return found, errors


def check_versions(repo_root: Path = REPO_ROOT, expected_tag: str | None = None) -> tuple[bool, list[str]]:
    errors: list[str] = []
    found: dict[str, str] = {}

    specs = [
        ("version.py", repo_root / "desktop-win" / "phantomshade" / "version.py", r'^APP_VERSION\s*=\s*"([^"]+)"'),
        ("__init__.py", repo_root / "desktop-win" / "phantomshade" / "__init__.py", r'^__version__\s*=\s*"([^"]+)"'),
        (
            "Version.kt",
            repo_root / "android-app" / "app" / "src" / "main" / "java" / "com" / "hwanshen" / "phantomshade" / "Version.kt",
            r'APP_VERSION\s*=\s*"([^"]+)"',
        ),
        ("build.gradle", repo_root / "android-app" / "app" / "build.gradle", r'versionName\s+"([^"]+)"'),
        ("CHANGELOG.md", repo_root / "CHANGELOG.md", r'^##\s+v([0-9]+\.[0-9]+\.[0-9]+[^\s]*)'),
        (
            "PhantomShade.iss",
            repo_root / "desktop-win" / "packaging" / "PhantomShade.iss",
            r'#define\s+MyAppVersion\s+"([^"]+)"',
        ),
    ]

    for label, path, pat in specs:
        try:
            found[label] = _extract(path, pat, label)
        except ValueError as e:
            errors.append(str(e))

    # Also validate versionCode is a positive integer
    gradle_path = repo_root / "android-app" / "app" / "build.gradle"
    if gradle_path.is_file():
        m_code = re.search(r"versionCode\s+(\d+)", gradle_path.read_text(encoding="utf-8"))
        if not m_code or int(m_code.group(1)) < 1:
            errors.append("android-app/app/build.gradle: versionCode must be a positive integer")

    # Frontend display & SPA shell state version checks (#80)
    fe_found, fe_errors = _check_frontend_versions(repo_root, found.get("version.py"))
    found.update(fe_found)
    errors.extend(fe_errors)

    unique = set(found.values())
    if len(unique) > 1:
        summary = ", ".join(f"{k}={v}" for k, v in found.items())
        errors.append(f"Version mismatch across {len(found)} places: {summary}")

    if expected_tag:
        norm_tag = expected_tag.strip().lstrip("vV")
        for label, ver in found.items():
            if ver != norm_tag:
                errors.append(f"Tag mismatch: tag={norm_tag} vs {label}={ver}")

    if not errors:
        ver = next(iter(unique), "unknown")
        return True, [
            f"OK: all {len(found)} places match v{ver} ({', '.join(f'{k}={v}' for k, v in found.items())})"
        ]
    return False, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify cross-platform version sync across PhantomShade.")
    parser.add_argument("--tag", default=None, help="Optional release tag (e.g. v0.8.0) to verify against.")
    args = parser.parse_args(argv)

    ok, messages = check_versions(REPO_ROOT, expected_tag=args.tag)
    for msg in messages:
        print(msg, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
