"""Flat JS-bridge facade for pywebview 5.4 (v0.8.1 bridge hotfix).

Why this module exists
----------------------
pywebview 5.4 builds the frontend ``window.pywebview.api`` object by recursively
walking ``dir(js_api)``, calling ``getattr`` on every public name and recursing
into non-callable objects (``webview/util.py`` -> ``get_functions``). ``PetApi``
owns many non-method collaborators (``server``, ``voice``, ``pet_manager``,
``hotkey_manager``, pywebview ``Window`` objects...). A single unreadable
attribute or a property that raises during that walk makes pywebview abandon the
whole API injection silently, leaving the frontend with an empty
``window.pywebview.api`` and every bridge call failing with
``Bridge method not available``.

``build_bridge_facade`` returns a flat object whose public surface is *only* the
registered JS-bridge methods, so pywebview's recursive scan has nothing to
recurse into and cannot fail. Internal attributes are still reachable through
attribute delegation because ``PetWindowManager`` (frozen C5 contract) receives
the bridge object as its ``api``; ``dir()`` never lists those internals, which is
all pywebview looks at.
"""
from __future__ import annotations

import inspect
import json
import logging
import types
from typing import Any, Iterable

log = logging.getLogger(__name__)

# Administrative helpers on PetApi that must never become JS-bridge methods.
_EXCLUDED_METHODS = frozenset({"attach", "register_method", "list_registered_methods"})

