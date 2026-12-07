"""Extension loader for PhantomShade desktop (`phantomshade/ext/*_ext.py`).

Contract (shared with all desktop shells):
- Any module placed under `phantomshade/ext/` whose name ends with `_ext.py`
  is discovered automatically via `pkgutil.iter_modules` at startup.
- Each module may define:
  - `EXT_ID: str` (unique identifier, defaults to module name without `_ext`)
  - `EXT_TITLE: str` (human-readable label for tray & Console Tools card)
  - `EXT_WINDOW_URL: str | None` (optional HTML path relative to `ui/`, or URI;
    if set, the extension appears in the tray menu and Console "Tools" section)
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

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExtDescriptor:
    ext_id: str
    title: str
    window_url: str | None
    module_name: str
    module: Any

    def to_window_dict(self) -> dict[str, str]:
        return {
            "id": self.ext_id,
            "title": self.title,
            "url": self.window_url or "",
        }


class ExtRegistry:
    """Tracks loaded `*_ext.py` modules and their optional UI windows."""

    def __init__(self) -> None:
        self._items: dict[str, ExtDescriptor] = {}
        self._loaded = False

    def load_all(self, api: Any, package_path: list[str] | None = None, package_name: str | None = None) -> list[ExtDescriptor]:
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
            raw_url = getattr(mod, "EXT_WINDOW_URL", None)
            window_url = str(raw_url).strip() if raw_url else None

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
            )
            self._items[ext_id] = desc
            loaded.append(desc)
            log.info("loaded ext: %s (%s) url=%s", ext_id, ext_title, window_url or "-")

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
        """Return descriptors for all extensions that expose an HTML window."""
        return [d.to_window_dict() for d in self._items.values() if d.window_url]

    def clear(self) -> None:
        self._items.clear()
        self._loaded = False


registry = ExtRegistry()


def load_extensions(api: Any) -> list[ExtDescriptor]:
    """Convenience entry point called by main.py at startup."""
    return registry.load_all(api)
