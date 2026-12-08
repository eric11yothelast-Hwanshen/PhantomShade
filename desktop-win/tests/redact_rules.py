"""Shared redaction and standardized diagnostics formatting rules (#86).

Pure-stdlib reference implementation locked and verified by Shell 6 tests so
Architect / Shell 1 (`desktop-win/phantomshade/api.py`) and Shell 5 (`android-app`)
can adopt identical masking rules for tokens, LAN IPv4 last octets, BYOK API keys,
and recent error log snippets.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

SENSITIVE_KEY_RE = re.compile(r"(token|secret|password|passwd|fingerprint|apikey|api_key|key|auth)", re.IGNORECASE)

# Cloud / BYOK API key formats (OpenAI, Anthropic, Gemini, GitHub, Bearer)
API_KEY_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsk-proj-[A-Za-z0-9_-]{12,}"), "sk-proj-***REDACTED***"),
    (re.compile(r"\bsk-ant-[A-Za-z0-9_-]{12,}"), "sk-ant-***REDACTED***"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "sk-***REDACTED***"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"), "AIza***REDACTED***"),
    (re.compile(r"\bgithub_pat_[0-9A-Za-z_]{20,}"), "github_pat_***REDACTED***"),
    (re.compile(r"\bgh[pou]_[0-9A-Za-z]{20,}"), "gh_***REDACTED***"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._\-+=]{8,}", re.IGNORECASE), "Bearer ***REDACTED***"),
)

# Token/secret key=value assignments in plain-text logs
TOKEN_ASSIGN_RE = re.compile(
    r"(?i)\b(token|secret|password|passwd|api[_-]?key|auth[_-]?token)\s*([:=])\s*([\"']?)([^\s\"',;\]\)]{4,})\3"
)

# IPv4 dotted quad for last-octet masking (preserves loopback 127.0.0.1 and wildcard 0.0.0.0)
IPV4_RE = re.compile(r"\b((?:\d{1,3}\.){2}\d{1,3})\.(\d{1,3})\b")


def redact_token(token: str) -> str:
    """Mask token tail (keep <=4-char prefix when len >= 10, else full redaction)."""
    val = str(token or "").strip()
    if not val:
        return ""
    if len(val) >= 10:
        return val[:4] + "****"
    return "***REDACTED***"


def redact_ip(ip: str) -> str:
    """Mask the last octet of non-loopback/non-wildcard IPv4 addresses."""
    raw = str(ip or "").strip()
    if not raw:
        return raw

    def _repl(match: re.Match[str]) -> str:
        prefix, last = match.group(1), match.group(2)
        full = f"{prefix}.{last}"
        if full in ("127.0.0.1", "0.0.0.0"):
            return full
        try:
            octets = [int(x) for x in full.split(".")]
        except ValueError:
            return full
        if any(o < 0 or o > 255 for o in octets):
            return full
        return f"{prefix}.***"

    return IPV4_RE.sub(_repl, raw)


def redact_api_key(text: str) -> str:
    """Scrub known BYOK AI / cloud / Bearer API keys from plain text."""
    out = str(text or "")
    for pat, repl in API_KEY_PATTERNS:
        out = pat.sub(repl, out)
    return out


def redact_text(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Apply full redaction pipeline (exact secrets, API keys, token assignments, IPv4 tail)."""
    out = str(text or "")
    for sec in extra_secrets:
        s = str(sec or "").strip()
        if len(s) >= 4 and s in out:
            out = out.replace(s, redact_token(s) if len(s) >= 10 else "***REDACTED***")
    out = redact_api_key(out)
    out = TOKEN_ASSIGN_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***REDACTED***", out)
    out = redact_ip(out)
    return out


def extract_recent_error_logs(log_text: str, limit: int = 5, extra_secrets: Iterable[str] = ()) -> list[str]:
    """Return newest `limit` ERROR/CRITICAL/frontend error lines, redacted & single-line clipped."""
    if not log_text:
        return []
    hits: list[str] = []
    for raw_line in str(log_text).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if " ERROR " in line or " CRITICAL " in line or "[phantomshade.frontend]" in line:
            clean = redact_text(" ".join(line.split()), extra_secrets=extra_secrets)[:240]
            hits.append(clean)
    return hits[-max(1, limit):]


def format_compact_diagnostics(
    diag: dict[str, Any],
    *,
    log_text: str = "",
    os_label: str | None = None,
    extra_secrets: Iterable[str] = (),
) -> str:
    """Render standardized compact plain-text diagnostics summary for clipboard copy (#86)."""
    version = str(diag.get("version") or "unknown")
    frozen = bool(diag.get("frozen", False))
    os_str = str(os_label or diag.get("os") or diag.get("python") or "unknown")
    wv2 = str(diag.get("webview2") or "unknown")
    model = str(diag.get("modelSha256") or "unknown")
    ws_on = bool(diag.get("wsEnabled", True))
    ws_port = diag.get("wsPort", 47826)
    http_port = diag.get("httpPort", 47825)
    lan_ip_masked = redact_ip(str(diag.get("lanIp") or "unknown"))
    clients = diag.get("clientCount", diag.get("authenticatedCount", 0))
    tls_fp = redact_token(str(diag.get("tlsFingerprint") or "")) or "none"

    recent_errs = extract_recent_error_logs(log_text, limit=5, extra_secrets=extra_secrets)

    lines = [
        "PhantomShade Diagnostics Summary",
        f"Version: {version} (frozen={frozen})",
        f"OS/Runtime: {os_str}",
        f"WebView2: {wv2}",
        f"Model Status: {model}",
        f"Connection: {'ws-on' if ws_on else 'ws-off'} (clients={clients}, tls={tls_fp})",
        f"Ports: HTTP 127.0.0.1:{http_port} (in_use={diag.get('httpPortInUse', False)}) | "
        f"WS 0.0.0.0:{ws_port} (in_use={diag.get('wsPortInUse', False)})",
        f"LAN IP: {lan_ip_masked}",
        f"Recent Error Logs ({len(recent_errs)}):",
    ]
    if recent_errs:
        for err in recent_errs:
            lines.append(f"  - {err}")
    else:
        lines.append("  - (none)")

    return redact_text("\n".join(lines), extra_secrets=extra_secrets)
