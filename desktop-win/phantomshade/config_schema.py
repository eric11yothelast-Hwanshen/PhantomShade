"""Unified configuration schema, validation, and v0.7.0 -> v0.8.0 migration (Contract C1).

Covers:
- All legacy v0.7.0 DEFAULTS keys (preserving exact types such as boolean `dnd`)
- Shell 1 SPA, theme, typography, sidebar, window-close, resident-pet, and hotkey keys
- Wave 2 reserved namespaces (notify.*, toast.*, dndSchedule.*, pet.*, link.*, time.*,
  diag.*, voice.*, macro.*, ai.*, notes.*, todo.*, clipboard.*)
- Type validation, min/max clamping, enum checks, and automatic v0.7.0 config migration
"""
from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass
from typing import Any, Callable

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_HHMM_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

STARTUP_TABS: tuple[str, ...] = (
    "home",
    "pet-skins",
    "voice-macros",
    "link",
    "notifications",
    "tools-hooks",
    "diagnostics",
    "settings",
)


@dataclass(frozen=True)
class FieldSpec:
    """Metadata and validation constraints for one config key."""

    path: str
    type: str
    default: Any
    min_val: float | int | None = None
    max_val: float | int | None = None
    choices: tuple[Any, ...] | None = None
    description: str = ""
    deprecated_mirror: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "type": self.type,
            "default": copy.deepcopy(self.default),
            "min": self.min_val,
            "max": self.max_val,
            "choices": list(self.choices) if self.choices is not None else None,
            "description": self.description,
        }


