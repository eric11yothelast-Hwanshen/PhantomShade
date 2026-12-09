"""Shell 2 Network/Backoff, Settings Backup/Import/Reset, Folder Open & Onboarding Wizard API (#27, #29, #30, #99)."""
from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .. import appearance as appearance_mod
from .. import config_schema, dnd, i18n, win32_utils
from ..config import data_dir, exports_dir, log_path, save_config
from ..win32_utils import is_autostart_enabled

log = logging.getLogger(__name__)

APPEARANCE_RESET_KEYS: tuple[str, ...] = (
    "ui.theme",
    "ui.accent",
    "ui.accentPreset",
    "ui.bgTheme",
    "ui.customBgPath",
    "ui.surfaceOpacity",
    "ui.scrimAlpha",
    "ui.blurLevel",
    "ui.highContrast",
    "ui.density",
    "ui.fontScale",
    "ui.bubbleFontScale",
    "ui.cardStyle",
    "ui.cornerRadius",
    "ui.animMode",
    "ui.pageTransition",
    "appearance.scale",
)

RESTART_SENSITIVE_NETWORK_KEYS: tuple[str, ...] = (
    "ws.enabled",
    "ws.port",
    "link.port",
    "ws.tls",
    "ws.authMode",
    "mdns.enabled",
    "link.mdnsName",
    "httpPort",
)


def _flatten_config_for_validation(obj: dict[str, Any], prefix: str = "") -> list[tuple[str, Any]]:
    """Walk nested config dict stopping at leaf paths defined in `config_schema`."""
    items: list[tuple[str, Any]] = []
    for k, v in obj.items():
        path = f"{prefix}.{k}" if prefix else str(k)
        canonical = config_schema.resolve_key(path)
        if canonical in config_schema.SCHEMA_BY_PATH:
            items.append((canonical, v))
        elif isinstance(v, dict):
            items.extend(_flatten_config_for_validation(v, path))
        else:
            items.append((path, v))
    return items


