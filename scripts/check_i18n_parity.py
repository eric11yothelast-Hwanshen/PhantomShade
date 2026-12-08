#!/usr/bin/env python3
"""Verify 100% i18n key parity, placeholder parity, and zero raw-key risk (#79, #82, #84).

Checks:
  1. Locale JSON bundle symmetry under `desktop-win/ui/locales/` (`*.en.json` vs `*.zh-TW.json`)
     and full coverage of `i18n.NAMESPACES` declared in `desktop-win/phantomshade/i18n.py`.
  2. Exact key set equality, non-empty values, and `{placeholder}` parity across every namespace.
  3. Runtime `_MESSAGES` parity (`en` vs `zh-TW`) in `desktop-win/phantomshade/i18n.py`.
  4. System tray namespace parity (`tray.*` in `app.*.json` and referenced in `desktop-win/main.py`).
  5. Zero raw-key risk: every i18n key referenced in UI HTML/JS and Python source exists in BOTH
     `en` and `zh-TW`.
  6. Advisory (non-failing) unused-key report under `--report-unused`, split into reserved Wave-2
     namespaces and potentially orphaned keys.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
_DATA_I18N_RE = re.compile(r"""data-i18n(?:-[a-z]+)?=["']([a-zA-Z0-9_.-]+)["']""")
_CALL_I18N_RE = re.compile(
    r"""(?<![a-zA-Z0-9_])(?:i18nT|tr|ctx\.t|t)\(\s*["']([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)["']"""
)
_TITLE_KEY_RE = re.compile(r"""titleKey["']?\s*:\s*["']([a-zA-Z0-9_.-]+)["']""")
_EXT_KEY_RE = re.compile(r"""EXT_TITLE_I18N_KEY\s*=\s*["']([a-zA-Z0-9_.-]+)["']""")
_TRAY_CALL_RE = re.compile(r"""tr\(\s*["'](tray\.[a-zA-Z0-9_.-]+)["']""")

# Prefixes intentionally pre-allocated for Wave 2 / shared helper namespaces
_RESERVED_PREFIXES: tuple[str, ...] = (
    "pet.",
    "common.",
    "palette.kind.",
    "link.audit.",
    "bridge.",
    "tray.",
    "home.stats.",
    "nav.",
    "notif.",
    "settings.",
    "studio.",
)


def _extract_i18n_py_metadata(i18n_py: Path) -> tuple[tuple[str, ...], dict[str, dict[str, str]]]:
    """Parse NAMESPACES and _MESSAGES literals from `phantomshade/i18n.py` cleanly via AST."""
    if not i18n_py.is_file():
        return (), {"en": {}, "zh-TW": {}}
    tree = ast.parse(i18n_py.read_text(encoding="utf-8"))
    namespaces: tuple[str, ...] = ()
    messages: dict[str, dict[str, str]] = {"en": {}, "zh-TW": {}}
    for node in tree.body:
        target_id: str | None = None
        value_node: ast.AST | None = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_id = node.target.id
            value_node = node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target_id = node.targets[0].id
            value_node = node.value
        if target_id == "NAMESPACES" and value_node is not None:
            parsed = ast.literal_eval(value_node)
            if isinstance(parsed, (tuple, list)):
                namespaces = tuple(str(x) for x in parsed)
        elif target_id == "_MESSAGES" and value_node is not None:
            parsed = ast.literal_eval(value_node)
            if isinstance(parsed, dict):
                messages = {
                    str(loc): {str(k): str(v) for k, v in (vals or {}).items()}
                    for loc, vals in parsed.items()
                }
    return namespaces, messages


def _collect_static_call_refs(text: str) -> set[str]:
    """Collect literal `t("ns.key")` references, skipping dynamic prefixes.

    Concatenated lookups such as `t("chat.provider_" + pid)` are runtime-composed
    prefixes, not literal keys, so they must not be validated as raw keys.
    """
    refs: set[str] = set()
    for match in _CALL_I18N_RE.finditer(text):
        tail = text[match.end() : match.end() + 8].lstrip()
        if tail.startswith("+"):
            continue
        refs.add(match.group(1))
    return refs


def _collect_referenced_keys(desktop_dir: Path, all_known_keys: set[str]) -> tuple[set[str], set[str]]:
    """Scan UI and Python source files for i18n key references.

    Returns `(explicit_refs, tray_refs_in_main)`.
    """
    refs: set[str] = set()
    tray_refs: set[str] = set()

    scan_files: list[Path] = []
    ui_dir = desktop_dir / "ui"
    if ui_dir.is_dir():
        for ext in ("*.html", "*.js"):
            for p in sorted(ui_dir.rglob(ext)):
                if "locales" in p.parts:
                    continue
                scan_files.append(p)
    main_py = desktop_dir / "main.py"
    if main_py.is_file():
        scan_files.append(main_py)
    pkg_dir = desktop_dir / "phantomshade"
    if pkg_dir.is_dir():
        for p in sorted(pkg_dir.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            scan_files.append(p)

    combined_src_chunks: list[str] = []
    for fpath in scan_files:
        text = fpath.read_text(encoding="utf-8", errors="ignore")
        combined_src_chunks.append(text)
        refs.update(_DATA_I18N_RE.findall(text))
        refs.update(_collect_static_call_refs(text))
        refs.update(_TITLE_KEY_RE.findall(text))
        refs.update(_EXT_KEY_RE.findall(text))
        if fpath == main_py:
            tray_refs.update(_TRAY_CALL_RE.findall(text))

    combined = "\n".join(combined_src_chunks)
    for k in all_known_keys:
        if f'"{k}"' in combined or f"'{k}'" in combined:
            refs.add(k)

    return refs, tray_refs


def check_i18n_parity(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run all i18n parity, placeholder, tray, and raw-key checks."""
    desktop_dir = repo_root / "desktop-win"
    locales_dir = desktop_dir / "ui" / "locales"
    i18n_py = desktop_dir / "phantomshade" / "i18n.py"

    errors: list[str] = []
    namespaces_info: dict[str, dict[str, Any]] = {}

    if not locales_dir.is_dir():
        return {
            "ok": False,
            "errors": [f"Missing locales directory: {locales_dir}"],
            "namespaces": {},
            "runtime_count": 0,
            "referenced_count": 0,
            "unused_reserved": [],
            "unused_other": [],
            "tray_keys": [],
        }

    en_files = {p.name[:-len(".en.json")]: p for p in sorted(locales_dir.glob("*.en.json"))}
    zh_files = {p.name[:-len(".zh-TW.json")]: p for p in sorted(locales_dir.glob("*.zh-TW.json"))}

    for ns in sorted(set(en_files) - set(zh_files)):
        errors.append(f"Missing zh-TW locale file for namespace '{ns}': {ns}.zh-TW.json")
    for ns in sorted(set(zh_files) - set(en_files)):
        errors.append(f"Missing en locale file for namespace '{ns}': {ns}.en.json")

    declared_namespaces, runtime_messages = _extract_i18n_py_metadata(i18n_py)
    for ns in declared_namespaces:
        if ns not in en_files or ns not in zh_files:
            errors.append(f"Declared i18n.NAMESPACES entry '{ns}' is missing locale files under {locales_dir}")

    en_merged: dict[str, str] = {}
    zh_merged: dict[str, str] = {}

    for ns in sorted(set(en_files) & set(zh_files)):
        try:
            en_data = json.loads(en_files[ns].read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Invalid JSON in {ns}.en.json: {exc}")
            continue
        try:
            zh_data = json.loads(zh_files[ns].read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Invalid JSON in {ns}.zh-TW.json: {exc}")
            continue

        if not isinstance(en_data, dict) or not isinstance(zh_data, dict):
            errors.append(f"Locale bundle {ns} must be a JSON object")
            continue

        en_keys = set(en_data.keys())
        zh_keys = set(zh_data.keys())
        if not en_keys:
            errors.append(f"Namespace '{ns}' is empty")
        missing_zh = sorted(en_keys - zh_keys)
        missing_en = sorted(zh_keys - en_keys)
        if missing_zh:
            errors.append(f"{ns}.zh-TW.json missing keys present in en: {missing_zh}")
        if missing_en:
            errors.append(f"{ns}.en.json missing keys present in zh-TW: {missing_en}")

        empty_en = sorted(k for k, v in en_data.items() if not str(v).strip())
        empty_zh = sorted(k for k, v in zh_data.items() if not str(v).strip())
        if empty_en:
            errors.append(f"{ns}.en.json has empty values: {empty_en}")
        if empty_zh:
            errors.append(f"{ns}.zh-TW.json has empty values: {empty_zh}")

        for k in sorted(en_keys & zh_keys):
            p_en = set(_PLACEHOLDER_RE.findall(str(en_data[k])))
            p_zh = set(_PLACEHOLDER_RE.findall(str(zh_data[k])))
            if p_en != p_zh:
                errors.append(
                    f"Placeholder mismatch in {ns} key '{k}': en={sorted(p_en)} vs zh-TW={sorted(p_zh)}"
                )

        en_merged.update({str(k): str(v) for k, v in en_data.items()})
        zh_merged.update({str(k): str(v) for k, v in zh_data.items()})
        namespaces_info[ns] = {
            "en_count": len(en_keys),
            "zh_count": len(zh_keys),
        }

    # Runtime _MESSAGES parity
    rt_en = runtime_messages.get("en", {})
    rt_zh = runtime_messages.get("zh-TW", {})
    if set(rt_en.keys()) != set(rt_zh.keys()):
        errors.append(
            f"i18n._MESSAGES mismatch: en-zh={sorted(set(rt_en) - set(rt_zh))}, "
            f"zh-en={sorted(set(rt_zh) - set(rt_en))}"
        )
    for loc, d in (("en", rt_en), ("zh-TW", rt_zh)):
        empties = sorted(k for k, v in d.items() if not str(v).strip())
        if empties:
            errors.append(f"i18n._MESSAGES['{loc}'] has empty values: {empties}")
    for k in sorted(set(rt_en) & set(rt_zh)):
        p_en = set(_PLACEHOLDER_RE.findall(str(rt_en[k])))
        p_zh = set(_PLACEHOLDER_RE.findall(str(rt_zh[k])))
        if p_en != p_zh:
            errors.append(
                f"i18n._MESSAGES placeholder mismatch '{k}': en={sorted(p_en)} vs zh-TW={sorted(p_zh)}"
            )

    all_en = {**en_merged, **rt_en}
    all_zh = {**zh_merged, **rt_zh}
    all_defined_keys = set(all_en.keys()) | set(all_zh.keys())

    # Referenced keys & raw-key checks
    refs, tray_refs_in_main = _collect_referenced_keys(desktop_dir, all_defined_keys)
    missing_en_refs = sorted(k for k in refs if k not in all_en)
    missing_zh_refs = sorted(k for k in refs if k not in all_zh)
    if missing_en_refs:
        errors.append(f"Referenced i18n keys missing in en (raw key risk): {missing_en_refs}")
    if missing_zh_refs:
        errors.append(f"Referenced i18n keys missing in zh-TW (raw key risk): {missing_zh_refs}")

    # Tray namespace parity (#79)
    tray_en = {k for k in en_merged if k.startswith("tray.")}
    tray_zh = {k for k in zh_merged if k.startswith("tray.")}
    if tray_en != tray_zh:
        errors.append(f"Tray namespace key mismatch: en-zh={sorted(tray_en - tray_zh)}, zh-en={sorted(tray_zh - tray_en)}")
    if not tray_en:
        errors.append("No tray.* keys found in locale bundles")
    missing_tray_in_bundles = sorted(k for k in tray_refs_in_main if k not in tray_en or k not in tray_zh)
    if missing_tray_in_bundles:
        errors.append(f"main.py tray.* keys missing from locale bundles: {missing_tray_in_bundles}")

    # Unused / orphan advisory classification (excludes runtime-only _MESSAGES)
    unused_json = sorted(set(en_merged.keys()) - refs)
    unused_reserved = [k for k in unused_json if k.startswith(_RESERVED_PREFIXES)]
    unused_other = [k for k in unused_json if not k.startswith(_RESERVED_PREFIXES)]

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "namespaces": namespaces_info,
        "total_json_keys": len(en_merged),
        "runtime_count": len(rt_en),
        "referenced_count": len(refs),
        "tray_keys": sorted(tray_en),
        "tray_main_refs": sorted(tray_refs_in_main),
        "unused_reserved": unused_reserved,
        "unused_other": unused_other,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify i18n key parity across PhantomShade desktop bundles.")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Repository root path.")
    parser.add_argument("--report-unused", action="store_true", help="Print advisory report of unreferenced JSON keys.")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report.")
    args = parser.parse_args(argv)

    res = check_i18n_parity(Path(args.root).resolve())
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if not res["ok"]:
        for err in res["errors"]:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1

    ns_count = len(res["namespaces"])
    print(
        f"OK: i18n parity verified across {ns_count} namespaces "
        f"({res['total_json_keys']} JSON keys + {res['runtime_count']} runtime keys, "
        f"{len(res['tray_keys'])} tray keys, 0 missing refs)."
    )
    if args.report_unused:
        print(
            f"Advisory unused keys: {len(res['unused_reserved'])} reserved/prefixed, "
            f"{len(res['unused_other'])} other"
        )
        if res["unused_other"]:
            print("  Other unreferenced keys:", ", ".join(res["unused_other"][:20]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