SCHEMA_FIELDS: tuple[FieldSpec, ...] = (
    # ── Core & legacy top-level keys ──────────────────────────
    FieldSpec("x", "int", 120, -16384, 16384, description="Pet window X coordinate"),
    FieldSpec("y", "int", 120, -16384, 16384, description="Pet window Y coordinate"),
    FieldSpec(
        "petScale",
        "float",
        1.0,
        0.5,
        2.5,
        description="Deprecated mirror of appearance.scale",
        deprecated_mirror="appearance.scale",
    ),
    FieldSpec(
        "appearance.scale",
        "float",
        1.0,
        0.5,
        2.5,
        description="Unified pet window scale (single source of truth)",
    ),
    FieldSpec("token", "str", "", description="Local HTTP hook X-Phantom-Token"),
    FieldSpec("dnd", "bool", False, description="Do Not Disturb mode"),
    FieldSpec("autostart", "bool", False, description="Start with Windows (HKCU Run)"),
    FieldSpec("tray", "bool", True, description="Show system tray icon"),
    FieldSpec("clipboardSync", "bool", False, description="Cross-device clipboard sync"),
    FieldSpec("commandHistory", "list", [], description="Command input history"),
    FieldSpec("bubble.ttlSec", "int", 8, 3, 20, description="Bubble duration (seconds)"),
    FieldSpec("console.showOnStart", "bool", False, description="Legacy console auto-open"),
    FieldSpec("console.introShown", "bool", False, description="Legacy console intro flag"),
    FieldSpec("console.migrated", "bool", False, description="v0.5.0 console migration marker"),
    FieldSpec("miniDock.enabled", "bool", False, description="Floating mini dock visible"),
    FieldSpec("hints.firewallShown", "bool", False, description="Firewall bubble shown"),
    FieldSpec("hints.welcomeShown", "bool", False, description="Welcome hint shown"),
    FieldSpec("hints.trayMinimizeShown", "bool", False, description="Tray minimize hint shown"),
    # ── UI & Theme System (#02–#14) ───────────────────────────
    FieldSpec(
        "ui.locale",
        "enum",
        "zh-TW",
        choices=("zh-TW", "en"),
        description="Active desktop UI locale",
    ),
    FieldSpec(
        "ui.language",
        "enum",
        "auto",
        choices=("auto", "zh-TW", "en"),
        description="Language preference (auto detects system language)",
    ),
    FieldSpec(
        "ui.theme",
        "enum",
        "dark",
        choices=("dark", "light", "system"),
        description="Color theme mode",
    ),
    FieldSpec("ui.accent", "hex_color", "#a78bfa", description="Accent color hex (#RRGGBB)"),
    FieldSpec(
        "ui.accentPreset",
        "enum",
        "purple",
        choices=("purple", "blue", "green", "orange", "pink", "cyan", "custom"),
        description="Accent preset identifier",
    ),
    FieldSpec("ui.splash", "bool", True, description="Show native startup splash screen"),
    FieldSpec(
        "ui.bgTheme",
        "enum",
        "midnight",
        choices=("midnight", "aurora", "obsidian", "deep_ocean"),
        description="Background gradient theme preset",
    ),
    FieldSpec("ui.customBgPath", "str", "", description="Managed custom background image path"),
    FieldSpec("ui.surfaceOpacity", "float", 0.78, 0.55, 0.96, description="Card surface opacity"),
    FieldSpec("ui.scrimAlpha", "float", 0.52, 0.15, 0.85, description="Background scrim darkness"),
    FieldSpec(
        "ui.blurLevel",
        "enum",
        "medium",
        choices=("low", "medium", "high"),
        description="Glass backdrop blur intensity",
    ),
    FieldSpec("ui.highContrast", "bool", False, description="WCAG AAA high-contrast text mode"),
    FieldSpec(
        "ui.density",
        "enum",
        "standard",
        choices=("compact", "standard", "comfortable"),
        description="UI spacing density (10 / 14 / 18px)",
    ),
    FieldSpec("ui.fontScale", "float", 1.0, 0.85, 1.30, description="Global UI font scale"),
    FieldSpec("ui.bubbleFontScale", "float", 1.0, 0.85, 1.30, description="Pet bubble font scale"),
    FieldSpec(
        "ui.cardStyle",
        "enum",
        "glass",
        choices=("glass", "flat"),
        description="Card visual style",
    ),
    FieldSpec("ui.cornerRadius", "int", 14, 4, 24, description="Global card corner radius (px)"),
    FieldSpec(
        "ui.animMode",
        "enum",
        "balanced",
        choices=("balanced", "power_saver"),
        description="Animation motion profile",
    ),
    FieldSpec(
        "ui.pageTransition",
        "enum",
        "fade",
        choices=("fade", "slide", "scale", "slide_fade", "none"),
        description="SPA page transition style",
    ),
    FieldSpec(
        "ui.closeBehavior",
        "enum",
        "minimize_to_tray",
        choices=("minimize_to_tray", "exit_app"),
        description="Main window close button behavior",
    ),
    FieldSpec("ui.sidebarWidthDp", "int", 220, 120, 320, description="Expanded sidebar width"),
    FieldSpec("ui.sidebarCollapsed", "bool", False, description="Sidebar collapsed to 64px rail"),
    FieldSpec(
        "ui.startupTab",
        "enum",
        "home",
        choices=STARTUP_TABS,
        description="Initial SPA tab on startup",
    ),
    FieldSpec(
        "ui.lastTab",
        "enum",
        "home",
        choices=STARTUP_TABS,
        description="Last visited SPA tab",
    ),
    FieldSpec("ui.useCustomTitleBar", "bool", True, description="Use frameless custom titlebar"),
    # ── Global Hotkey (#14, #97: default Ctrl+K) ──────────────
    FieldSpec("hotkey.enabled", "bool", True, description="Enable global palette hotkey"),
    FieldSpec("hotkey.modifiers", "list", ["ctrl"], description="Global hotkey modifiers"),
    FieldSpec("hotkey.vk", "int", 0x4B, 0x08, 0xFE, description="Global hotkey virtual-key code"),
    FieldSpec("hotkey.label", "str", "Ctrl+K", description="Human-readable hotkey label"),
    # ── Pet & Resident Controls (Shell 1 + Wave 2 S2/S3) ──────
    FieldSpec("pet.residentEnabled", "bool", True, description="Keep floating desktop pet resident"),
    FieldSpec(
        "pet.hoverAction",
        "enum",
        "connection_battery",
        choices=(
            "connection_battery",
            "latest_notif",
            "today_stats",
            "clock_date",
            "agent_status",
            "custom_text",
            "none",
        ),
        description="Floating pet hover card action",
    ),
    FieldSpec(
        "pet.clickAction",
        "enum",
        "quick_menu",
        choices=("quick_menu", "open_main", "open_chat", "open_palette", "toggle_voice", "none"),
        description="Floating pet single-click action",
    ),
    FieldSpec(
        "pet.doubleClickAction",
        "enum",
        "command_input",
        choices=("command_input", "open_main", "open_chat", "open_palette", "none"),
        description="Floating pet double-click action",
    ),
    FieldSpec(
        "pet.middleClickAction",
        "enum",
        "toggle_dnd",
        choices=("toggle_dnd", "toggle_voice", "open_palette", "open_main", "none"),
        description="Floating pet middle-click action",
    ),
    FieldSpec(
        "pet.radialActions",
        "list",
        ["open_main", "voice", "palette", "dnd", "find_phone", "hide"],
        description="Floating pet radial menu items",
    ),
    FieldSpec(
        "pet.scaleMode",
        "enum",
        "continuous",
        choices=("continuous", "preset"),
        description="Pet scaling mode",
    ),
    FieldSpec("pet.slotsCount", "int", 1, 1, 3, description="Active desktop pet slots"),
    # ── Notifications & Toasts (Wave 2 S2/S4) ─────────────────
    FieldSpec(
        "notify.screenMode",
        "enum",
        "primary",
        choices=("primary", "follow_pet", "follow_mouse", "all"),
        description="Target monitor for floating notifications",
    ),
    FieldSpec("notify.nativeEnabled", "bool", True, description="Allow Windows native toast alerts"),
    FieldSpec("notify.soundEnabled", "bool", True, description="Play sound on notification"),
    FieldSpec("toast.enabled", "bool", True, description="Enable floating toast popups"),
    FieldSpec(
        "toast.size",
        "enum",
        "medium",
        choices=("small", "medium", "large"),
        description="Toast popup size preset",
    ),
    FieldSpec(
        "toast.contentLevel",
        "enum",
        "sender_preview",
        choices=("app_only", "sender_preview", "full_preview"),
        description="Toast detail level",
    ),
    FieldSpec("toast.bgColor", "optional_hex_color", "", description="Custom toast background hex"),
    FieldSpec("toast.durationSec", "int", 5, 2, 30, description="Toast auto-dismiss seconds"),
    FieldSpec(
        "toast.position",
        "enum",
        "bottom_right",
        choices=("top_left", "top_right", "bottom_left", "bottom_right"),
        description="Toast screen anchor",
    ),
    # ── Scheduled DND & Fullscreen Hide (aliased to dnd.*) ────
    FieldSpec("dndSchedule.enabled", "bool", False, description="Enable scheduled quiet hours"),
    FieldSpec("dndSchedule.scheduleStart", "hhmm", "23:00", description="Scheduled DND start HH:MM"),
    FieldSpec("dndSchedule.scheduleEnd", "hhmm", "07:00", description="Scheduled DND end HH:MM"),
    FieldSpec(
        "dndSchedule.autoFullscreenHide",
        "enum",
        "auto_hide",
        choices=("auto_hide", "never_hide", "hide_with_hint"),
        description="Fullscreen hide policy",
    ),
    # ── WebSocket, mDNS & Cross-device Link (#99) ─────────────
    FieldSpec("ws.enabled", "bool", True, description="Enable LAN WebSocket server"),
    FieldSpec("ws.host", "str", "0.0.0.0", description="WebSocket bind address"),
    FieldSpec("ws.port", "int", 47826, 1024, 65535, description="WebSocket listen port"),
    FieldSpec("ws.tls", "bool", True, description="Serve WSS with self-signed TLS"),
    FieldSpec(
        "ws.authMode",
        "enum",
        "compatible",
        choices=("compatible", "strict"),
        description="WebSocket authentication mode",
    ),
    FieldSpec("mdns.enabled", "bool", True, description="Broadcast _phantomshade._tcp. over mDNS"),
    FieldSpec("link.pingIntervalSec", "int", 20, 5, 120, description="WS ping interval seconds"),
    FieldSpec("link.pingTimeoutSec", "int", 60, 10, 300, description="WS ping timeout seconds"),
    FieldSpec("link.maxBackoffSec", "int", 30, 5, 300, description="Client reconnect max backoff"),
    FieldSpec("link.mdnsName", "str", "PhantomShade", description="mDNS instance service name"),
    FieldSpec("link.port", "int", 47826, 1024, 65535, description="Preferred link port"),
    FieldSpec(
        "link.celebrationEnabled",
        "bool",
        True,
        description="Play lightweight celebration feedback when QR pairing succeeds",
    ),
    # ── Time & Preview Formatting ─────────────────────────────
    FieldSpec("time.hour12", "bool", False, description="Use 12-hour clock format"),
    FieldSpec("time.previewLength", "int", 200, 40, 1000, description="Notification preview max chars"),
    # ── Updates ───────────────────────────────────────────────
    FieldSpec(
        "update.channel",
        "enum",
        "stable",
        choices=("stable", "beta"),
        description="GitHub Release update channel",
    ),
    FieldSpec("update.autoCheck", "bool", True, description="Check updates on startup"),
    FieldSpec("update.autoDownload", "bool", True, description="Auto-download updates"),
    # ── Voice & ASR / TTS (Wave 2 S3) ─────────────────────────
    FieldSpec("voice.enabled", "bool", True, description="Enable offline voice wake"),
    FieldSpec("voice.modelsDir", "str", "", description="Override sherpa-onnx models directory"),
    FieldSpec("voice.tokens", "str", "", description="Override tokens.txt path"),
    FieldSpec("voice.encoder", "str", "", description="Override encoder ONNX path"),
    FieldSpec("voice.decoder", "str", "", description="Override decoder ONNX path"),
    FieldSpec("voice.keywordsFile", "str", "", description="Override keywords.txt path"),
    FieldSpec("voice.keywordsThreshold", "float", 0.25, 0.1, 0.6, description="KWS sensitivity"),
    FieldSpec("voice.keywordsScore", "float", 1.0, 0.1, 10.0, description="KWS default boost"),
    FieldSpec("voice.numTrailingBlanks", "int", 1, 0, 10, description="KWS trailing blanks"),
    FieldSpec("voice.deviceIndex", "nullable_int", None, 0, 256, description="Mic input device index"),
    FieldSpec("voice.asrEnabled", "bool", True, description="Enable post-wake offline ASR"),
    FieldSpec("voice.asrModel", "str", "sensevoice-int8", description="Offline ASR model ID"),
    FieldSpec("voice.vadThreshold", "float", 0.5, 0.1, 0.95, description="Silero VAD threshold"),
    FieldSpec("voice.ttsEnabled", "bool", False, description="Enable offline TTS voice feedback"),
    FieldSpec("voice.ttsVolume", "float", 0.85, 0.0, 1.0, description="Offline TTS volume"),
    # ── Macros (Wave 2 S3) ────────────────────────────────────
    FieldSpec("macro.syncOnSave", "bool", True, description="Sync macros to phone after save"),
    FieldSpec("macro.requireApprovalForScripts", "bool", True, description="Require approval for scripts"),
    # ── Diagnostics (Wave 2 S5) ───────────────────────────────
    FieldSpec("diag.autoSamplePerf", "bool", False, description="Collect local perf samples"),
    FieldSpec(
        "diag.logLevel",
        "enum",
        "INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        description="Desktop log verbosity",
    ),
    FieldSpec("diag.retentionDays", "int", 14, 1, 90, description="Diagnostics log retention days"),
    # ── AI Agent Companion (Wave 2 S4) ────────────────────────
    FieldSpec("ai.enabled", "bool", False, description="Enable local/BYOK AI assistant"),
    FieldSpec(
        "ai.provider",
        "enum",
        "none",
        choices=("none", "local_ollama", "openai_compat", "anthropic", "gemini"),
        description="AI provider preset",
    ),
    FieldSpec("ai.endpoint", "str", "", description="Custom OpenAI-compatible/Ollama endpoint"),
    FieldSpec("ai.model", "str", "", description="AI model name"),
    FieldSpec("ai.floatingChatEnabled", "bool", False, description="Enable floating AI chat card"),
    # ── Notes, Todos & Clipboard History (Wave 2 S4/S5/S6) ────
    FieldSpec("notes.enabled", "bool", True, description="Enable cross-device notes"),
    FieldSpec("notes.maxItems", "int", 500, 50, 5000, description="Max retained notes"),
    FieldSpec("notes.syncWithPhone", "bool", True, description="Sync notes with Android"),
    FieldSpec("todo.enabled", "bool", True, description="Enable cross-device todo list"),
    FieldSpec("todo.reminderEnabled", "bool", True, description="Show todo due reminders"),
    FieldSpec("todo.syncWithPhone", "bool", True, description="Sync todos with Android"),
    FieldSpec("clipboard.historyMax", "int", 50, 10, 500, description="Clipboard history entry cap"),
    FieldSpec("clipboard.otpGuard", "bool", True, description="Skip syncing one-time passcodes"),
    FieldSpec("clipboard.maxChars", "int", 5000, 256, 50000, description="Max synced clipboard chars"),
)

