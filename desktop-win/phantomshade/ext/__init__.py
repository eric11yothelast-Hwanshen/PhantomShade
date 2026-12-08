"""Extension loader for PhantomShade desktop (`phantomshade/ext/*_ext.py`).

Contract (shared with all desktop shells, updated in v0.8.0 C7/#93/#04):
- Any module placed under `phantomshade/ext/` whose name ends with `_ext.py`
  is discovered automatically via `pkgutil.iter_modules` at startup.
- Each module may define:
  - `EXT_ID: str` (unique identifier, defaults to module name without `_ext`)
  - `EXT_TITLE: str` (fallback human-readable label)
  - `EXT_TITLE_I18N_KEY: str | None` (preferred i18n key resolved dynamically via `i18n.tr()`)
  - `EXT_WINDOW_URL: str | None` (SPA page id / `spa:<page>` or legacy UI HTML path;
    when present, the extension appears in the tray menu, Tools card, and Command Palette)
  - `EXT_PAGE_ID: str | None` (optional explicit SPA page id)
  - `install(api)` (optional callable invoked with the shared `PetApi` instance)
- Any import or `install(api)` failure is logged and isolated so a broken
  extension can never prevent PhantomShade from starting.
"""
from __future__ import annotations

import importlib
import logging
import pkgutil
from dataclasses import dataclass
from typing import Any

from .. import i18n

log = logging.getLogger(__name__)

# Built-in ext_id -> i18n key mapping so Wave 1/v0.7.0 *_ext.py modules localize without editing them
BUILTIN_EXT_I18N_KEYS: dict[str, str] = {
    "pairing": "ext.pairing",
    "pet-studio": "ext.pet_studio",
    "voice-studio": "ext.voice_studio",
}

# Built-in ext_id / legacy URL -> SPA page_id mapping (#04: single WebView2 SPA routing)
BUILTIN_EXT_PAGE_IDS: dict[str, str] = {
    "pairing": "link",
    "pet-studio": "pet-skins",
    "voice-studio": "voice-macros",
}

LEGACY_URL_PAGE_IDS: dict[str, str] = {
    "ui/pairing.html": "link",
    "pairing.html": "link",
    "ui/skin_studio.html": "pet-skins",
    "skin_studio.html": "pet-skins",
    "ui/voice_studio.html": "voice-macros",
    "voice_studio.html": "voice-macros",
}


@dataclass(frozen=True)
class ExtDescriptor:
    ext_id: str
    title: str
    window_url: str | None
    module_name: str
    module: Any
    title_i18n_key: str | None = None
    page_id: str | None = None

    def resolved_title(self, locale: str | None = None) -> str:
        if self.title_i18n_key:
            return i18n.tr(self.title_i18n_key, default=self.title, locale=locale)
        return self.title

    def resolved_page_id(self) -> str | None:
        if self.page_id:
            return self.page_id
        if self.ext_id in BUILTIN_EXT_PAGE_IDS:
            return BUILTIN_EXT_PAGE_IDS[self.ext_id]
        raw_url = str(self.window_url or "").strip()
        if raw_url.startswith("spa:"):
            return raw_url[4:].strip() or "tools-hooks"
        if raw_url in LEGACY_URL_PAGE_IDS:
            return LEGACY_URL_PAGE_IDS[raw_url]
        return None

    def to_window_dict(self) -> dict[str, str]:
        return {
            "id": self.ext_id,
            "title": self.resolved_title(),
            "url": self.window_url or "",
        }


class ExtRegistry:
    """Tracks loaded `*_ext.py` modules and their optional UI routes."""

    def __init__(self) -> None:
        self._items: dict[str, ExtDescriptor] = {}
        self._loaded = False

    def load_all(
        self,
        api: Any,
        package_path: list[str] | None = None,
        package_name: str | None = None,
    ) -> list[ExtDescriptor]:
        """Scan `phantomshade.ext` for `*_ext.py` modules, import, and call `install(api)`."""
        pkg_name = package_name or __name__
        search_paths = package_path if package_path is not None else list(__path__)
        loaded: list[ExtDescriptor] = []

        for mod_info in pkgutil.iter_modules(search_paths):
            if not mod_info.name.endswith("_ext"):
                continue
            full_name = f"{pkg_name}.{mod_info.name}"
            try:
                mod = importlib.import_module(full_name)
            except Exception:
                log.exception("ext module import failed (isolated): %s", full_name)
                continue

            ext_id = str(getattr(mod, "EXT_ID", "") or mod_info.name[:-4]).strip()
            ext_title = str(getattr(mod, "EXT_TITLE", "") or ext_id).strip()
            raw_i18n_key = getattr(mod, "EXT_TITLE_I18N_KEY", None)
            title_i18n_key = (
                str(raw_i18n_key).strip()
                if raw_i18n_key
                else BUILTIN_EXT_I18N_KEYS.get(ext_id)
            )
            raw_url = getattr(mod, "EXT_WINDOW_URL", None)
            window_url = str(raw_url).strip() if raw_url else None
            raw_page = getattr(mod, "EXT_PAGE_ID", None)
            page_id = (
                str(raw_page).strip()
                if raw_page
                else BUILTIN_EXT_PAGE_IDS.get(ext_id)
                or LEGACY_URL_PAGE_IDS.get(window_url or "")
            )

            install_fn = getattr(mod, "install", None)
            if callable(install_fn):
                try:
                    install_fn(api)
                except Exception:
                    log.exception("ext install(api) failed (isolated): %s", full_name)
                    continue

            desc = ExtDescriptor(
                ext_id=ext_id,
                title=ext_title,
                window_url=window_url,
                module_name=full_name,
                module=mod,
                title_i18n_key=title_i18n_key,
                page_id=page_id,
            )
            self._items[ext_id] = desc
            loaded.append(desc)
            log.info("loaded ext: %s (%s) url=%s page=%s", ext_id, ext_title, window_url or "-", page_id or "-")

        self._loaded = True
        return loaded

    def register(self, desc: ExtDescriptor) -> None:
        """Manually register an extension descriptor (useful in tests)."""
        self._items[desc.ext_id] = desc

    def get(self, ext_id: str) -> ExtDescriptor | None:
        return self._items.get(ext_id)

    def list_all(self) -> list[ExtDescriptor]:
        return list(self._items.values())

    def list_windows(self) -> list[dict[str, str]]:
        """Return descriptors for all extensions that expose an SPA page/window."""
        return [d.to_window_dict() for d in self._items.values() if d.window_url or d.page_id]

    def resolve_page_id(self, ext_id: str, url: str | None = None) -> str:
        """Resolve an extension id or URL to an SPA page identifier (#04)."""
        eid = str(ext_id or "").strip()
        desc = self._items.get(eid)
        if desc is not None:
            pid = desc.resolved_page_id()
            if pid:
                return pid
        if eid in BUILTIN_EXT_PAGE_IDS:
            return BUILTIN_EXT_PAGE_IDS[eid]
        raw = str(url or "").strip()
        if raw.startswith("spa:"):
            return raw[4:].strip() or "tools-hooks"
        if raw in LEGACY_URL_PAGE_IDS:
            return LEGACY_URL_PAGE_IDS[raw]
        return "tools-hooks"

    def clear(self) -> None:
        self._items.clear()
        self._loaded = False


registry = ExtRegistry()


def load_extensions(api: Any) -> list[ExtDescriptor]:
    """Convenience entry point called by main.py at startup."""
    return registry.load_all(api)
