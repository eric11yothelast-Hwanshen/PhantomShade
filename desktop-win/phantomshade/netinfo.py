"""LAN address helpers shared by mDNS advertising, the console and commands.

v0.5.0: extracted from mdns.py so the pairing hint ("My IP") and the console
card can show the same address the phone has to type, without importing
zeroconf (which is optional at runtime).
"""
from __future__ import annotations

import logging
import socket
import threading
import time

log = logging.getLogger(__name__)

_cache: tuple[float, str] | None = None
_cache_lock = threading.Lock()
CACHE_TTL_S = 30.0


def lan_ip(refresh: bool = False) -> str:
    """Best-effort LAN IPv4 via the UDP connect trick (no packet is actually sent).

    v0.5.0: cached for 30 s. The console polls get_about() every 2 s and each
    call used to create and connect a fresh UDP socket.
    """
    global _cache
    with _cache_lock:
        if not refresh and _cache and time.time() - _cache[0] < CACHE_TTL_S:
            return _cache[1]
    ip = _probe()
    with _cache_lock:
        _cache = (time.time(), ip)
    return ip


def _probe() -> str:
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
        try:
            s.close()
        except Exception:
            log.debug("socket close failed", exc_info=True)


def pairing_text(ip: str, port: int | str) -> str:
    """Human-readable pairing hint used by the pet, the console and 'my ip'."""
    ip = (ip or "").strip() or "127.0.0.1"
    loopback = ip.startswith("127.") or ip == "0.0.0.0"
    if loopback:
        return (
            f"LAN IP: not detected (this PC looks offline). Port: {port}.\n"
            "Connect the phone to the same Wi-Fi and run 'ipconfig' to find the IPv4 address."
        )
    return f"LAN IP: {ip} · Port: {port} — type this into the Android app's console."
