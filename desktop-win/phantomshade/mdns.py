"""mDNS LAN service advertisement (zeroconf).

Service name _phantomshade._tcp. -> discovered by the Android side's
MdnsDiscovery (NsdManager, as specified in PROTOCOL.md), which finds the
Windows desktop WebSocket address automatically.
Reads configurable instance name from `cfg["link"]["mdnsName"]` (#99).
"""
from __future__ import annotations

import logging
import socket
from typing import Any

try:
    from zeroconf import ServiceInfo, Zeroconf
except ImportError:  # pragma: no cover - optional in pure-logic test environments
    ServiceInfo = None  # type: ignore[assignment]
    Zeroconf = None  # type: ignore[assignment]

from .netinfo import lan_ip

log = logging.getLogger(__name__)

MDNS_SERVICE = "_phantomshade._tcp.local."


def resolve_mdns_name(cfg: dict[str, Any] | None = None, fallback: str = "PhantomShade") -> str:
    """Resolve mDNS instance name from cfg['link']['mdnsName'] with safe fallback (#99)."""
    if isinstance(cfg, dict):
        link_cfg = cfg.get("link")
        if isinstance(link_cfg, dict):
            raw = str(link_cfg.get("mdnsName", "") or "").strip()
            if raw:
                return raw[:63]
    return fallback


class MdnsBroadcaster:
    def __init__(
        self,
        port: int,
        instance: str | None = None,
        cfg: dict[str, Any] | None = None,
    ) -> None:
        self.port = int(port)
        self.instance = str(instance).strip() if instance else resolve_mdns_name(cfg)
        self._zc: Any = None
        self._info: Any = None

    @staticmethod
    def _lan_ip() -> str:
        return lan_ip()

    def start(self) -> str:
        if Zeroconf is None or ServiceInfo is None:
            raise RuntimeError("zeroconf package is required to broadcast mDNS")
        ip = self._lan_ip()
        self._zc = Zeroconf()
        host_short = socket.gethostname().replace(" ", "-") or "phantomshade"
        self._info = ServiceInfo(
            MDNS_SERVICE,
            name=f"{self.instance}.{MDNS_SERVICE}",
            port=self.port,
            addresses=[socket.inet_aton(ip)],
            properties={
                "v": b"1",
                "platform": b"windows",
                "app": b"phantomshade",
            },
            server=f"{host_short}.local.",
        )
        self._zc.register_service(self._info, allow_name_change=True)
        log.info(
            "mDNS service registered: %s (%s) -> %s:%s",
            MDNS_SERVICE,
            self.instance,
            ip,
            self.port,
        )
        return ip

    def stop(self) -> None:
        if self._zc is not None:
            try:
                self._zc.unregister_all_services()
                self._zc.close()
            except Exception:
                log.exception("mDNS shutdown failed")
            finally:
                self._zc = None
