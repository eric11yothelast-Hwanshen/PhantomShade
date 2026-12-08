"""Desktop floating pet window factory (Contract C5 / #01).

Manages slot-based floating pet windows (slots 1..3; slot 1 is the primary pet).
Shell 1 implements single-pet resident management (`pet.residentEnabled`), while
preserving the multi-slot registry contract for Wave 2 Shell 3.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

from .config import save_config

log = logging.getLogger(__name__)

MAX_SLOTS = 3
PET_WINDOW_W = 260
PET_WINDOW_H = 340


class PetWindowManager:
    """Slot-addressed manager for floating transparent pet pywebview windows."""

    def __init__(
        self,
        *,
        cfg: dict[str, Any],
        api: Any,
        ui_url: str,
        server: Any = None,
        window_factory: Callable[..., Any] | None = None,
        on_primary_created: Callable[[Any], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.api = api
        self.ui_url = str(ui_url)
        self.server = server
        self._window_factory = window_factory
        self._on_primary_created = on_primary_created
        self.slots: dict[int, Any] = {}

    def _validate_slot(self, slot: int) -> int:
        s = int(slot)
        if s < 1 or s > MAX_SLOTS:
            raise ValueError(f"pet slot must be between 1 and {MAX_SLOTS}, got {slot}")
        return s

    def is_resident_enabled(self) -> bool:
        pet_cfg = self.cfg.get("pet")
        if isinstance(pet_cfg, dict) and "residentEnabled" in pet_cfg:
            return bool(pet_cfg["residentEnabled"])
        return True

    def _resolve_factory(self) -> Callable[..., Any]:
        if self._window_factory is not None:
            return self._window_factory
        import webview

        return webview.create_window

    def get_slot(self, slot: int = 1) -> Any:
        return self.slots.get(self._validate_slot(slot))

    def ensure_slot(self, slot: int = 1) -> Any:
        """Return existing pywebview window for `slot`, or create it lazily."""
        s = self._validate_slot(slot)
        existing = self.slots.get(s)
        if existing is not None:
            return existing

        factory = self._resolve_factory()
        base_x = int(self.cfg.get("x", 120)) + ((s - 1) * 48)
        base_y = int(self.cfg.get("y", 120)) + ((s - 1) * 24)
        title = "PhantomShade" if s == 1 else f"PhantomShade #{s}"
        url = self.ui_url if s == 1 else f"{self.ui_url}?slot={s}"

        win = factory(
            title,
            url=url,
            js_api=self.api,
            width=PET_WINDOW_W,
            height=PET_WINDOW_H,
            x=base_x,
            y=base_y,
            transparent=True,
            frameless=True,
            on_top=True,
            resizable=False,
            focus=True,
        )
        self.slots[s] = win

        def _on_closed() -> None:
            self.slots.pop(s, None)
            if s == 1 and getattr(self.api, "window", None) is win:
                self.api.window = None

        events = getattr(win, "events", None)
        closed_ev = getattr(events, "closed", None) if events is not None else None
        if closed_ev is not None:
            try:
                closed_ev += _on_closed
            except Exception:
                pass

        if s == 1:
            if hasattr(self.api, "attach"):
                self.api.attach(win)
            if self.server is not None and hasattr(self.server, "attach"):
                self.server.attach(win)
            if callable(self._on_primary_created):
                try:
                    self._on_primary_created(win)
                except Exception:
                    log.exception("on_primary_created hook failed for pet slot 1")

        return win

    def show_slot(self, slot: int = 1) -> Any:
        win = self.ensure_slot(slot)
        try:
            win.show()
        except Exception:
            log.debug("pet slot %s show failed", slot, exc_info=True)
        return win

    def hide_slot(self, slot: int = 1) -> bool:
        s = self._validate_slot(slot)
        win = self.slots.get(s)
        if win is None:
            return False
        try:
            win.hide()
            return True
        except Exception:
            log.debug("pet slot %s hide failed", s, exc_info=True)
            return False

    def set_resident(self, enabled: bool) -> bool:
        """Toggle floating pet resident state, persisting `pet.residentEnabled`."""
        want = bool(enabled)
        pet_cfg = self.cfg.setdefault("pet", {})
        if isinstance(pet_cfg, dict):
            pet_cfg["residentEnabled"] = want
        save_config(self.cfg)

        if want:
            self.show_slot(1)
        else:
            for s in list(self.slots.keys()):
                self.hide_slot(s)
        return want

    def active_windows(self) -> list[Any]:
        return [w for w in self.slots.values() if w is not None]

    def destroy_all(self) -> None:
        for s, win in list(self.slots.items()):
            try:
                if win is not None:
                    win.destroy()
            except Exception:
                log.debug("pet slot %s destroy failed", s, exc_info=True)
            self.slots.pop(s, None)