# Every method the desktop UI actually invokes (grep of ui/**/*.js + ui/**/*.html:
# safeBridgeCall / safeBridgeJson / safeBridgeCallWithOptions / ctx.safeCall /
# ctx.safeJson / callSilent / jsonSilent / pywebview.api.* / api.*()).
# If a name is missing from the packaged build, main.py logs
# "BRIDGE_SELFCHECK missing: ..." and shows a diagnostic bubble instead of
# shipping a silently broken bridge.
REQUIRED_BRIDGE_METHODS: tuple[str, ...] = (
    "ai_clear_api_key",
    "ai_get_presets",
    "ai_save_config",
    "ai_test_connection",
    "alias_list",
    "alias_save_all",
    "allow_firewall",
    "apply_update",
    "approval_history_list",
    "approval_pending_list",
    "approval_rules_get",
    "approval_rules_save",
    "approval_session_clear",
    "audit_query_advanced",
    "cancel_model_download",
    "chat_cancel_stream",
    "chat_clear_history",
    "chat_get_floating_size",
    "chat_get_state",
    "chat_retry_last",
    "chat_send_message",
    "chat_set_floating_size",
    "check_update",
    "check_update_sync",
    "clear_audit_log",
    "clear_custom_background",
    "clipboard_add_image",
    "clipboard_add_text",
    "clipboard_capture_local",
    "clipboard_clear_history",
    "clipboard_copy_item",
    "clipboard_delete_item",
    "clipboard_get_history",
    "clipboard_pick_image",
    "clipboard_push_item",
    "clipboard_set_max",
    "close_floating_chat",
    "close_mini_dock",
    "close_palette",
    "close_widget_card",
    "complete_onboarding",
    "copy_diagnostics",
    "copy_text",
    "decide",
    "detect_agent_configs",
    "disconnect_phone",
    "dismiss_toast",
    "download_models",
    "download_update",
    "drag_aux_window",
    "drag_aux_window_end",
    "drag_end",
    "drag_move",
    "export_diagnostics_zip",
    "export_history",
    "export_settings_backup",
    "get_about",
    "get_active_skin",
    "get_active_toast",
    "get_appearance",
    "get_audit_log",
    "get_autostart_mode",
    "get_command_history",
    "get_config_schema",
    "get_diagnostics_json",
    "get_dock_state_v2",
    "get_firewall_status",
    "get_history",
    "get_i18n_bundle",
    "get_network_settings",
    "get_notify_settings",
    "get_onboarding_status",
    "get_pairing_info",
    "get_palette_items",
    "get_pet_hover_info",
    "get_pet_interaction_config",
    "get_pet_rect",
    "get_pomodoro_state",
    "get_settings",
    "get_shell_state",
    "get_shortcuts_catalog",
    "get_skin_sound",
    "get_update_state",
    "get_voice_status",
    "get_widget_card_state",
    "hide_pet",
    "hooks_health_check",
    "hooks_install",
    "hooks_list_agents",
    "hooks_preview_diff",
    "hooks_uninstall",
    "list_ext_windows",
    "list_paired_devices",
    "list_skins",
    "log_front_error",
    "macro_list",
    "macro_run_test",
    "macro_save_and_sync",
    "macro_sync_now",
    "mark_hint_shown",
    "mini_dock_set_layout",
    "mini_dock_set_prefs",
    "move_pet_to_target_screen",
    "navigate_to_page",
    "notes_delete",
    "notes_get_sync_status",
    "notes_list_all",
    "notes_reorder",
    "notes_sync_now",
    "notes_toggle_pin",
    "notes_upsert",
    "notif_delete",
    "notif_delete_batch",
    "notif_export",
    "notif_prune_older",
    "notif_query",
    "open_aux_window",
    "open_config_folder",
    "open_console",
    "open_ext_window",
    "open_floating_chat",
    "open_log_folder",
    "open_mini_dock",
    "open_palette",
    "open_widget_card",
    "pick_and_import_settings_backup",
    "pick_custom_background",
    "pomodoro_action",
    "quit_app",
    "reset_pairing_key",
    "reset_position",
    "reset_settings_section",
    "resolve_approval_with_session",
    "revoke_device",
    "run_command",
    "save_network_settings",
    "send_command",
    "send_test_notification",
    "set_active_skin",
    "set_appearance",
    "set_auth_mode",
    "set_autostart_mode",
    "set_click_through",
    "set_device_permissions",
    "set_notify_prefs",
    "set_pet_dragging_flag",
    "set_pet_hidden_flag",
    "set_pet_interaction_prefs",
    "set_pet_scale_quick",
    "set_setting",
    "set_settings_batch",
    "set_widget_card_prefs",
    "show_pet",
    "start_voice",
    "stats_get_7day",
    "stats_record_pomodoro",
    "stop_voice",
    "studio_add_persona_quote",
    "studio_apply_skin",
    "studio_configure_slot",
    "studio_create_skin_from_assets",
    "studio_delete_skin",
    "studio_dismiss_reminder",
    "studio_export_template",
    "studio_get_bootstrap",
    "studio_get_health_state",
    "studio_get_persona",
    "studio_get_reactions",
    "studio_get_skin_detail",
    "studio_get_skin_svg",
    "studio_get_slots",
    "studio_import_dialog",
    "studio_inspect_asset",
    "studio_list_skins",
    "studio_pick_persona_quote",
    "studio_remove_persona_quote",
    "studio_reset_reactions",
    "studio_set_default_skin",
    "studio_set_disabled",
    "studio_set_effects",
    "studio_set_health_config",
    "studio_set_interactions",
    "studio_set_probe_config",
    "studio_set_reactions",
    "studio_set_rhythm_config",
    "studio_set_search_config",
    "studio_set_skin_voice",
    "studio_set_slots_count",
    "studio_snooze_reminder",
    "studio_test_reaction",
    "studio_test_skin_voice",
    "studio_toggle_favorite",
    "studio_trigger_health_test",
    "studio_trigger_interaction",
    "studio_trigger_probe_notify",
    "studio_update_skin_meta",
    "test_agent_hook",
    "test_pet_state",
    "todos_delete",
    "todos_list_all",
    "todos_reorder",
    "todos_toggle",
    "todos_upsert",
    "toggle_click_through",
    "toggle_pet_resident",
    "tools_find_my_phone",
    "tools_get_phone_status",
    "tools_push_reminder_to_phone",
    "tools_push_url_to_phone",
    "tools_toggle_phone_pet",
    "trigger_pairing_celebration",
    "trigger_petting",
    "update_center_apply",
    "update_center_cancel",
    "update_center_check",
    "update_center_download",
    "update_center_get_status",
    "update_center_set_channel",
    "update_hotkey",
    "voice_download_asr",
    "voice_get_keywords",
    "voice_get_level",
    "voice_get_reload_status",
    "voice_get_settings",
    "voice_history_clear",
    "voice_history_list",
    "voice_phrase_to_tokens",
    "voice_probe_hardware",
    "voice_save_keywords_async",
    "voice_save_settings_async",
    "voice_test_tts",
    "window_close",
    "window_minimize",
    "window_start_resize",
    "window_toggle_maximize",
)


def is_bridge_method(attr: Any) -> bool:
    """True only for real bound methods / plain functions (never classes)."""
    return callable(attr) and (
        isinstance(attr, types.MethodType)
        or inspect.ismethod(attr)
        or inspect.isfunction(attr)
    )