def _atomic_write_json(target: Path, payload: Any) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=f"{target.stem}.", suffix=".tmp", dir=str(target.parent))
        tmp = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(payload, ensure_ascii=False, indent=2))
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp, target)
        tmp = None
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Attach Shell 2 network, backup/import/reset, folder open & onboarding methods."""

    def _check_port(self, port: Any, host: str = "0.0.0.0") -> dict[str, Any]:
        try:
            p = int(port)
        except (TypeError, ValueError):
            return {"ok": False, "valid": False, "inUse": False, "isSelf": False, "error": "invalid port"}
        if p < 1024 or p > 65535:
            return {"ok": False, "valid": False, "inUse": False, "isSelf": False, "error": "port out of range (1024-65535)"}

        ws = getattr(self, "ws", None) or (
            getattr(self.command_handler, "ws", None) if getattr(self, "command_handler", None) else None
        )
        ws_running = bool(ws is not None and getattr(ws, "_server", None) is not None)
        ws_port = int(getattr(ws, "port", config_schema.get_by_path(self.cfg, "ws.port", 47826)) or 47826) if ws is not None else None
        srv = getattr(self, "server", None)
        httpd = getattr(srv, "_httpd", None) if srv is not None else None
        http_port = int(getattr(httpd, "server_port", 0) or 0) if httpd is not None else None

        is_self = (ws_running and ws_port == p) or (http_port == p)
        if is_self:
            return {"ok": True, "valid": True, "port": p, "inUse": False, "isSelf": True}

        from ..api import check_port_in_use

        in_use = bool(check_port_in_use(str(host or "0.0.0.0"), p))
        return {"ok": True, "valid": True, "port": p, "inUse": in_use, "isSelf": False}

    def check_port_conflict(self, port: Any, host: str = "0.0.0.0") -> str:
        return json.dumps(_check_port(self, port, host), ensure_ascii=False)

    def _network_snapshot(self) -> dict[str, Any]:
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        prefs = dnd.load_shell2_prefs()
        ws_port = int(config_schema.get_by_path(cfg, "ws.port", 47826) or 47826)
        http_req = int(prefs.get("httpPortRequested", 47825) or 47825)
        srv = getattr(self, "server", None)
        httpd = getattr(srv, "_httpd", None) if srv is not None else None
        active_http = int(getattr(httpd, "server_port", http_req) or http_req) if httpd is not None else http_req
        return {
            "wsEnabled": bool(config_schema.get_by_path(cfg, "ws.enabled", True)),
            "wsPort": ws_port,
            "wsTls": bool(config_schema.get_by_path(cfg, "ws.tls", True)),
            "wsAuthMode": str(config_schema.get_by_path(cfg, "ws.authMode", "compatible") or "compatible"),
            "mdnsEnabled": bool(config_schema.get_by_path(cfg, "mdns.enabled", True)),
            "mdnsName": str(config_schema.get_by_path(cfg, "link.mdnsName", "PhantomShade") or "PhantomShade"),
            "pingIntervalSec": int(config_schema.get_by_path(cfg, "link.pingIntervalSec", 20) or 20),
            "pingTimeoutSec": int(config_schema.get_by_path(cfg, "link.pingTimeoutSec", 60) or 60),
            "maxBackoffSec": int(config_schema.get_by_path(cfg, "link.maxBackoffSec", 30) or 30),
            "connectionFeedback": bool(config_schema.get_by_path(cfg, "link.connectionFeedback", True)),
            "httpPort": http_req,
            "activeHttpPort": active_http,
            "wsPortCheck": _check_port(self, ws_port, "0.0.0.0"),
            "httpPortCheck": _check_port(self, http_req, "127.0.0.1"),
        }

    def get_network_settings(self) -> str:
        return json.dumps(_network_snapshot(self), ensure_ascii=False)

    def save_network_settings(self, patch_json: str) -> str:
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "payload must be an object"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        force = bool(patch.get("force", False))
        cur = _network_snapshot(self)
        next_ws_port = int(patch.get("ws.port", patch.get("link.port", cur["wsPort"])) or cur["wsPort"])
        next_http_port = int(patch.get("httpPort", cur["httpPort"]) or cur["httpPort"])

        if next_ws_port == next_http_port:
            return json.dumps(
                {
                    "ok": False,
                    "conflict": True,
                    "conflictField": "ws.port",
                    "conflictPort": next_ws_port,
                    "error": "WebSocket port and HTTP state port cannot be identical",
                },
                ensure_ascii=False,
            )

        if not force:
            if ("ws.port" in patch or "link.port" in patch) and next_ws_port != cur["wsPort"]:
                chk = _check_port(self, next_ws_port, "0.0.0.0")
                if not chk.get("valid") or chk.get("inUse"):
                    return json.dumps(
                        {
                            "ok": False,
                            "conflict": True,
                            "conflictField": "ws.port",
                            "conflictPort": next_ws_port,
                            "error": chk.get("error") or f"Port {next_ws_port} is already in use",
                        },
                        ensure_ascii=False,
                    )
            if "httpPort" in patch and next_http_port != cur["httpPort"]:
                chk_http = _check_port(self, next_http_port, "127.0.0.1")
                if not chk_http.get("valid") or chk_http.get("inUse"):
                    return json.dumps(
                        {
                            "ok": False,
                            "conflict": True,
                            "conflictField": "httpPort",
                            "conflictPort": next_http_port,
                            "error": chk_http.get("error") or f"Port {next_http_port} is already in use",
                        },
                        ensure_ascii=False,
                    )

        restart_needed: list[str] = []
        rejected: dict[str, str] = {}
        applied: dict[str, Any] = {}

        if "httpPort" in patch:
            if 1024 <= next_http_port <= 65535:
                if next_http_port != cur["httpPort"]:
                    restart_needed.append("httpPort")
                dnd.update_shell2_prefs({"httpPortRequested": next_http_port})
                applied["httpPort"] = next_http_port
            else:
                rejected["httpPort"] = "port out of range (1024-65535)"

        schema_keys = (
            "ws.enabled",
            "ws.port",
            "link.port",
            "ws.tls",
            "ws.authMode",
            "mdns.enabled",
            "link.mdnsName",
            "link.pingIntervalSec",
            "link.pingTimeoutSec",
            "link.maxBackoffSec",
            "link.connectionFeedback",
        )
        for k in schema_keys:
            if k not in patch:
                continue
            val = patch[k]
            if k == "link.pingIntervalSec":
                try:
                    val = max(10, min(60, int(val)))
                except (TypeError, ValueError):
                    rejected[k] = "expected int 10..60"
                    continue
            old_val = config_schema.get_by_path(self.cfg, k)
            ok, err, coerced = config_schema.validate_value(k, val)
            if not ok:
                rejected[k] = err
                continue
            if self.set_setting(k, coerced):
                applied[k] = coerced
                if k in RESTART_SENSITIVE_NETWORK_KEYS and coerced != old_val:
                    restart_needed.append(k)
            else:
                rejected[k] = "apply failed"

        return json.dumps(
            {
                "ok": len(rejected) == 0,
                "applied": applied,
                "rejected": rejected,
                "restartRequired": restart_needed,
                "settings": _network_snapshot(self),
            },
            ensure_ascii=False,
        )

    # ── #29 Settings Backup Export / Import / Folder / Reset ──
    def _build_backup_payload(self) -> dict[str, Any]:
        from ..api import redact_config
        from ..version import APP_VERSION

        redacted_cfg = redact_config(copy.deepcopy(self.cfg))
        prefs = dnd.load_shell2_prefs()
        app_data = appearance_mod.load_appearance(self.cfg)
        macros: list[dict[str, Any]] = []
        aliases: dict[str, str] = {}
        try:
            from ..macro_engine import MacroStore

            ms = MacroStore()
            macros = ms.get_macros()
            aliases = ms.get_aliases()
        except Exception:
            pass
        return {
            "format": "phantomshade-backup-v1",
            "exportedAt": datetime.now(timezone.utc).isoformat(),
            "appVersion": APP_VERSION,
            "config": redacted_cfg,
            "shell2Prefs": prefs,
            "appearance": app_data,
            "macros": macros,
            "aliases": aliases,
        }

    def export_settings_backup(self, dest_path: str = "", use_dialog: bool = False) -> str:
        payload = _build_backup_payload(self)
        target: Path | None = Path(dest_path) if str(dest_path or "").strip() else None

        if target is None and use_dialog:
            win = getattr(self, "main_window", None) or getattr(self, "window", None)
            if win is not None and hasattr(win, "create_file_dialog"):
                try:
                    import webview

                    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
                    selected = win.create_file_dialog(
                        webview.SAVE_DIALOG,
                        directory=str(exports_dir()),
                        save_filename=f"phantomshade-settings-{stamp}.json",
                        file_types=("JSON (*.json)", "All files (*.*)"),
                    )
                    if not selected:
                        return json.dumps({"ok": False, "cancelled": True})
                    chosen = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
                    target = Path(chosen)
                except Exception as exc:
                    return json.dumps({"ok": False, "error": str(exc)})

        if target is None:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            target = exports_dir() / f"phantomshade-settings-{stamp}.json"

        try:
            _atomic_write_json(target, payload)
            return json.dumps({"ok": True, "path": str(target), "backup": payload}, ensure_ascii=False)
        except Exception as exc:
            log.exception("export_settings_backup failed")
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def import_settings_backup(self, source: str) -> str:
        raw_str = str(source or "").strip()
        if not raw_str:
            return json.dumps({"ok": False, "error": "empty backup input"})
        try:
            if raw_str.startswith("{"):
                parsed = json.loads(raw_str)
            else:
                p = Path(raw_str)
                if not p.is_file():
                    return json.dumps({"ok": False, "error": f"file not found: {p}"})
                parsed = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            return json.dumps({"ok": False, "error": f"invalid JSON: {exc}"})

        if not isinstance(parsed, dict):
            return json.dumps({"ok": False, "error": "backup root must be a JSON object"})
        fmt = str(parsed.get("format") or "")
        if fmt and not fmt.startswith("phantomshade-backup"):
            return json.dumps({"ok": False, "error": f"unsupported backup format: {fmt}"})
        cfg_in = parsed.get("config")
        if not isinstance(cfg_in, dict):
            return json.dumps({"ok": False, "error": "missing or invalid 'config' object"})

        flat_entries = _flatten_config_for_validation(cfg_in)
        if not flat_entries:
            return json.dumps({"ok": False, "error": "backup 'config' contains no valid settings"})

        validated_updates: list[tuple[str, Any]] = []
        for path, val in flat_entries:
            if path == "token":
                if isinstance(val, str) and val and val != "***REDACTED***":
                    validated_updates.append((path, val))
                continue
            ok, err, coerced = config_schema.validate_value(path, val)
            if not ok:
                return json.dumps({"ok": False, "error": f"schema validation failed: {err}"})
            validated_updates.append((path, coerced))

        shell2_in = parsed.get("shell2Prefs")
        if shell2_in is not None and not isinstance(shell2_in, dict):
            return json.dumps({"ok": False, "error": "invalid 'shell2Prefs' object"})
        app_in = parsed.get("appearance")
        if app_in is not None and not isinstance(app_in, dict):
            return json.dumps({"ok": False, "error": "invalid 'appearance' object"})
        macros_in = parsed.get("macros")
        if macros_in is not None and not isinstance(macros_in, list):
            return json.dumps({"ok": False, "error": "invalid 'macros' array"})
        aliases_in = parsed.get("aliases")
        if aliases_in is not None and not isinstance(aliases_in, dict):
            return json.dumps({"ok": False, "error": "invalid 'aliases' object"})

        # Atomic rollback snapshot
        cfg_snapshot = copy.deepcopy(self.cfg)
        prefs_snapshot = dnd.load_shell2_prefs()
        app_snapshot = appearance_mod.load_appearance(self.cfg)
        old_locale = i18n.get_locale()

        try:
            for path, coerced in validated_updates:
                config_schema.set_by_path(self.cfg, path, coerced)
            config_schema.migrate_and_fill(self.cfg)
            save_config(self.cfg)

            if isinstance(shell2_in, dict):
                dnd.save_shell2_prefs(shell2_in)
            if isinstance(app_in, dict):
                merged_app = dict(app_snapshot)
                merged_app.update(appearance_mod.sanitize_appearance_patch(app_in))
                appearance_mod.save_appearance(merged_app)
                pe = getattr(self, "_pet_engine", None)
                if pe is not None and isinstance(getattr(pe, "appearance", None), dict):
                    pe.appearance.update(merged_app)
            if macros_in is not None or aliases_in is not None:
                try:
                    from ..macro_engine import MacroStore

                    ms = MacroStore()
                    if isinstance(macros_in, list):
                        ms.set_macros(macros_in)
                    if isinstance(aliases_in, dict):
                        ms.set_aliases({str(k): str(v) for k, v in aliases_in.items()})
                except Exception:
                    pass

            new_locale = str(config_schema.get_by_path(self.cfg, "ui.locale", old_locale) or old_locale)
            i18n.set_locale(new_locale)
            if hasattr(self, "_rebuild_tray"):
                self._rebuild_tray()
            if hasattr(self, "broadcast_i18n_changed"):
                self.broadcast_i18n_changed(new_locale)
            return json.dumps({"ok": True, "restoredKeys": len(validated_updates), "locale": new_locale}, ensure_ascii=False)
        except Exception as exc:
            # Rollback everything
            self.cfg.clear()
            self.cfg.update(cfg_snapshot)
            save_config(self.cfg)
            dnd.save_shell2_prefs(prefs_snapshot)
            appearance_mod.save_appearance(app_snapshot)
            i18n.set_locale(old_locale)
            log.exception("import_settings_backup failed; rolled back")
            return json.dumps({"ok": False, "error": f"import aborted and rolled back: {exc}"}, ensure_ascii=False)

    def pick_and_import_settings_backup(self) -> str:
        win = getattr(self, "main_window", None) or getattr(self, "window", None)
        if win is None or not hasattr(win, "create_file_dialog"):
            return json.dumps({"ok": False, "error": "File dialog unavailable"})
        try:
            import webview

            selected = win.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                directory=str(exports_dir()),
                file_types=("JSON (*.json)", "All files (*.*)"),
            )
            if not selected:
                return json.dumps({"ok": False, "cancelled": True})
            chosen = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
            return import_settings_backup(self, chosen)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

    def open_config_folder(self) -> str:
        folder = data_dir()
        opened = win32_utils.open_folder_in_explorer(folder)
        return json.dumps({"ok": True, "opened": opened, "path": str(folder)}, ensure_ascii=False)

    def open_log_folder(self) -> str:
        folder = log_path().parent
        folder.mkdir(parents=True, exist_ok=True)
        opened = win32_utils.open_folder_in_explorer(folder)
        return json.dumps({"ok": True, "opened": opened, "path": str(folder)}, ensure_ascii=False)

    def reset_settings_section(self, section: str = "appearance") -> str:
        sec = str(section or "").strip().lower()
        if sec not in ("appearance", "all"):
            return json.dumps({"ok": False, "error": f"unknown reset section: {section}"})

        if sec == "appearance":
            for key in APPEARANCE_RESET_KEYS:
                spec = config_schema.SCHEMA_BY_PATH.get(key)
                if spec is not None:
                    config_schema.set_by_path(self.cfg, key, copy.deepcopy(spec.default))
            self.cfg["petScale"] = config_schema.get_by_path(self.cfg, "appearance.scale", 1.0)
            save_config(self.cfg)
            app_data = appearance_mod.load_appearance(self.cfg)
            for ak in ("scale", "flipH", "idleOpacity", "hoverOpacity", "glowColor"):
                app_data[ak] = copy.deepcopy(appearance_mod.APPEARANCE_DEFAULTS[ak])
            appearance_mod.save_appearance(app_data)
            pe = getattr(self, "_pet_engine", None)
            if pe is not None and isinstance(getattr(pe, "appearance", None), dict):
                pe.appearance.update(app_data)
            return json.dumps({"ok": True, "section": "appearance"}, ensure_ascii=False)

        # Full reset ("all"): preserve local HTTP token & onboarding marker so workspace remains paired locally
        saved_token = str(self.cfg.get("token") or "")
        welcome_shown = bool(self.cfg.get("hints", {}).get("welcomeShown", False))
        fresh = config_schema.build_defaults()
        if saved_token:
            fresh["token"] = saved_token
        fresh.setdefault("hints", {})["welcomeShown"] = welcome_shown
        self.cfg.clear()
        self.cfg.update(fresh)
        save_config(self.cfg)
        dnd.save_shell2_prefs(dnd.SHELL2_PREFS_DEFAULTS)
        appearance_mod.save_appearance(appearance_mod.APPEARANCE_DEFAULTS)
        loc = i18n.set_locale(str(fresh.get("ui", {}).get("locale", i18n.DEFAULT_LOCALE)))
        if hasattr(self, "_rebuild_tray"):
            self._rebuild_tray()
        if hasattr(self, "broadcast_i18n_changed"):
            self.broadcast_i18n_changed(loc)
        return json.dumps({"ok": True, "section": "all", "locale": loc}, ensure_ascii=False)

    # ── #30 Onboarding Wizard Status ──────────────────────────
    def get_onboarding_status(self) -> str:
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        hints = cfg.get("hints", {}) if isinstance(cfg.get("hints"), dict) else {}
        completed = bool(hints.get("welcomeShown", False))
        return json.dumps(
            {
                "completed": completed,
                "locale": i18n.get_locale(),
                "theme": config_schema.get_by_path(cfg, "ui.theme", "dark"),
                "bgTheme": config_schema.get_by_path(cfg, "ui.bgTheme", "midnight"),
                "accentPreset": config_schema.get_by_path(cfg, "ui.accentPreset", "purple"),
                "residentEnabled": bool(config_schema.get_by_path(cfg, "pet.residentEnabled", True)),
                "autostart": is_autostart_enabled(),
                "closeBehavior": config_schema.get_by_path(cfg, "ui.closeBehavior", "minimize_to_tray"),
                "wsPort": int(config_schema.get_by_path(cfg, "ws.port", 47826) or 47826),
            },
            ensure_ascii=False,
        )

    def complete_onboarding(self, skipped: bool = False) -> str:
        self.cfg.setdefault("hints", {})["welcomeShown"] = True
        save_config(self.cfg)
        return json.dumps({"ok": True, "completed": True, "skipped": bool(skipped)}, ensure_ascii=False)

    def reset_onboarding(self) -> str:
        self.cfg.setdefault("hints", {})["welcomeShown"] = False
        save_config(self.cfg)
        return json.dumps({"ok": True, "completed": False}, ensure_ascii=False)

    for fn_name, fn in (
        ("check_port_conflict", check_port_conflict),
        ("get_network_settings", get_network_settings),
        ("save_network_settings", save_network_settings),
        ("export_settings_backup", export_settings_backup),
        ("import_settings_backup", import_settings_backup),
        ("pick_and_import_settings_backup", pick_and_import_settings_backup),
        ("open_config_folder", open_config_folder),
        ("open_log_folder", open_log_folder),
        ("reset_settings_section", reset_settings_section),
        ("get_onboarding_status", get_onboarding_status),
        ("complete_onboarding", complete_onboarding),
        ("reset_onboarding", reset_onboarding),
    ):
        register(fn_name, fn)
