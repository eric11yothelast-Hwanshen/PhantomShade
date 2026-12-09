"""Shell 2 Notification Center, Multi-Monitor Toast & DND Bridge API (Contract C3, #21-#24, #28)."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from typing import Any, Callable
from xml.sax.saxutils import escape as xml_escape

from .. import config_schema, display_guard, dnd, i18n, win32_utils

log = logging.getLogger(__name__)

TOAST_DIMENSIONS: dict[str, tuple[int, int]] = {
    "small": (300, 92),
    "medium": (360, 112),
    "large": (440, 142),
}

_SOURCE_TITLES: dict[str, str] = {
    "agent-hook": "AI Agent",
    "voice": "Voice Wake",
    "phone": "Android Phone",
    "system": "PhantomShade",
}


def send_windows_native_toast(title: str, body: str, app_id: str = "PhantomShade") -> bool:
    """Best-effort native Windows toast notification (#23); silently returns False on failure."""
    if sys.platform != "win32":
        return False
    clean_title = str(title or "PhantomShade").strip()[:120] or "PhantomShade"
    clean_body = str(body or "").strip()[:500]
    if not clean_body:
        return False

    try:
        import win10toast  # type: ignore[import-not-found]

        toaster = win10toast.ToastNotifier()
        toaster.show_toast(clean_title, clean_body, duration=5, threaded=True)
        return True
    except Exception:
        pass

    try:
        safe_title = xml_escape(clean_title)
        safe_body = xml_escape(clean_body)
        safe_app = xml_escape(str(app_id or "PhantomShade")).replace("'", "''")
        ps_script = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
            "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null; "
            f"$xmlStr = '<toast><visual><binding template=\"ToastGeneric\"><text>{safe_title}</text><text>{safe_body}</text></binding></visual></toast>'; "
            "$doc = New-Object Windows.Data.Xml.Dom.XmlDocument; "
            "$doc.LoadXml($xmlStr); "
            "$toast = New-Object Windows.UI.Notifications.ToastNotification $doc; "
            f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{safe_app}').Show($toast)"
        )
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=creationflags,
        )
        return proc.returncode == 0
    except Exception:
        log.debug("Windows native toast failed; silent fallback active", exc_info=True)
        return False


def format_toast_preview(
    text: str,
    *,
    title: str = "",
    source: str = "system",
    content_level: str = "sender_preview",
    preview_length: int = 200,
) -> dict[str, str]:
    """Format toast title & body according to `toast.contentLevel` and `time.previewLength`."""
    src_label = _SOURCE_TITLES.get(str(source or "system"), str(source or "PhantomShade"))
    clean_title = str(title or "").strip() or src_label
    clean_text = str(text or "").strip()
    limit = max(40, min(1000, int(preview_length or 200)))
    lvl = str(content_level or "sender_preview").strip().lower()

    if lvl == "app_only":
        return {"title": src_label, "body": "", "source": str(source or "system"), "contentLevel": "app_only"}

    if lvl == "sender_preview":
        cap = min(limit, 120)
        body = clean_text if len(clean_text) <= cap else clean_text[: max(1, cap - 1)].rstrip() + "…"
        return {"title": clean_title, "body": body, "source": str(source or "system"), "contentLevel": "sender_preview"}

    body = clean_text if len(clean_text) <= limit else clean_text[: max(1, limit - 1)].rstrip() + "…"
    return {"title": clean_title, "body": body, "source": str(source or "system"), "contentLevel": "full_preview"}


