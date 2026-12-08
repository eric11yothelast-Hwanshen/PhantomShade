#!/usr/bin/env python3
"""Compile all Python files in the repository into a temporary directory (#84).

Skips VCS, build, virtualenv, Gradle, and Android directories so no `.pyc` or
`__pycache__` artifacts dirty the working tree. Exits 0 if every file compiles,
or 1 with error diagnostics if any syntax error is detected.
"""
from __future__ import annotations

import argparse
import os
import py_compile
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "__pycache__",
        "build",
        "dist",
        ".venv",
        "venv",
        "node_modules",
        ".gradle",
        "android-app",
    }
)


def iter_python_files(repo_root: Path = REPO_ROOT) -> list[Path]:
    """Return sorted list of Python files under `repo_root`, skipping excluded dirs."""
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(".py"):
                files.append(Path(dirpath) / name)
    return files


def compile_all(repo_root: Path = REPO_ROOT) -> tuple[bool, int, list[str]]:
    """Compile every discovered Python file into a temp directory.

    Returns `(ok, file_count, errors)`.
    """
    py_files = iter_python_files(repo_root)
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ps_pycompile_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        for idx, py_path in enumerate(py_files):
            rel = py_path.relative_to(repo_root).as_posix()
            cfile = tmp_root / f"mod_{idx}.pyc"
            try:
                py_compile.compile(str(py_path), cfile=str(cfile), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"{rel}: {exc.msg}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{rel}: {exc}")
    return (len(errors) == 0), len(py_files), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Syntax-compile all Python files in PhantomShade.")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Repository root path (default: auto-detected).")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    ok, count, errors = compile_all(root)
    if ok:
        print(f"OK: py_compile passed for {count} Python files.")
        return 0
    for err in errors:
        print(f"FAIL: {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
