# Standardized Diagnostics & One-Click Copy Spec (#86)

> **繁體中文摘要**：本規格定義 PhantomShade v0.8.0 雙端（Windows 桌面端與 Android 端）精簡診斷報告的標準欄位、遮罩（Redaction）正則規則與一鍵複製行為。規則共用參考實作位於 [`desktop-win/tests/redact_rules.py`](../desktop-win/tests/redact_rules.py)，提供架構師套用至 `desktop-win/phantomshade/api.py`（Shell 1）及 **Shell 5** 套用至 Android `DiagnosticsFormatter.kt`。

---

## 1. Compact Diagnostics Clipboard Schema (Windows & Android)

One-click **Copy Diagnostics** (`copy_diagnostics()` on Desktop, **Copy Summary** button on Android Settings/Link diagnostics card) places a deterministic, human-readable, **100% redacted** plain-text block on the local clipboard (zero telemetry, never auto-uploaded):

```text
PhantomShade Diagnostics Summary
Version: 0.8.0 (Desktop Windows / Python 3.12)
OS: Windows 11 10.0.22631 (AMD64)
WebView2: 130.0.2849.68
Model Status: zh-en ok (sha256 verified)
Connection: connected (1 client, TLS fp=a1b2****)
Ports: HTTP 127.0.0.1:47825 (up) | WS 0.0.0.0:47826 (up)
LAN IP: 192.168.1.***
Recent Error Logs (max 5):
  - 2026-12-08 10:12:04 [phantomshade.frontend] ERROR [bridge:get_shell_state] Bridge call timed out after 8000ms
```

### 1.1 Standard Field Matrix

| Field | Windows Desktop Source | Android Companion Source | Redaction Rule |
|---|---|---|---|
| **Version** | `APP_VERSION` + `frozen` flag | `Version.APP_VERSION` + `versionCode` | None (public metadata) |
| **OS / Runtime** | `platform.platform()` + `sys.version` | `Build.MANUFACTURER/MODEL`, Android SDK | None |
| **WebView2 / Overlay** | `detect_webview2_version()` | `Settings.canDrawOverlays()`, Shizuku status | None |
| **Model Status** | `_probe_model_sha256()` + ASR state | `VoiceWakeManager` KWS/VAD status | None |
| **Connection Status** | `wsEnabled`, `clientCount`, `authMode`, TLS fp | WS state (`connected`/`reconnecting`), RTT ms | **Mask TLS fp & device token tail** |
| **Ports / Host** | `HTTP_PORT`, `ws.port`, `lan_ip()` | Target desktop host/port | **Mask non-loopback IPv4 last octet** |
| **Recent 5 Errors** | Last 5 `ERROR`/`CRITICAL`/`[phantomshade.frontend]` lines from `PhantomShade.log` | Last 5 ring-buffered app errors / disconnect reasons | **Redact tokens, API keys, Bearer, IPs** |

---

## 2. Redaction Regex Rules (`desktop-win/tests/redact_rules.py`)

All diagnostic text, clipboard exports, and `config.redacted.json` / `PhantomShade.log` archives MUST apply the following masking rules before leaving internal memory:

| Secret Kind | Pattern / Detection | Redacted Output |
|---|---|---|
| **Pairing / HTTP Token** | `len(token) >= 10` (values of `token`, `secret`, `password`, `passwd`, `fingerprint`, `apiKey`, `auth`) | Keep first 4 chars + `****` (e.g., `ab12****`); shorter non-empty secrets -> `***REDACTED***` |
| **Token Assignments in Logs** | `(?i)\b(token\|secret\|password\|api[_-]?key\|auth[_-]?token)\s*[:=]\s*["']?([^\s"',;]+)` | `\1=***REDACTED***` |
| **Bearer Auth Headers** | `(?i)\bBearer\s+[A-Za-z0-9._\-+=]{8,}` | `Bearer ***REDACTED***` |
| **BYOK AI / Cloud API Keys** | `sk-proj-[A-Za-z0-9_-]{12,}`, `sk-ant-[A-Za-z0-9_-]{12,}`, `sk-[A-Za-z0-9_-]{16,}`, `AIza[0-9A-Za-z_-]{20,}`, `gh[pou]_[0-9A-Za-z]{20,}`, `github_pat_[0-9A-Za-z_]{20,}` | Keep safe prefix (if `>=6` chars) + `***REDACTED***` (e.g., `sk-proj-***REDACTED***`) |
| **LAN IPv4 Last Octet** | `\b(\d{1,3}\.\d{1,3}\.\d{1,3})\.(\d{1,3})\b` (excluding `127.0.0.1` and `0.0.0.0`) | `\1.***` (e.g., `192.168.1.50` -> `192.168.1.***`) |

---

## 3. Cross-Shell Integration Notes (Architect / S1 & S5)

Because `desktop-win/phantomshade/api.py` belongs to Shell 1 (`S1`) and `android-app/**` belongs to Shell 5 (`S5`), Shell 6 locks the specification and verified regex library in [`desktop-win/tests/redact_rules.py`](../desktop-win/tests/redact_rules.py):

1. **Desktop Integration (`api.py`, S1 / Architect)**:
   - Extract `redact_rules` helpers (`redact_token`, `redact_ip`, `redact_text`, `extract_recent_error_logs`, `format_compact_diagnostics`) into `phantomshade/api.py` (or a shared module in `phantomshade/`).
   - Route `PetApi.get_diagnostics()` and `PetApi.copy_diagnostics()` through `redact_text(..., extra_secrets=[cfg.get("token"), ai_api_key])` so even raw LAN IPs, BYOK API keys, or log lines containing tokens are scrubbed before entering the clipboard.
2. **Android Integration (`DiagnosticsFormatter.kt`, S5)**:
   - Implement matching Kotlin regexes in `android-app` using the exact same table in §2 (unit-testable with JUnit):
     - Device token tail masking (`token.take(4) + "****"`),
     - Paired desktop host IPv4 last-octet masking (`192.168.x.***`),
     - BYOK / Bearer / token= scrubbing on recent error summary lines.
   - Include: App Version/Build, Android OS + Device Model, Overlay & Shizuku & Notification permission state, Voice Wake KWS/VAD status, WS Link State + RTT, Target Host (IP masked) + Port, and last 5 error entries.
