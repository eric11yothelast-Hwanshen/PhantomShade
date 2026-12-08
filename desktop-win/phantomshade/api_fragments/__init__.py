"""Modular JS-bridge fragment loader for PetApi (Contract C3).

Wave 2 shells add new bridge methods by creating `phantomshade/api_fragments/<name>.py`
with `install(api, register)` instead of editing `api.py` directly.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import pkgutil
from typing import Any, Callable

log = logging.getLogger(__name__)


def load_api_fragments(
    api: Any,
    register: Callable[[str, Callable[..., Any]], None],
    *,
    package_path: list[str] | None = None,
    package_name: str | None = None,
) -> list[str]:
    """Scan `phantomshade.api_fragments` and install each fragment module cleanly.

    Any import or `install()` exception is logged and isolated so a single broken
    fragment cannot prevent `PetApi` or the desktop app from initializing.
    """
    pkg_name = package_name or __name__
    search_paths = package_path if package_path is not None else list(__path__)
    loaded: list[str] = []

    for mod_info in sorted(pkgutil.iter_modules(search_paths), key=lambda m: m.name):
        if mod_info.name.startswith("_"):
            continue
        full_name = f"{pkg_name}.{mod_info.name}"
        try:
            mod = importlib.import_module(full_name)
        except Exception:
            log.exception("api_fragment import failed (isolated): %s", full_name)
            continue

        install_fn = getattr(mod, "install", None)
        if not callable(install_fn):
            log.warning("api_fragment has no install() callable: %s", full_name)
            continue

        try:
            params = inspect.signature(install_fn).parameters
            if len(params) >= 2:
                install_fn(api, register)
            else:
                install_fn(api)
            loaded.append(mod_info.name)
            log.debug("installed api_fragment: %s", full_name)
        except Exception:
            log.exception("api_fragment install() failed (isolated): %s", full_name)
            continue

    return loaded