def _resolve_pet_rect(api: Any) -> tuple[int, int, int, int] | None:
    win = getattr(api, "window", None)
    if win is not None:
        hwnd = win32_utils.hwnd_of(win)
        if hwnd:
            try:
                rect = win32_utils.get_window_rect(hwnd)
                if rect[2] > 0 and rect[3] > 0:
                    return rect
            except Exception:
                pass
    cfg = getattr(api, "cfg", None)
    if isinstance(cfg, dict):
        return (int(cfg.get("x", 120) or 120), int(cfg.get("y", 120) or 120), 260, 340)
    return None


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Attach notification center, multi-monitor toast, and DND methods onto `PetApi`."""
    state: dict[str, Any] = {
        "active_toast": None,
        "last_dispatch": None,
    }

    def _native_sender() -> Callable[[str, str, str], bool]:
        override = getattr(api, "_notify_native_sender", None)
        if callable(override):
            return override
        return send_windows_native_toast

    def _dispatch_toast(payload: dict[str, Any]) -> dict[str, Any]:
        cfg = api.cfg if isinstance(getattr(api, "cfg", None), dict) else {}
        prefs = dnd.load_shell2_prefs()
        mode = str(payload.get("mirrorMode") or dnd.resolve_mirror_mode(cfg, prefs)).lower()
        if mode not in dnd.VALID_MIRROR_MODES:
            mode = "both"

        monitors = win32_utils.enumerate_monitors()
        screen_mode = str(config_schema.get_by_path(cfg, "notify.screenMode", "primary") or "primary")
        raw_idx = int(prefs.get("notifyMonitorIndex", -1))
        eff_idx, fell_back = display_guard.validate_target_screen_index(
            raw_idx if raw_idx >= 0 else None, monitors
        )
        pet_rect = _resolve_pet_rect(api)
        target_mon = win32_utils.resolve_target_monitor(
            screen_mode,
            pet_rect=pet_rect,
            screen_index=(eff_idx if raw_idx >= 0 else None),
            monitors=monitors,
        )

        toast_cfg = cfg.get("toast", {}) if isinstance(cfg.get("toast"), dict) else {}
        size_key = str(toast_cfg.get("size", "medium") or "medium").lower()
        w, h = TOAST_DIMENSIONS.get(size_key, TOAST_DIMENSIONS["medium"])
        pos_key = str(prefs.get("toastPositionExt") or toast_cfg.get("position", "bottom_right") or "bottom_right")
        tx, ty = win32_utils.compute_toast_position(
            target_mon["work"],
            w,
            h,
            pos_key,
            pet_rect=pet_rect,
        )
        dur_sec = max(3, min(30, int(toast_cfg.get("durationSec", 5) or 5)))
        content_level = str(toast_cfg.get("contentLevel", "sender_preview") or "sender_preview")
        preview_len = int(config_schema.get_by_path(cfg, "time.previewLength", 200) or 200)
        formatted = format_toast_preview(
            str(payload.get("fullText") or payload.get("text") or ""),
            title=str(payload.get("title") or ""),
            source=str(payload.get("source") or "system"),
            content_level=content_level,
            preview_length=preview_len,
        )
        now_ms = int(time.time() * 1000)
        toast_obj = {
            "id": f"toast-{now_ms}",
            "title": formatted["title"],
            "text": formatted["body"],
            "fullText": str(payload.get("fullText") or payload.get("text") or ""),
            "level": str(payload.get("level") or "info"),
            "source": str(payload.get("source") or "system"),
            "size": size_key,
            "width": w,
            "height": h,
            "position": pos_key,
            "bgColor": str(toast_cfg.get("bgColor", "") or ""),
            "contentLevel": content_level,
            "durationSec": dur_sec,
            "ttlMs": dur_sec * 1000,
            "hour12": bool(config_schema.get_by_path(cfg, "time.hour12", False)),
            "soundEnabled": bool(config_schema.get_by_path(cfg, "notify.soundEnabled", True)),
            "celebration": bool(payload.get("celebration", False)),
            "ts": now_ms,
            "x": tx,
            "y": ty,
            "targetMonitor": target_mon,
            "fellBackToPrimary": fell_back,
            "mirrorMode": mode,
        }

        native_ok = False
        native_allowed = bool(config_schema.get_by_path(cfg, "notify.nativeEnabled", True))
        if mode == "native" or (mode == "both" and native_allowed):
            try:
                sender = _native_sender()
                native_ok = bool(sender(formatted["title"], formatted["body"] or toast_obj["fullText"], "PhantomShade"))
            except Exception:
                native_ok = False

        toast_ok = False
        toast_allowed = bool(toast_cfg.get("enabled", True))
        if mode == "toast" or (mode == "both" and toast_allowed):
            state["active_toast"] = toast_obj
            toast_ok = True
            aux_open = getattr(api, "on_open_aux_window", None)
            toast_win = None
            if callable(aux_open):
                try:
                    toast_win = aux_open("toast")
                except Exception:
                    log.debug("open toast aux window failed", exc_info=True)
            if toast_win is None and hasattr(api, "aux_windows"):
                toast_win = api.aux_windows.get("toast")
            if toast_win is not None:
                hwnd = win32_utils.hwnd_of(toast_win)
                if hwnd:
                    win32_utils.resize_window_to(hwnd, tx, ty, w, h)
                eval_fn = getattr(toast_win, "evaluate_js", None)
                if callable(eval_fn):
                    try:
                        js_payload = json.dumps(toast_obj, ensure_ascii=False)
                        eval_fn(f"window.PhantomToast && window.PhantomToast.show && window.PhantomToast.show({js_payload})")
                    except Exception:
                        log.debug("toast evaluate_js failed", exc_info=True)

        overall_ok = (
            True
            if mode == "bubble"
            else (native_ok if mode == "native" else (toast_ok if mode == "toast" else (toast_ok or native_ok)))
        )
        result = {
            "ok": overall_ok,
            "mode": mode,
            "nativeOk": native_ok,
            "toastOk": toast_ok,
            "fellBackToPrimary": fell_back,
            "targetMonitor": target_mon,
            "toast": toast_obj,
        }
        state["last_dispatch"] = result
        return result

    srv = getattr(api, "server", None)
    if srv is not None:
        srv.on_toast_dispatch = _dispatch_toast

    def _build_notify_snapshot(self) -> dict[str, Any]:
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        prefs = dnd.load_shell2_prefs()
        monitors = win32_utils.enumerate_monitors()
        screen_mode = str(config_schema.get_by_path(cfg, "notify.screenMode", "primary") or "primary")
        raw_idx = int(prefs.get("notifyMonitorIndex", -1))
        eff_idx, fell_back = display_guard.validate_target_screen_index(
            raw_idx if raw_idx >= 0 else None, monitors
        )
        if raw_idx >= 0 and fell_back:
            prefs = dnd.update_shell2_prefs({"notifyMonitorIndex": -1})
            raw_idx = -1
            # Explicit mode is stored as `all` + monitorIndex; when the chosen
            # monitor disappears, return to `primary` so UI and runtime agree.
            if screen_mode == "all":
                self.set_setting("notify.screenMode", "primary")
                screen_mode = "primary"

        target_mon = win32_utils.resolve_target_monitor(
            screen_mode,
            pet_rect=_resolve_pet_rect(self),
            screen_index=(eff_idx if raw_idx >= 0 else None),
            monitors=monitors,
        )
        dnd_status = (
            self.server.get_dnd_status()
            if getattr(self, "server", None) is not None and hasattr(self.server, "get_dnd_status")
            else dnd.evaluate_dnd(cfg, prefs=prefs)
        )
        toast_cfg = dict(cfg.get("toast", {})) if isinstance(cfg.get("toast"), dict) else {}
        if prefs.get("toastPositionExt"):
            toast_cfg["position"] = prefs["toastPositionExt"]
        return {
            "notify": {
                "screenMode": "explicit" if raw_idx >= 0 else screen_mode,
                "monitorIndex": raw_idx,
                "nativeEnabled": bool(config_schema.get_by_path(cfg, "notify.nativeEnabled", True)),
                "soundEnabled": bool(config_schema.get_by_path(cfg, "notify.soundEnabled", True)),
            },
            "toast": toast_cfg,
            "bubble": {
                "ttlSec": int(config_schema.get_by_path(cfg, "bubble.ttlSec", 8) or 8),
            },
            "mirrorMode": dnd.resolve_mirror_mode(cfg, prefs),
            "dnd": bool(cfg.get("dnd", False)),
            "dndSchedule": {
                **(cfg.get("dndSchedule", {}) if isinstance(cfg.get("dndSchedule"), dict) else {}),
                "fullscreenAutoDnd": bool(prefs.get("fullscreenAutoDnd", False)),
                "whitelist": list(prefs.get("dndWhitelist") or []),
            },
            "dndStatus": dnd_status,
            "time": dict(cfg.get("time", {})) if isinstance(cfg.get("time"), dict) else {"hour12": False, "previewLength": 200},
            "monitors": monitors,
            "effectiveTargetMonitor": target_mon,
        }

    def get_notify_settings(self) -> str:
        return json.dumps(_build_notify_snapshot(self), ensure_ascii=False)

    def set_notify_prefs(self, patch_json: str) -> str:
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "payload must be an object"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        applied: dict[str, Any] = {}
        rejected: dict[str, str] = {}
        prefs_patch: dict[str, Any] = {}

        for raw_k, raw_v in patch.items():
            k = str(raw_k or "").strip()
            if k == "mirrorMode":
                mm = str(raw_v or "both").strip().lower()
                if mm not in dnd.VALID_MIRROR_MODES:
                    rejected[k] = f"invalid mirrorMode: {raw_v}"
                    continue
                prefs_patch["mirrorMode"] = mm
                self.set_setting("toast.enabled", mm in ("toast", "both"))
                self.set_setting("notify.nativeEnabled", mm in ("native", "both"))
                applied["mirrorMode"] = mm
            elif k == "notify.screenMode":
                mode_v = str(raw_v or "primary").strip().lower()
                if mode_v == "explicit":
                    prefs_patch["notifyMonitorIndex"] = max(0, int(dnd.load_shell2_prefs().get("notifyMonitorIndex", 0) or 0))
                    self.set_setting("notify.screenMode", "all")
                    applied["notify.screenMode"] = "explicit"
                else:
                    prefs_patch["notifyMonitorIndex"] = -1
                    if self.set_setting("notify.screenMode", mode_v):
                        applied["notify.screenMode"] = config_schema.get_by_path(self.cfg, "notify.screenMode")
                    else:
                        rejected[k] = f"invalid screenMode: {raw_v}"
            elif k in ("notify.monitorIndex", "notifyMonitorIndex"):
                try:
                    idx = int(raw_v)
                except (TypeError, ValueError):
                    rejected[k] = "expected int"
                    continue
                prefs_patch["notifyMonitorIndex"] = max(-1, idx)
                applied["notifyMonitorIndex"] = prefs_patch["notifyMonitorIndex"]
            elif k == "toast.position" and str(raw_v or "").strip().lower() == "above_pet":
                prefs_patch["toastPositionExt"] = "above_pet"
                self.set_setting("toast.position", "bottom_right")
                applied["toast.position"] = "above_pet"
            elif k == "toast.position":
                if self.set_setting("toast.position", raw_v):
                    prefs_patch["toastPositionExt"] = ""
                    applied["toast.position"] = config_schema.get_by_path(self.cfg, "toast.position")
                else:
                    rejected[k] = f"invalid toast.position: {raw_v}"
            elif k in ("dndSchedule.fullscreenAutoDnd", "fullscreenAutoDnd"):
                prefs_patch["fullscreenAutoDnd"] = bool(raw_v)
                applied["dndSchedule.fullscreenAutoDnd"] = bool(raw_v)
            elif k in ("dndSchedule.whitelist", "dndWhitelist"):
                wl = dnd.normalize_whitelist(raw_v)
                prefs_patch["dndWhitelist"] = wl
                applied["dndSchedule.whitelist"] = wl
            elif k == "toast.durationSec":
                try:
                    sec = max(3, min(30, int(raw_v)))
                except (TypeError, ValueError):
                    rejected[k] = "expected int 3..30"
                    continue
                if self.set_setting("toast.durationSec", sec):
                    applied["toast.durationSec"] = sec
                else:
                    rejected[k] = "apply failed"
            else:
                canonical = config_schema.resolve_key(k)
                ok, err, coerced = config_schema.validate_value(canonical, raw_v)
                if not ok:
                    rejected[k] = err
                    continue
                if self.set_setting(canonical, coerced):
                    applied[canonical] = config_schema.get_by_path(self.cfg, canonical)
                else:
                    rejected[k] = "apply failed"

        if prefs_patch:
            dnd.update_shell2_prefs(prefs_patch)

        return json.dumps(
            {
                "ok": len(rejected) == 0,
                "applied": applied,
                "rejected": rejected,
                "settings": _build_notify_snapshot(self),
            },
            ensure_ascii=False,
        )

    def list_monitors(self) -> str:
        return json.dumps(win32_utils.enumerate_monitors(), ensure_ascii=False)

    def get_dnd_status(self) -> str:
        if getattr(self, "server", None) is not None and hasattr(self.server, "get_dnd_status"):
            return json.dumps(self.server.get_dnd_status(), ensure_ascii=False)
        return json.dumps(dnd.evaluate_dnd(getattr(self, "cfg", {})), ensure_ascii=False)

    def send_test_notification(self, mode_override: str = "") -> str:
        """Send a test notification through the full pipeline including DND check (#22, #23)."""
        srv_obj = getattr(self, "server", None)
        if srv_obj is None:
            return json.dumps({"ok": False, "error": "server unavailable"})

        eff_mode = str(mode_override or "").strip().lower()
        if eff_mode not in dnd.VALID_MIRROR_MODES:
            eff_mode = dnd.resolve_mirror_mode(self.cfg)

        dnd_info = srv_obj.get_dnd_status() if hasattr(srv_obj, "get_dnd_status") else dnd.evaluate_dnd(self.cfg)
        state["last_dispatch"] = None
        title = i18n.tr("notify.test_title", default="PhantomShade Test Notification")
        body = i18n.tr(
            "notify.test_body",
            default="Notification preview — mode={mode}, target screen active.",
            mode=eff_mode,
        )
        srv_obj.push_bubble(
            body,
            level="info",
            source="system",
            title=title,
            mirror_mode=eff_mode,
        )
        suppressed = bool(dnd_info.get("active"))
        return json.dumps(
            {
                "ok": True,
                "suppressedByDnd": suppressed,
                "dndReason": dnd_info.get("reason", "off"),
                "mode": eff_mode,
                "dispatch": state.get("last_dispatch"),
                "message": (
                    i18n.tr("notify.test_suppressed_dnd", default="Recorded to history; popup suppressed by DND ({reason}).", reason=dnd_info.get("reason", "manual"))
                    if suppressed
                    else i18n.tr("notify.test_sent", default="Test notification dispatched ({mode}).", mode=eff_mode)
                ),
            },
            ensure_ascii=False,
        )

    def get_active_toast(self) -> str:
        return json.dumps(state.get("active_toast"), ensure_ascii=False)

    def dismiss_toast(self) -> bool:
        state["active_toast"] = None
        win = getattr(self, "aux_windows", {}).get("toast") if hasattr(self, "aux_windows") else None
        if win is not None:
            try:
                win.hide()
            except Exception:
                pass
        return True

    def query_history_advanced(self, params_json: str = "{}") -> str:
        try:
            params = json.loads(params_json) if isinstance(params_json, str) else (params_json or {})
            if not isinstance(params, dict):
                params = {}
        except Exception:
            params = {}
        srv_obj = getattr(self, "server", None)
        if srv_obj is None:
            return json.dumps({"items": [], "total": 0})
        if hasattr(srv_obj, "query_history_advanced"):
            res = srv_obj.query_history_advanced(
                query=str(params.get("query", "") or ""),
                source=str(params.get("source", "") or ""),
                level=str(params.get("level", "") or ""),
                since_ms=int(params.get("sinceMs", 0) or 0),
                until_ms=int(params.get("untilMs", 0) or 0),
                limit=int(params.get("limit", 50) or 50),
                offset=int(params.get("offset", 0) or 0),
            )
            return json.dumps(res, ensure_ascii=False)
        rows = srv_obj.get_history(
            limit=int(params.get("limit", 50) or 50),
            query=str(params.get("query", "") or ""),
            source=str(params.get("source", "") or ""),
        )
        return json.dumps({"items": list(reversed(rows)), "total": len(rows)}, ensure_ascii=False)

    def trigger_pairing_celebration(self, device_name: str = "", force: bool = False) -> str:
        """Dispatch desktop pairing celebration (toast + pet reaction + SPA event) unless disabled."""
        cfg = self.cfg if isinstance(getattr(self, "cfg", None), dict) else {}
        enabled = bool(config_schema.get_by_path(cfg, "link.celebrationEnabled", True))
        if not enabled and not bool(force):
            return json.dumps({"ok": True, "skipped": True, "reason": "disabled"}, ensure_ascii=False)

        dev = str(device_name or "").strip() or i18n.tr("pet.hover.phone", default="Phone")
        title = i18n.tr("link.celebration.title", default="Pairing Complete!")
        body = i18n.tr(
            "link.celebration.toast_body",
            default="{device} is now paired and connected.",
            device=dev,
        )

        srv_obj = getattr(self, "server", None)
        if srv_obj is not None and hasattr(srv_obj, "_store"):
            try:
                srv_obj._store.add_or_touch(body, level="success", source="phone")
            except Exception:
                log.debug("pairing celebration history store skipped", exc_info=True)

        res = _dispatch_toast(
            {
                "title": title,
                "text": body,
                "fullText": body,
                "level": "success",
                "source": "phone",
                "celebration": True,
                "mirrorMode": "toast",
            }
        )

        pet_payload = {
            "deviceName": dev,
            "title": title,
            "message": i18n.tr(
                "pet.celebration.paired",
                default="🎉 Paired with {device}!",
                device=dev,
            ),
        }
        pet_json = json.dumps(pet_payload, ensure_ascii=False)
        pet_targets: list[Any] = []
        seen_ids: set[int] = set()
        if getattr(self, "window", None) is not None:
            seen_ids.add(id(self.window))
            pet_targets.append(self.window)
        pm = getattr(self, "pet_manager", None)
        if pm is not None and hasattr(pm, "active_windows"):
            try:
                for pw in pm.active_windows():
                    if pw is not None and id(pw) not in seen_ids:
                        seen_ids.add(id(pw))
                        pet_targets.append(pw)
            except Exception:
                pass
        for win in pet_targets:
            eval_fn = getattr(win, "evaluate_js", None)
            if callable(eval_fn):
                try:
                    eval_fn(
                        f"window.Phantom && window.Phantom.onPairingSuccess && window.Phantom.onPairingSuccess({pet_json})"
                    )
                except Exception:
                    log.debug("pet pairing celebration eval skipped", exc_info=True)

        for main_attr in ("main_window", "console_window"):
            mwin = getattr(self, main_attr, None)
            eval_fn = getattr(mwin, "evaluate_js", None) if mwin is not None else None
            if callable(eval_fn):
                try:
                    eval_fn(
                        f"window.dispatchEvent(new CustomEvent('phantom.pairing_success',{{detail:{pet_json}}}))"
                    )
                except Exception:
                    log.debug("main pairing celebration eval skipped", exc_info=True)

        return json.dumps(
            {
                "ok": True,
                "skipped": False,
                "deviceName": dev,
                "toast": res.get("toast"),
            },
            ensure_ascii=False,
        )

    api.on_device_paired_celebrate = lambda info: api.trigger_pairing_celebration(
        str((info or {}).get("deviceName") or ""), False
    )

    for fn_name, fn in (
        ("get_notify_settings", get_notify_settings),
        ("set_notify_prefs", set_notify_prefs),
        ("list_monitors", list_monitors),
        ("get_dnd_status", get_dnd_status),
        ("send_test_notification", send_test_notification),
        ("get_active_toast", get_active_toast),
        ("dismiss_toast", dismiss_toast),
        ("query_history_advanced", query_history_advanced),
        ("trigger_pairing_celebration", trigger_pairing_celebration),
    ):
        register(fn_name, fn)
