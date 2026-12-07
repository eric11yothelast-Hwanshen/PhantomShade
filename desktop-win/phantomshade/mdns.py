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
        """Get the outbound LAN IP via the UDP connect trick (no packet is actually sent)."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            return str(s.getsockname()[0])
        except Exception:
            try:
                return socket.gethostbyname(socket.gethostname())
            except Exception:
                return "127.0.0.1"
        finally:
            s.close()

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
