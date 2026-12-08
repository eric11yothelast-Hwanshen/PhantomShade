"""Visual wake-word editor backend for sherpa-onnx keywords.txt (#31).

sherpa-onnx keywords.txt line format:
    <space-separated pinyin initials/finals or BPE tokens> [:boosting_score] [#trigger_threshold] [@phrase]

Example:
    x iǎo yǐng :1.5 #0.25 @小影
    h uàn yǐng j īng l íng @幻影精靈

Features:
- Lossless round-trip: preserves comments, blank lines, and unmodified lines verbatim.
- Disable/enable toggles prefix/unprefix `# [disabled] ` without losing the line.
- Auto-generates pinyin initial/final tokens from Chinese phrases (via pypinyin if
  installed, plus a built-in common wake-word table); returns a clear manual-format
  hint and example if a character is unknown.
"""
from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DISABLED_PREFIX = "# [disabled] "

# Built-in initial/final table for common wake-word characters (works with zero extra deps).
_BUILTIN_PINYIN_TOKENS: dict[str, str] = {
    "幻": "h uàn",
    "換": "h uàn",
    "换": "h uàn",
    "喚": "h uàn",
    "唤": "h uàn",
    "影": "y ǐng",
    "小": "x iǎo",
    "精": "j īng",
    "靈": "l íng",
    "灵": "l íng",
    "你": "n ǐ",
    "好": "h ǎo",
    "嗨": "h āi",
    "哈": "h ā",
    "囉": "l uō",
    "啰": "l uō",
    "羅": "l uó",
    "罗": "l uó",
    "助": "zh ù",
    "手": "sh ǒu",
    "理": "l ǐ",
    "幫": "b āng",
    "帮": "b āng",
    "我": "w ǒ",
    "開": "k āi",
    "开": "k āi",
    "關": "g uān",
    "关": "g uān",
    "電": "d iàn",
    "电": "d iàn",
    "腦": "n ǎo",
    "脑": "n ǎo",
    "機": "j ī",
    "机": "j ī",
    "幽": "y ōu",
    "鬼": "g uǐ",
    "阿": "ā",
    "魅": "m èi",
}

_INITIALS = (
    "zh", "ch", "sh",
    "b", "p", "m", "f", "d", "t", "n", "l",
    "g", "k", "h", "j", "q", "x",
    "r", "z", "c", "s", "y", "w",
)


def _split_pinyin_syllable(syllable: str) -> str:
    """Split a tone-marked pinyin syllable into '<initial> <final>' for sherpa-onnx."""
    s = syllable.strip().lower()
    if not s:
        return ""
    for ini in _INITIALS:
        if s.startswith(ini) and len(s) > len(ini):
            return f"{ini} {s[len(ini):]}"
    return s


def phrase_to_tokens(phrase: str) -> dict[str, Any]:
    """Convert a trigger phrase into sherpa-onnx token format.

    Returns {"ok": True, "tokens": "..."} or
    {"ok": False, "tokens": "", "hint": "...", "example": "x iǎo yǐng @小影"}.
    """
    clean = (phrase or "").strip()
    if not clean:
        return {
            "ok": False,
            "tokens": "",
            "hint": "Trigger phrase cannot be empty.",
            "example": "x iǎo yǐng @小影",
        }

    # Try pypinyin first if installed
    pypinyin_fn = None
    try:
        from pypinyin import Style, pinyin as _pypinyin  # type: ignore

        def _conv(ch: str) -> str:
            res = _pypinyin(ch, style=Style.TONE, strict=False)
            if res and res[0] and res[0][0] != ch:
                return _split_pinyin_syllable(res[0][0])
            return ""

        pypinyin_fn = _conv
    except Exception:
        pass

    parts: list[str] = []
    unknown: list[str] = []

    i = 0
    while i < len(clean):
        ch = clean[i]
        if ch.isspace():
            i += 1
            continue
        if ch.isascii() and (ch.isalpha() or ch.isdigit()):
            # Collect ASCII word (English wake word -> uppercase BPE/word tokens)
            j = i
            while j < len(clean) and clean[j].isascii() and (clean[j].isalpha() or clean[j].isdigit()):
                j += 1
            word = clean[i:j].upper()
            parts.append(f"▁{word}")
            i = j
            continue
        if ch in _BUILTIN_PINYIN_TOKENS:
            parts.append(_BUILTIN_PINYIN_TOKENS[ch])
        elif pypinyin_fn is not None:
            tok = pypinyin_fn(ch)
            if tok:
                parts.append(tok)
            else:
                unknown.append(ch)
        else:
            unknown.append(ch)
        i += 1

    if unknown:
        return {
            "ok": False,
            "tokens": "",
            "unknown": unknown,
            "hint": (
                f"Cannot auto-generate pinyin for: {''.join(unknown)}. "
                "Please enter sherpa-onnx pinyin initials/finals manually "
                "(e.g. 'x iǎo yǐng' for 小影)."
            ),
            "example": "x iǎo yǐng @小影",
        }

    return {"ok": True, "tokens": " ".join(parts)}