SCHEMA_BY_PATH: dict[str, FieldSpec] = {spec.path: spec for spec in SCHEMA_FIELDS}

# Backwards-compatible short setting keys (legacy PetApi.set_setting) + friendly aliases
LEGACY_KEY_ALIASES: dict[str, str] = {
    "channel": "update.channel",
    "autoCheck": "update.autoCheck",
    "autoDownload": "update.autoDownload",
    "dnd": "dnd",
    "petScale": "appearance.scale",
    "bubbleTtl": "bubble.ttlSec",
    "clipboardSync": "clipboardSync",
    "consoleOnStart": "console.showOnStart",
    "locale": "ui.locale",
    "theme": "ui.theme",
    "accent": "ui.accent",
    "splash": "ui.splash",
    "autostart": "autostart",
    # Aliases requested under dnd.* without breaking boolean config["dnd"]
    "dnd.scheduleStart": "dndSchedule.scheduleStart",
    "dnd.scheduleEnd": "dndSchedule.scheduleEnd",
    "dnd.autoFullscreenHide": "dndSchedule.autoFullscreenHide",
    "dnd.scheduleEnabled": "dndSchedule.enabled",
}


def resolve_key(key: str) -> str:
    """Resolve legacy short key or alias to canonical dot-path."""
    k = str(key or "").strip()
    return LEGACY_KEY_ALIASES.get(k, k)