def _bind_for_pywebview(attr: Any, target: Any) -> types.MethodType:
    """Return a bound method pywebview can see.

    pywebview 5.4 only registers ``inspect.ismethod`` attributes. Plain
    functions assigned onto an instance (e.g. pet_engine_ext wraps
    ``api.set_setting`` / ``api.drag_end`` with closures) are invisible to that
    scan, so wrap them in a bound-method shim that forwards the original args.
    """
    if isinstance(attr, types.MethodType) or inspect.ismethod(attr):
        return attr  # type: ignore[return-value]
    try:
        args = list(inspect.getfullargspec(attr).args)
    except TypeError:
        args = []
    if args and args[0] in ("self", "self_api"):
        return types.MethodType(attr, target)

    def _bridge_call(_self, *call_args, **call_kwargs):
        return attr(*call_args, **call_kwargs)

    _bridge_call.__name__ = getattr(attr, "__name__", "bridge_method")
    _bridge_call.__doc__ = getattr(attr, "__doc__", None)
    return types.MethodType(_bridge_call, target)


class BridgeFacade:
    """Method-only view of ``PetApi`` for pywebview's js_api scanner.

    ``dir()`` lists the bridge methods plus underscore-prefixed internals, so
    pywebview sees nothing but callable methods and never recurses. Attribute
    access for anything else is delegated to the wrapped ``PetApi`` so frozen
    collaborators such as ``PetWindowManager`` keep working unchanged.
    """

    def __init__(self, target: Any, methods: dict[str, Any]) -> None:
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "_method_names", tuple(sorted(methods)))
        for name, fn in methods.items():
            object.__setattr__(self, name, fn)

    def __getattr__(self, name: str) -> Any:
        # Only reached for names that are not bridge methods (never seen by
        # pywebview because dir() does not list them).
        return getattr(object.__getattribute__(self, "_target"), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_") or name in object.__getattribute__(self, "__dict__"):
            object.__setattr__(self, name, value)
        else:
            setattr(object.__getattribute__(self, "_target"), name, value)


def _compat_get_settings(target: Any) -> types.MethodType:
    """Legacy `get_settings` bridge call used by ui/palette.js & floating_chat.html.

    Pre-v0.8.0 drift: the method was never implemented on PetApi. Return the
    full config with the local hook token redacted (same policy as
    app_shell_api `_redact_cfg_for_ui`) so callers get `cfg["ui"]["theme"]` again.
    """
    def get_settings(_self: Any) -> str:
        cfg = getattr(target, "cfg", None)
        cfg = cfg if isinstance(cfg, dict) else {}
        try:
            safe = json.loads(json.dumps(cfg))
        except Exception:
            safe = {}
        if isinstance(safe, dict) and "token" in safe:
            safe["tokenSet"] = bool(safe.get("token"))
            safe["token"] = "***REDACTED***" if safe.get("token") else ""
        return json.dumps(safe, ensure_ascii=False)

    get_settings.__name__ = "get_settings"
    get_settings.__doc__ = (
        "Compat alias: token-redacted full config for legacy palette/floating-chat callers."
    )
    return types.MethodType(get_settings, target)


def build_bridge_facade(pet_api: Any) -> BridgeFacade:
    """Build a flat, exception-proof JS bridge object from a ``PetApi`` instance.

    A single unreadable attribute is logged and skipped; it never aborts the
    whole facade, which is exactly the fragility we are fixing.
    """
    methods: dict[str, Any] = {}
    for name in dir(pet_api):
        if name.startswith("_") or name in _EXCLUDED_METHODS:
            continue
        try:
            attr = getattr(pet_api, name)
        except Exception:
            log.warning("bridge facade skipped unreadable attribute %r", name, exc_info=True)
            continue
        if not is_bridge_method(attr):
            continue
        methods[name] = _bind_for_pywebview(attr, pet_api)

    # v0.8.1 compat: ui/palette.js & ui/floating_chat.html call `get_settings`,
    # which predates the v0.8.0 facade split and was never registered on PetApi.
    if "get_settings" not in methods:
        methods["get_settings"] = _compat_get_settings(pet_api)

    facade = BridgeFacade(pet_api, methods)
    log.info("bridge facade built with %d methods", len(methods))
    return facade


def public_method_names(facade: Any) -> list[str]:
    """Sorted public callable names exposed by ``facade`` (its JS surface)."""
    names: list[str] = []
    for name in dir(facade):
        if name.startswith("_"):
            continue
        if callable(getattr(facade, name, None)):
            names.append(name)
    return sorted(names)


def bridge_health(facade: Any = None, required: Iterable[str] | None = None) -> str:
    """JSON health report: ``{"ok": bool, "missing": [...], "total": int}``."""
    names = public_method_names(facade) if facade is not None else []
    requested = sorted(REQUIRED_BRIDGE_METHODS if required is None else required)
    missing = [name for name in requested if name not in names]
    return json.dumps(
        {"ok": not missing, "missing": missing, "total": len(names)},
        ensure_ascii=False,
    )
