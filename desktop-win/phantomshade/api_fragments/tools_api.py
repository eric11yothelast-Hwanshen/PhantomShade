"""JS-bridge fragment for Tools, Hooks Hub, Remote Phone Toolbox, Notifications/Audit,
Approval Rules, Silent Autostart, and Update Center (#50, #51, #54, #55, #56, #57, #100).

Zero side effects inside `install()`: stores are instantiated lazily on first call.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from .. import hooks_wizard, self_update, updater
from ..config import data_dir, save_config
from ..notif_center import ApprovalRuleEngine, NotifCenter
from ..version import APP_VERSION, RELEASES_URL
from ..win32_utils import is_autostart_enabled, set_autostart

log = logging.getLogger(__name__)

HTTP_PORT = 47825
_AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


def _get_ws(api: Any) -> Any:
    ws = getattr(api, "ws", None)
    if ws is not None:
        return ws
    ch = getattr(api, "command_handler", None)
    return getattr(ch, "ws", None) if ch is not None else None


def _ensure_notif_center(api: Any) -> NotifCenter:
    nc = getattr(api, "_notif_center", None)
    if nc is None:
        srv = getattr(api, "server", None)
        db_target = getattr(getattr(srv, "_store", None), "_db_target", None)
        dbp = Path(db_target) if db_target and db_target != ":memory:" else None
        nc = NotifCenter(db_path=dbp)
        api._notif_center = nc
    return nc


def _ensure_approval_engine(api: Any) -> ApprovalRuleEngine:
    eng = getattr(api, "_approval_engine", None)
    if eng is None:
        ws = _get_ws(api)
        audit_log = getattr(ws, "audit_log", None) if ws is not None else None
        eng = ApprovalRuleEngine(audit_log=audit_log)
        api._approval_engine = eng
    return eng


def _ensure_pending_map(api: Any) -> dict[str, dict[str, Any]]:
    pm = getattr(api, "_pending_approvals", None)
    if pm is None:
        pm = {}
        api._pending_approvals = pm
    return pm


# ── #56 Windows Autostart Silent Mode Helpers ───────────────────

def autostart_prefs_path() -> Path:
    return data_dir() / "autostart_prefs.json"


def _default_main_script() -> str:
    return str(Path(__file__).resolve().parents[2] / "main.py")


def build_autostart_command(
    frozen: bool,
    exe_path: str,
    script_path: str = "",
    silent: bool = False,
) -> str:
    """Build HKCU Run command string with optional `--resident` flag (#56)."""
    base = f'"{exe_path}"' if frozen else f'"{exe_path}" "{script_path}"'
    return f"{base} --resident" if silent else base


def load_autostart_prefs(path: Path | None = None) -> dict[str, Any]:
    p = path if path is not None else autostart_prefs_path()
    out = {"enabled": False, "silent": False}
    if p.is_file():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                out["enabled"] = bool(loaded.get("enabled", False))
                out["silent"] = bool(loaded.get("silent", False))
        except Exception:
            pass
    return out


def _save_autostart_prefs(enabled: bool, silent: bool, path: Path | None = None) -> None:
    p = path if path is not None else autostart_prefs_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="autostart.", suffix=".tmp", dir=str(p.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"enabled": bool(enabled), "silent": bool(silent)}, f, ensure_ascii=False, indent=2)
            f.flush()
        os.replace(tmp, p)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def apply_autostart_mode(
    enabled: bool,
    silent: bool = False,
    *,
    frozen: bool | None = None,
    exe_path: str | None = None,
    script_path: str | None = None,
    winreg_mod: Any = None,
    set_autostart_fn: Callable[..., bool] | None = None,
    prefs_path: Path | None = None,
) -> dict[str, Any]:
    """Enable/disable Windows autostart with normal vs `--resident` silent mode (#56)."""
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    exe = exe_path or sys.executable
    scr = script_path or _default_main_script()
    cmd = build_autostart_command(is_frozen, exe, scr, silent=bool(silent)) if enabled else ""

    fn = set_autostart_fn or set_autostart
    ok = bool(fn(bool(enabled), frozen=is_frozen, exe_path=exe, script_path=scr))

    # Append `--resident` in HKCU Run when silent mode is requested
    if enabled and silent:
        reg = winreg_mod
        if reg is None and sys.platform == "win32":
            try:
                import winreg as _winreg

                reg = _winreg
            except Exception:
                reg = None
        if reg is not None:
            try:
                with reg.OpenKey(reg.HKEY_CURRENT_USER, _AUTOSTART_REG_PATH, 0, reg.KEY_SET_VALUE) as k:
                    reg.SetValueEx(k, "PhantomShade", 0, reg.REG_SZ, cmd)
                ok = True
            except Exception:
                log.exception("silent autostart registry update failed")
                ok = False

    _save_autostart_prefs(bool(enabled), bool(silent), path=prefs_path)
    mode = "silent" if (enabled and silent) else ("normal" if enabled else "off")
    return {
        "ok": ok,
        "enabled": bool(enabled),
        "silent": bool(silent),
        "mode": mode,
        "command": cmd,
    }


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Register Tools, Hooks, Remote Toolbox, Notif/Audit, Rules, Autostart & Update methods."""

    # ── Wrap StateServer.push_approval for #55 Blacklist/Whitelist/Session rules ──
    srv = getattr(api, "server", None)
    if srv is not None and callable(getattr(srv, "push_approval", None)) and not getattr(srv, "_shell4_approval_wrapped", False):
        orig_push_approval = srv.push_approval

        def _wrapped_push_approval(payload: dict) -> None:
            pl = dict(payload or {})
            req_id = str(pl.get("requestId") or "")
            tool_name = str(pl.get("toolName") or "tool")
            summary = str(pl.get("summary") or "")
            engine = _ensure_approval_engine(api)
            res = engine.evaluate(tool_name, summary)
            if res.get("auto"):
                dec = str(res["decision"])
                engine.record_decision(
                    request_id=req_id,
                    tool_name=tool_name,
                    summary=summary,
                    decision=dec,
                    rule_type=str(res.get("ruleType") or "rule"),
                    matched_rule=str(res.get("matchedRule") or ""),
                    reason=str(res.get("reason") or ""),
                )
                approvals = getattr(srv, "approvals", None)
                if approvals is not None and req_id:
                    approvals.resolve(req_id, dec)
                if callable(getattr(srv, "push_bubble", None)):
                    icon = "🛑" if dec == "deny" else "✅"
                    lvl = "warn" if dec == "deny" else "info"
                    srv.push_bubble(
                        f"{icon} {tool_name}: {res.get('reason') or dec}",
                        lvl,
                        6000,
                        source="system",
                    )
                return

            # Interactive approval: track pending metadata + push C6 `approval.push`
            pending = _ensure_pending_map(api)
            if req_id:
                pending[req_id] = {
                    "requestId": req_id,
                    "toolName": tool_name,
                    "summary": summary,
                    "ts": int(time.time() * 1000),
                }
            ws = _get_ws(api)
            if ws is not None and hasattr(ws, "broadcast"):
                try:
                    ws.broadcast(
                        "approval.push",
                        {
                            "requestId": req_id,
                            "toolName": tool_name,
                            "summary": summary,
                            "expiresInSec": 45,
                            "source": "agent-hook",
                        },
                    )
                except Exception:
                    pass
            pl.setdefault("allowSessionSupported", True)
            orig_push_approval(pl)

        srv.push_approval = _wrapped_push_approval
        srv._shell4_approval_wrapped = True

    # ── #54 & #100 Notifications & Audit Center ──────────────
    def notif_query(self_api, filters_json: str = "") -> str:
        nc = _ensure_notif_center(self_api)
        try:
            flt = json.loads(filters_json) if isinstance(filters_json, str) and filters_json.strip() else (filters_json if isinstance(filters_json, dict) else {})
        except Exception:
            flt = {}
        res = nc.query_notifications(
            query=str(flt.get("query") or ""),
            source=str(flt.get("source") or ""),
            level=str(flt.get("level") or ""),
            date_from=str(flt.get("dateFrom") or ""),
            date_to=str(flt.get("dateTo") or ""),
            ts_from=flt.get("tsFrom"),
            ts_to=flt.get("tsTo"),
            limit=int(flt.get("limit") or 200),
            offset=int(flt.get("offset") or 0),
        )
        return json.dumps(res, ensure_ascii=False)

    def notif_delete(self_api, row_id: int) -> str:
        nc = _ensure_notif_center(self_api)
        return json.dumps({"ok": nc.delete_notification(int(row_id))})

    def notif_delete_batch(self_api, ids_json: str) -> str:
        nc = _ensure_notif_center(self_api)
        try:
            ids = json.loads(ids_json) if isinstance(ids_json, str) else list(ids_json or [])
            deleted = nc.delete_notifications_batch([int(x) for x in ids])
            return json.dumps({"ok": True, "deleted": deleted})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

    def notif_prune_older(self_api, days: int = 30) -> str:
        nc = _ensure_notif_center(self_api)
        deleted = nc.prune_older_than_days(int(days or 0))
        return json.dumps({"ok": True, "deleted": deleted})

    def notif_export(self_api, fmt: str = "csv", filters_json: str = "") -> str:
        nc = _ensure_notif_center(self_api)
        try:
            flt = json.loads(filters_json) if isinstance(filters_json, str) and filters_json.strip() else (filters_json if isinstance(filters_json, dict) else {})
        except Exception:
            flt = {}
        try:
            out_path = nc.export_notifications(
                fmt=fmt,
                query=str(flt.get("query") or ""),
                source=str(flt.get("source") or ""),
                level=str(flt.get("level") or ""),
                date_from=str(flt.get("dateFrom") or ""),
                date_to=str(flt.get("dateTo") or ""),
            )
            return json.dumps({"ok": True, "path": out_path, "format": str(fmt).lower()}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def audit_query_advanced(self_api, filters_json: str = "") -> str:
        nc = _ensure_notif_center(self_api)
        try:
            flt = json.loads(filters_json) if isinstance(filters_json, str) and filters_json.strip() else (filters_json if isinstance(filters_json, dict) else {})
        except Exception:
            flt = {}
        rows = nc.query_audit(
            limit=int(flt.get("limit") or 200),
            result=str(flt.get("result") or ""),
            device_id=str(flt.get("deviceId") or ""),
            msg_type=str(flt.get("type") or ""),
            query=str(flt.get("query") or ""),
            date_from=str(flt.get("dateFrom") or ""),
            date_to=str(flt.get("dateTo") or ""),
        )
        return json.dumps(rows, ensure_ascii=False)

    # ── #55 Approval Rules, Session Memory & History ─────────
    def approval_rules_get(self_api) -> str:
        eng = _ensure_approval_engine(self_api)
        data = eng.get_rules()
        data["sessionAllowed"] = eng.list_session_allowed()
        return json.dumps(data, ensure_ascii=False)

    def approval_rules_save(self_api, rules_json: str) -> str:
        eng = _ensure_approval_engine(self_api)
        try:
            payload = json.loads(rules_json) if isinstance(rules_json, str) else rules_json
            saved = eng.save_rules(payload)
            saved["sessionAllowed"] = eng.list_session_allowed()
            return json.dumps({"ok": True, "rules": saved}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def approval_session_list(self_api) -> str:
        eng = _ensure_approval_engine(self_api)
        return json.dumps(eng.list_session_allowed(), ensure_ascii=False)

    def approval_session_clear(self_api) -> str:
        eng = _ensure_approval_engine(self_api)
        return json.dumps({"ok": True, "cleared": eng.clear_session_allowed()})

    def approval_history_list(self_api, limit: int = 100, decision: str = "") -> str:
        eng = _ensure_approval_engine(self_api)
        return json.dumps(eng.list_history(limit=int(limit or 100), decision=str(decision or "")), ensure_ascii=False)

    def approval_pending_list(self_api) -> str:
        pending = _ensure_pending_map(self_api)
        now_ms = int(time.time() * 1000)
        # Drop approvals older than 60 seconds
        for k in [k for k, v in pending.items() if (now_ms - int(v.get("ts") or 0)) > 60_000]:
            pending.pop(k, None)
        return json.dumps(list(pending.values()), ensure_ascii=False)

    def resolve_approval_with_session(
        self_api,
        request_id: str,
        decision: str,
        remember_session: bool = False,
    ) -> str:
        rid = str(request_id or "").strip()
        dec = str(decision or "ask").strip().lower()
        if dec not in ("allow", "deny", "ask"):
            return json.dumps({"ok": False, "error": f"Invalid decision: {decision}"})

        pending = _ensure_pending_map(self_api)
        meta = pending.pop(rid, {}) if rid else {}
        tool_name = str(meta.get("toolName") or "tool")
        summary = str(meta.get("summary") or "")
        eng = _ensure_approval_engine(self_api)

        session_key = ""
        rule_type = "manual"
        reason = ""
        if remember_session and dec == "allow":
            session_key = eng.allow_for_session(tool_name)
            rule_type = "session"
            reason = f"Allowed {tool_name} for this session"

        srv_obj = getattr(self_api, "server", None)
        approvals = getattr(srv_obj, "approvals", None) if srv_obj is not None else None
        if approvals is not None and rid:
            approvals.resolve(rid, dec)

        eng.record_decision(
            request_id=rid,
            tool_name=tool_name,
            summary=summary,
            decision=dec,
            rule_type=rule_type,
            matched_rule=session_key,
            reason=reason,
        )
        return json.dumps(
            {"ok": True, "requestId": rid, "decision": dec, "sessionKey": session_key},
            ensure_ascii=False,
        )

    # ── #50 Extensible AI Agent Hooks Hub ────────────────────
    def hooks_list_agents(self_api) -> str:
        return json.dumps(hooks_wizard.detect_agents(), ensure_ascii=False)

    def hooks_preview_diff(self_api, agent_id: str) -> str:
        return json.dumps(hooks_wizard.preview_hook_config(agent_id), ensure_ascii=False)

    def hooks_install(self_api, agent_id: str) -> str:
        return json.dumps(hooks_wizard.install_hook_config(agent_id), ensure_ascii=False)

    def hooks_uninstall(self_api, agent_id: str) -> str:
        return json.dumps(hooks_wizard.uninstall_hook_config(agent_id), ensure_ascii=False)

    def hooks_health_check(self_api) -> str:
        return json.dumps(hooks_wizard.check_local_health(port=HTTP_PORT), ensure_ascii=False)

    # ── #51 Remote Phone Toolbox ─────────────────────────────
    def tools_find_my_phone(self_api, duration_sec: int = 30) -> str:
        ws = _get_ws(self_api)
        dur = max(5, min(120, int(duration_sec or 30)))
        if ws is None or not hasattr(ws, "broadcast"):
            return json.dumps({"ok": False, "offline": True, "error": "WebSocket unavailable"})
        ws.broadcast("findmyphone.ring", {"durationSec": dur})
        dispatcher = getattr(self_api, "_dispatch_phone_reaction", None)
        if callable(dispatcher):
            try:
                dispatcher("find_phone", duration_sec=dur)
            except Exception:
                log.debug("find_phone reaction dispatch skipped", exc_info=True)
        return json.dumps({"ok": True, "durationSec": dur})

    def tools_push_url_to_phone(self_api, url: str) -> str:
        clean = str(url or "").strip()
        if not _URL_RE.match(clean):
            return json.dumps({"ok": False, "error": "URL must start with http:// or https://"})
        ws = _get_ws(self_api)
        if ws is None or not hasattr(ws, "broadcast"):
            return json.dumps({"ok": False, "offline": True, "error": "WebSocket unavailable"})
        ws.broadcast("url.open", {"url": clean[:500]})
        return json.dumps({"ok": True, "url": clean[:500]}, ensure_ascii=False)

    def tools_push_reminder_to_phone(self_api, text: str, level: str = "info") -> str:
        clean = str(text or "").strip()
        if not clean:
            return json.dumps({"ok": False, "error": "Reminder text cannot be empty"})
        lvl = level if level in ("info", "success", "warn", "error") else "info"
        ws = _get_ws(self_api)
        if ws is None or not hasattr(ws, "broadcast"):
            return json.dumps({"ok": False, "offline": True, "error": "WebSocket unavailable"})
        ws.broadcast("bubble.notify", {"text": clean[:500], "level": lvl, "ttlMs": 10000})
        return json.dumps({"ok": True, "text": clean[:500], "level": lvl}, ensure_ascii=False)

    def tools_get_phone_status(self_api, refresh: bool = False) -> str:
        ws = _get_ws(self_api)
        if ws is None:
            return json.dumps({"connected": False, "clientCount": 0, "devices": {}, "rtt": {}, "paired": []})
        if refresh and hasattr(ws, "broadcast"):
            try:
                ws.broadcast("device.status.request", {})
            except Exception:
                pass
        statuses = ws.get_device_statuses() if hasattr(ws, "get_device_statuses") else {}
        rtt = ws.get_rtt_summary() if hasattr(ws, "get_rtt_summary") else {}
        paired: list[dict[str, Any]] = []
        if hasattr(self_api, "list_paired_devices"):
            try:
                paired = json.loads(self_api.list_paired_devices())
            except Exception:
                paired = []
        client_count = int(getattr(ws, "client_count", 0) or 0)
        auth_count = int(getattr(ws, "authenticated_count", 0) or 0)
        return json.dumps(
            {
                "connected": (client_count > 0 or auth_count > 0),
                "clientCount": client_count,
                "authenticatedCount": auth_count,
                "devices": statuses,
                "rtt": rtt,
                "paired": paired,
            },
            ensure_ascii=False,
        )

    def tools_toggle_phone_pet(self_api, visible: Any = True) -> str:
        want_visible = bool(visible)
        ws = _get_ws(self_api)
        client_count = int(getattr(ws, "client_count", 0) or 0) if ws else 0
        auth_count = int(getattr(ws, "authenticated_count", 0) or 0) if ws else 0
        if ws is None or not hasattr(ws, "broadcast") or (client_count == 0 and auth_count == 0):
            return json.dumps(
                {
                    "ok": False,
                    "offline": True,
                    "supported": True,
                    "visible": want_visible,
                    "message": "No phone connected to receive pet.state",
                },
                ensure_ascii=False,
            )
        state = "visible" if want_visible else "hidden"
        try:
            ws.broadcast(
                "pet.state",
                {
                    "state": state,
                    "visible": want_visible,
                    "reason": "desktop-toolbox",
                    "origin": "desktop",
                },
            )
            return json.dumps(
                {"ok": True, "offline": False, "supported": True, "visible": want_visible, "state": state},
                ensure_ascii=False,
            )
        except Exception as exc:
            return json.dumps({"ok": False, "supported": False, "error": str(exc)}, ensure_ascii=False)

    # ── #56 Windows Autostart Silent Mode ────────────────────
    def get_autostart_mode(self_api) -> str:
        prefs = load_autostart_prefs()
        reg_enabled = bool(is_autostart_enabled())
        cfg_enabled = bool((getattr(self_api, "cfg", {}) or {}).get("autostart", False))
        enabled = reg_enabled if sys.platform == "win32" else bool(prefs.get("enabled") or cfg_enabled)
        silent = bool(prefs.get("silent", False))
        mode = "silent" if (enabled and silent) else ("normal" if enabled else "off")
        cmd = (
            build_autostart_command(
                bool(getattr(sys, "frozen", False)),
                sys.executable,
                _default_main_script(),
                silent=silent,
            )
            if enabled
            else ""
        )
        return json.dumps(
            {
                "enabled": enabled,
                "silent": silent,
                "mode": mode,
                "command": cmd,
                "registryActive": reg_enabled,
            },
            ensure_ascii=False,
        )

    def set_autostart_mode(self_api, enabled: bool, silent: bool = False) -> str:
        res = apply_autostart_mode(bool(enabled), bool(silent))
        cfg = getattr(self_api, "cfg", None)
        if isinstance(cfg, dict):
            cfg["autostart"] = bool(enabled)
            try:
                save_config(cfg)
            except Exception:
                pass
        return json.dumps(res, ensure_ascii=False)

    # ── #57 Update Center Integration ────────────────────────
    def update_center_get_status(self_api) -> str:
        cfg = getattr(self_api, "cfg", {}) or {}
        channel = str((cfg.get("update", {}) or {}).get("channel", "stable") or "stable")
        return json.dumps(
            {
                "currentVersion": APP_VERSION,
                "channel": channel,
                "canSelfUpdate": self_update.can_self_update(),
                "releasesUrl": RELEASES_URL,
                "updateState": self_update.get_state(),
            },
            ensure_ascii=False,
        )

    def update_center_set_channel(self_api, channel: str) -> str:
        ch = "beta" if str(channel or "").strip().lower() == "beta" else "stable"
        ok = bool(self_api.set_setting("update.channel", ch)) if callable(getattr(self_api, "set_setting", None)) else False
        return json.dumps({"ok": ok, "channel": ch})

    def update_center_check(self_api, channel: str | None = None) -> str:
        cfg = getattr(self_api, "cfg", {}) or {}
        if channel is not None and str(channel).strip().lower() in ("stable", "beta"):
            ch = str(channel).strip().lower()
            if callable(getattr(self_api, "set_setting", None)):
                self_api.set_setting("update.channel", ch)
        else:
            ch = str((cfg.get("update", {}) or {}).get("channel", "stable") or "stable")
        res = updater.check_update(ch)
        if res is None:
            return json.dumps(
                {
                    "ok": False,
                    "offline": True,
                    "channel": ch,
                    "currentVersion": APP_VERSION,
                    "updateState": self_update.get_state(),
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "ok": True,
                "offline": False,
                "channel": ch,
                "currentVersion": APP_VERSION,
                "canSelfUpdate": self_update.can_self_update(),
                "updateState": self_update.get_state(),
                **res,
            },
            ensure_ascii=False,
        )

    def update_center_download(self_api) -> str:
        res = self_api.download_update() if callable(getattr(self_api, "download_update", None)) else "unavailable"
        return json.dumps({"status": res, "updateState": self_update.get_state()}, ensure_ascii=False)

    def update_center_cancel(self_api) -> str:
        ok = bool(self_api.cancel_update()) if callable(getattr(self_api, "cancel_update", None)) else False
        return json.dumps({"ok": ok, "updateState": self_update.get_state()}, ensure_ascii=False)

    def update_center_apply(self_api) -> str:
        ok = bool(self_api.apply_update()) if callable(getattr(self_api, "apply_update", None)) else False
        return json.dumps({"ok": ok, "updateState": self_update.get_state()}, ensure_ascii=False)

    # ── Wrap open_palette to dynamically load Shell 4 palette_providers.js (#53) ──
    orig_open_palette = getattr(api, "open_palette", None)
    if callable(orig_open_palette) and not getattr(api, "_shell4_open_palette_wrapped", False):
        _PALETTE_INJECT_JS = (
            "(function(){"
            "try{"
            "if(window.PhantomPalette&&!window.__psPaletteProvidersLoaded&&document&&document.head){"
            "var s=document.createElement('script');"
            "s.src='palette_providers.js';"
            "document.head.appendChild(s);"
            "}"
            "}catch(_){}"
            "})();"
        )

        def _inject_palette_providers(win_obj: Any) -> None:
            if win_obj is not None and callable(getattr(win_obj, "evaluate_js", None)):
                try:
                    win_obj.evaluate_js(_PALETTE_INJECT_JS)
                except Exception:
                    log.debug("palette_providers injection skipped", exc_info=True)

        def wrapped_open_palette(self_api) -> bool:
            ok = bool(orig_open_palette())
            win = getattr(self_api, "palette_window", None)
            if ok and win is not None:
                if not getattr(win, "_shell4_palette_hooked", False):
                    events = getattr(win, "events", None)
                    loaded_ev = getattr(events, "loaded", None) if events is not None else None
                    if loaded_ev is not None:
                        try:
                            loaded_ev += lambda *_a, w=win: _inject_palette_providers(w)
                            win._shell4_palette_hooked = True
                        except Exception:
                            log.debug("palette loaded hook skipped", exc_info=True)
                _inject_palette_providers(win)
            return ok

        register("open_palette", wrapped_open_palette)
        api._shell4_open_palette_wrapped = True

    for name, fn in (
        ("notif_query", notif_query),
        ("notif_delete", notif_delete),
        ("notif_delete_batch", notif_delete_batch),
        ("notif_prune_older", notif_prune_older),
        ("notif_export", notif_export),
        ("audit_query_advanced", audit_query_advanced),
        ("approval_rules_get", approval_rules_get),
        ("approval_rules_save", approval_rules_save),
        ("approval_session_list", approval_session_list),
        ("approval_session_clear", approval_session_clear),
        ("approval_history_list", approval_history_list),
        ("approval_pending_list", approval_pending_list),
        ("resolve_approval_with_session", resolve_approval_with_session),
        ("hooks_list_agents", hooks_list_agents),
        ("hooks_preview_diff", hooks_preview_diff),
        ("hooks_install", hooks_install),
        ("hooks_uninstall", hooks_uninstall),
        ("hooks_health_check", hooks_health_check),
        ("tools_find_my_phone", tools_find_my_phone),
        ("tools_push_url_to_phone", tools_push_url_to_phone),
        ("tools_push_reminder_to_phone", tools_push_reminder_to_phone),
        ("tools_get_phone_status", tools_get_phone_status),
        ("tools_toggle_phone_pet", tools_toggle_phone_pet),
        ("get_autostart_mode", get_autostart_mode),
        ("set_autostart_mode", set_autostart_mode),
        ("update_center_get_status", update_center_get_status),
        ("update_center_set_channel", update_center_set_channel),
        ("update_center_check", update_center_check),
        ("update_center_download", update_center_download),
        ("update_center_cancel", update_center_cancel),
        ("update_center_apply", update_center_apply),
    ):
        register(name, fn)