def get_by_path(data: dict[str, Any], path: str, default: Any = None) -> Any:
    """Read a nested value by dot-separated path."""
    cur: Any = data
    for part in str(path).split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def set_by_path(data: dict[str, Any], path: str, value: Any) -> None:
    """Write a nested value by dot-separated path, creating intermediate dicts."""
    parts = str(path).split(".")
    cur: dict[str, Any] = data
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


def has_path(data: dict[str, Any], path: str) -> bool:
    cur: Any = data
    for part in str(path).split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False
        cur = cur[part]
    return True


def build_defaults() -> dict[str, Any]:
    """Build the complete default config dict from SCHEMA_FIELDS."""
    defaults: dict[str, Any] = {}
    for spec in SCHEMA_FIELDS:
        set_by_path(defaults, spec.path, copy.deepcopy(spec.default))
    return defaults


def _coerce_bool(value: Any) -> tuple[bool, Any]:
    if isinstance(value, bool):
        return True, value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True, bool(value)
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True, True
        if low in ("false", "0", "no", "off", ""):
            return True, False
    return False, None


def _normalize_locale_input(value: Any) -> str | None:
    raw = str(value or "").strip()
    low = raw.lower()
    if low in ("zh-tw", "zh_tw", "zh-hant", "zh_hant", "zh"):
        return "zh-TW"
    if low in ("en", "en-us", "en_us", "en-gb"):
        return "en"
    if low == "auto":
        return "auto"
    return None


