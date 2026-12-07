"""mDNS LAN service advertisement (zeroconf).

Service name _phantomshade._tcp. -> discovered by the Android side's
MdnsDiscovery (NsdManager, as specified in PROTOCOL.md), which finds the
Windows desktop WebSocket address automatically.
No extra dependencies: the python zeroconf package (pure Python).
"""
from __future__ import annotations

import logging
import socket

from zeroconf import ServiceInfo, Zeroconf

from .netinfo import lan_ip

log = logging.getLogger(__name__)

MDNS_SERVICE = "_phantomshade._tcp.local."


class MdnsBroadcaster:
    def __init__(self, port: int, instance: str = "PhantomShade") -> None:
        self.port = int(port)
        self.instance = instance
        self._zc: Zeroconf | None = None
        self._info: ServiceInfo | None = None

    @staticmethod
    def _lan_ip() -> str:
        return lan_ip()

    def start(self) -> str:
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
        log.info("mDNS service registered: %s -> %s:%s", MDNS_SERVICE, ip, self.port)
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
