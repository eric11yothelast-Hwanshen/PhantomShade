#!/usr/bin/env python3
"""Verify five-place version consistency across PhantomShade (#72).

Checks that all five canonical version locations match:
  1. desktop-win/phantomshade/version.py (`APP_VERSION = "X.Y.Z"`)
  2. desktop-win/phantomshade/__init__.py (`__version__ = "X.Y.Z"`)
  3. android-app/app/src/main/java/com/hwanshen/phantomshade/Version.kt (`APP_VERSION = "X.Y.Z"`)
  4. android-app/app/build.gradle (`versionName "X.Y.Z"` and positive `versionCode`)
  5. CHANGELOG.md (top `## vX.Y.Z` heading matches)

Optional CLI flag:
  --tag vX.Y.Z   Also assert that the release tag matches all five locations.

Exits 0 on full match, 1 on any mismatch or missing file.
"""
from __future__ import annotations

import argparse
import re
import sys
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

    unique = set(found.values())
    if len(unique) > 1:
        summary = ", ".join(f"{k}={v}" for k, v in found.items())
        errors.append(f"Version mismatch across five places: {summary}")

    if expected_tag:
        norm_tag = expected_tag.strip().lstrip("vV")
        for label, ver in found.items():
            if ver != norm_tag:
                errors.append(f"Tag mismatch: tag={norm_tag} vs {label}={ver}")

    if not errors:
        ver = next(iter(unique), "unknown")
        return True, [f"OK: all five places match v{ver} ({', '.join(f'{k}={v}' for k, v in found.items())})"]
    return False, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify five-place version sync across PhantomShade.")
    parser.add_argument("--tag", default=None, help="Optional release tag (e.g. v0.6.0) to verify against.")
    args = parser.parse_args(argv)

    ok, messages = check_versions(REPO_ROOT, expected_tag=args.tag)
    for msg in messages:
        print(msg, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