def validate_value(key: str, value: Any) -> tuple[bool, str, Any]:
    """Validate and clamp `value` against the FieldSpec for `key` (alias or canonical path)."""
    canonical = resolve_key(key)
    spec = SCHEMA_BY_PATH.get(canonical)
    if spec is None:
        return False, f"unknown setting: {key}", None

    t = spec.type
    if t == "bool":
        ok, coerced = _coerce_bool(value)
        return (True, "", coerced) if ok else (False, f"expected bool for {canonical}", None)

    if t == "int":
        if isinstance(value, bool):
            return False, f"expected int for {canonical}", None
        try:
            iv = int(round(float(value))) if isinstance(value, str) and "." in value else int(value)
        except (TypeError, ValueError, OverflowError):
            return False, f"expected int for {canonical}", None
        if spec.min_val is not None:
            iv = max(int(spec.min_val), iv)
        if spec.max_val is not None:
            iv = min(int(spec.max_val), iv)
        return True, "", iv

    if t == "nullable_int":
        if value is None or value == "" or str(value).strip().lower() in ("none", "null", "default"):
            return True, "", None
        if isinstance(value, bool):
            return False, f"expected int or null for {canonical}", None
        try:
            iv = int(value)
        except (TypeError, ValueError):
            return False, f"expected int or null for {canonical}", None
        if spec.min_val is not None:
            iv = max(int(spec.min_val), iv)
        if spec.max_val is not None:
            iv = min(int(spec.max_val), iv)
        return True, "", iv

    if t == "float":
        if isinstance(value, bool):
            return False, f"expected float for {canonical}", None
        try:
            fv = float(value)
        except (TypeError, ValueError):
            return False, f"expected float for {canonical}", None
        if not math.isfinite(fv):
            return False, f"non-finite float for {canonical}", None
        if spec.min_val is not None:
            fv = max(float(spec.min_val), fv)
        if spec.max_val is not None:
            fv = min(float(spec.max_val), fv)
        return True, "", round(fv, 4)

    if t == "hex_color":
        s = str(value or "").strip()
        if not _HEX_COLOR_RE.fullmatch(s):
            return False, f"expected #RRGGBB hex color for {canonical}", None
        return True, "", s.lower()

    if t == "optional_hex_color":
        s = str(value or "").strip()
        if not s:
            return True, "", ""
        if not _HEX_COLOR_RE.fullmatch(s):
            return False, f"expected empty or #RRGGBB hex color for {canonical}", None
        return True, "", s.lower()

    if t == "hhmm":
        s = str(value or "").strip()
        if not _HHMM_RE.fullmatch(s):
            return False, f"expected HH:MM (00:00-23:59) for {canonical}", None
        return True, "", s

    if t == "enum":
        s = str(value if value is not None else "").strip()
        if canonical == "ui.locale":
            norm = _normalize_locale_input(s)
            if norm in ("zh-TW", "en"):
                return True, "", norm
            return False, f"invalid locale: {s}", None
        if canonical == "ui.language":
            norm = _normalize_locale_input(s)
            if norm in ("auto", "zh-TW", "en"):
                return True, "", norm
            return False, f"invalid language: {s}", None
        choices = spec.choices or ()
        if s in choices:
            return True, "", s
        lower_map = {str(c).lower(): c for c in choices}
        if s.lower() in lower_map:
            return True, "", lower_map[s.lower()]
        return False, f"invalid choice '{s}' for {canonical}; expected {choices}", None

    if t == "list":
        if not isinstance(value, list):
            return False, f"expected list for {canonical}", None
        return True, "", list(value)

    if t == "str":
        if value is None:
            return True, "", ""
        return True, "", str(value)

    return False, f"unsupported schema type {t}", None