@dataclass
class KeywordEntry:
    tokens: str
    phrase: str = ""
    boost: float | None = None
    threshold: float | None = None
    enabled: bool = True
    raw: str = ""

    def format_line(self) -> str:
        parts = [self.tokens.strip()]
        if self.boost is not None:
            parts.append(f":{self.boost:g}")
        if self.threshold is not None:
            parts.append(f"#{self.threshold:g}")
        if self.phrase.strip():
            parts.append(f"@{self.phrase.strip()}")
        line = " ".join(p for p in parts if p)
        return line if self.enabled else f"{DISABLED_PREFIX}{line}"

    def to_dict(self, index: int = 0) -> dict[str, Any]:
        return {
            "index": index,
            "tokens": self.tokens,
            "phrase": self.phrase,
            "boost": self.boost,
            "threshold": self.threshold,
            "enabled": self.enabled,
        }


def parse_keyword_line(line: str) -> KeywordEntry | None:
    """Parse a single keywords.txt line into KeywordEntry, or None for comments/blanks."""
    stripped = line.strip()
    if not stripped:
        return None
    enabled = True
    body = stripped
    if stripped.startswith(DISABLED_PREFIX):
        enabled = False
        body = stripped[len(DISABLED_PREFIX):].strip()
    elif stripped.startswith("#"):
        return None

    phrase = ""
    boost: float | None = None
    threshold: float | None = None
    token_parts: list[str] = []

    # Handle @phrase possibly containing spaces at the end
    at_idx = body.find("@")
    if at_idx >= 0:
        phrase = body[at_idx + 1:].strip()
        body = body[:at_idx].strip()

    for tok in body.split():
        if tok.startswith(":") and len(tok) > 1:
            try:
                boost = float(tok[1:])
                continue
            except ValueError:
                pass
        if tok.startswith("#") and len(tok) > 1:
            try:
                threshold = float(tok[1:])
                continue
            except ValueError:
                pass
        token_parts.append(tok)

    tokens = " ".join(token_parts).strip()
    if not tokens:
        return None
    return KeywordEntry(
        tokens=tokens,
        phrase=phrase,
        boost=boost,
        threshold=threshold,
        enabled=enabled,
        raw=line.rstrip("\r\n"),
    )


def read_keywords_file(path: Path) -> list[dict[str, Any]]:
    """Read keywords.txt and return a list of structured keyword entry dicts."""
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        entry = parse_keyword_line(raw_line)
        if entry is not None:
            entries.append(entry.to_dict(len(entries)))
    return entries


def write_keywords_file(path: Path, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Write entries back to keywords.txt while preserving header comments verbatim.

    Existing non-keyword comment lines (excluding `# [disabled] `) are kept at the top
    so user notes are never destroyed. Unmodified entries preserve their exact formatting.
    """
    preserved_comments: list[str] = []
    existing_by_key: dict[tuple[str, str], KeywordEntry] = {}

    if path.is_file():
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            parsed = parse_keyword_line(raw_line)
            if parsed is None:
                if raw_line.strip().startswith("#"):
                    preserved_comments.append(raw_line)
            else:
                existing_by_key[(parsed.tokens, parsed.phrase)] = parsed

    out_lines: list[str] = list(preserved_comments)
    normalized: list[dict[str, Any]] = []

    for idx, item in enumerate(entries):
        tokens = str(item.get("tokens") or "").strip()
        phrase = str(item.get("phrase") or "").strip()
        if not tokens and phrase:
            conv = phrase_to_tokens(phrase)
            if not conv["ok"]:
                raise ValueError(conv["hint"])
            tokens = conv["tokens"]
        if not tokens:
            continue

        boost_raw = item.get("boost")
        boost = float(boost_raw) if boost_raw not in (None, "") else None
        thresh_raw = item.get("threshold")
        threshold = float(thresh_raw) if thresh_raw not in (None, "") else None
        enabled = bool(item.get("enabled", True))

        entry = KeywordEntry(
            tokens=tokens,
            phrase=phrase,
            boost=boost,
            threshold=threshold,
            enabled=enabled,
        )
        prev = existing_by_key.get((tokens, phrase))
        if (
            prev is not None
            and prev.boost == boost
            and prev.threshold == threshold
            and prev.enabled == enabled
            and prev.raw
        ):
            out_lines.append(prev.raw)
        else:
            out_lines.append(entry.format_line())
        normalized.append(entry.to_dict(len(normalized)))

    content = "\n".join(out_lines) + ("\n" if out_lines else "")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="keywords.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)

    return normalized


def validate_keyword_entry(entry: dict[str, Any]) -> tuple[bool, str]:
    """Validate one keyword entry before saving & hot-reloading keywords.txt (#52)."""
    if not isinstance(entry, dict):
        return False, "Entry must be an object"
    tokens = str(entry.get("tokens") or "").strip()
    phrase = str(entry.get("phrase") or "").strip()
    if not tokens and not phrase:
        return False, "Either tokens or phrase is required"
    if not tokens and phrase:
        conv = phrase_to_tokens(phrase)
        if not conv.get("ok"):
            return False, str(conv.get("hint") or "Cannot derive tokens")

    boost_raw = entry.get("boost")
    if boost_raw not in (None, ""):
        try:
            b = float(boost_raw)
        except (TypeError, ValueError):
            return False, "Boost must be a number"
        if not (0.1 <= b <= 10.0):
            return False, "Boost must be between 0.1 and 10.0"

    thresh_raw = entry.get("threshold")
    if thresh_raw not in (None, ""):
        try:
            t = float(thresh_raw)
        except (TypeError, ValueError):
            return False, "Threshold must be a number"
        if not (0.05 <= t <= 0.95):
            return False, "Threshold must be between 0.05 and 0.95"

    return True, ""