def export_schema_metadata() -> dict[str, Any]:
    """Return frontend-consumable schema definitions and alias mappings."""
    return {
        "fields": {spec.path: spec.to_dict() for spec in SCHEMA_FIELDS},
        "aliases": dict(LEGACY_KEY_ALIASES),
    }


def migrate_and_fill(
    cfg: dict[str, Any],
    *,
    raw_stored: dict[str, Any] | None = None,
    system_locale_fn: Callable[[], str] | None = None,
) -> bool:
    """Ensure every schema key exists, migrate v0.7.0 values, and clamp ranges.

    Returns True if `cfg` was modified compared to the incoming state.
    """
    before = copy.deepcopy(cfg)

    # 1. Legacy v0.5.0 console.showOnStart one-time reset
    console = cfg.get("console")
    if not isinstance(console, dict):
        console = {}
        cfg["console"] = console
    if not console.get("migrated"):
        if console.get("showOnStart"):
            console["showOnStart"] = False
        console["migrated"] = True

    # 2. Legacy `dnd.*` nested dict or flat dotted alias keys
    raw_dnd = cfg.get("dnd")
    if isinstance(raw_dnd, dict):
        dnd_sched = cfg.get("dndSchedule") if isinstance(cfg.get("dndSchedule"), dict) else {}
        for sk in ("scheduleStart", "scheduleEnd", "autoFullscreenHide", "enabled"):
            if sk in raw_dnd and sk not in dnd_sched:
                dnd_sched[sk] = raw_dnd[sk]
        cfg["dndSchedule"] = dnd_sched
        cfg["dnd"] = bool(raw_dnd.get("enabled", False))

    for alias_k, canonical_k in LEGACY_KEY_ALIASES.items():
        if alias_k != "petScale" and "." in alias_k and alias_k in cfg:
            raw_val = cfg.pop(alias_k)
            if not has_path(cfg, canonical_k):
                ok_a, _err_a, norm_a = validate_value(canonical_k, raw_val)
                if ok_a:
                    set_by_path(cfg, canonical_k, norm_a)

    # 3. Fill missing keys from schema defaults & validate/clamp existing values
    for spec in SCHEMA_FIELDS:
        if not has_path(cfg, spec.path):
            set_by_path(cfg, spec.path, copy.deepcopy(spec.default))
            continue
        cur_val = get_by_path(cfg, spec.path)
        ok, _err, normalized = validate_value(spec.path, cur_val)
        if ok:
            if normalized != cur_val:
                set_by_path(cfg, spec.path, normalized)
        else:
            set_by_path(cfg, spec.path, copy.deepcopy(spec.default))

    # 4. Unify petScale <-> appearance.scale (appearance.scale is single source of truth)
    stored_has_app_scale = isinstance(raw_stored, dict) and has_path(raw_stored, "appearance.scale")
    stored_has_pet_scale = isinstance(raw_stored, dict) and "petScale" in raw_stored
    if stored_has_pet_scale and not stored_has_app_scale:
        ok, _err, migrated_scale = validate_value("appearance.scale", raw_stored["petScale"])
        eff_scale = migrated_scale if ok else 1.0
        set_by_path(cfg, "appearance.scale", eff_scale)
        cfg["petScale"] = eff_scale
    else:
        eff_scale = get_by_path(cfg, "appearance.scale", 1.0)
        cfg["petScale"] = eff_scale

    # 5. Keep ws.port and link.port synchronized on initial migration
    stored_has_ws_port = isinstance(raw_stored, dict) and has_path(raw_stored, "ws.port")
    stored_has_link_port = isinstance(raw_stored, dict) and has_path(raw_stored, "link.port")
    if stored_has_ws_port and not stored_has_link_port:
        set_by_path(cfg, "link.port", get_by_path(cfg, "ws.port", 47826))
    elif stored_has_link_port and not stored_has_ws_port:
        set_by_path(cfg, "ws.port", get_by_path(cfg, "link.port", 47826))

    # 6. Auto-detect locale on first launch when raw_stored had no ui.locale
    stored_has_locale = isinstance(raw_stored, dict) and has_path(raw_stored, "ui.locale")
    if not stored_has_locale:
        ui_lang = get_by_path(cfg, "ui.language", "auto")
        if ui_lang in ("zh-TW", "en"):
            set_by_path(cfg, "ui.locale", ui_lang)
        elif callable(system_locale_fn):
            detected = _normalize_locale_input(system_locale_fn())
            if detected in ("zh-TW", "en"):
                set_by_path(cfg, "ui.locale", detected)

    # 7. Migrate legacy Alt+Space default hotkey only when stored config did not customize it?
    # Keep existing user-stored hotkey untouched; new configs already default to Ctrl+K (#97).

    return cfg != before
