"""Windows Defender Firewall check & one-click allow helper (#09).

Pure stdlib implementation inspired by PhantomCheck's DesktopFirewallHelper.kt:
- Queries `netsh advfirewall firewall show rule name="PhantomShade Link"` (no admin needed)
  to verify whether TCP 47826 (WebSocket) and UDP 5353 (mDNS) are allowed.
- One-click allow uses PowerShell `Start-Process -Verb RunAs` (UAC prompt) to add inbound
  allow rules named "PhantomShade Link" for TCP <ws_port> and UDP 5353.
- Never crashes on non-Windows or non-elevated environments: returns clear "admin required"
  guidance and manual netsh commands.
"""
from __future__ import annotations

import base64
import logging
import subprocess
import sys
from typing import Any, Callable

log = logging.getLogger(__name__)

RULE_NAME = "PhantomShade Link"
DEFAULT_WS_PORT = 47826
DEFAULT_MDNS_PORT = 5353
QUERY_TIMEOUT_S = 10
ELEVATE_TIMEOUT_S = 60

CommandRunner = Callable[[list[str], int], tuple[int, str]]


def _default_runner(cmd: list[str], timeout_s: int) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout_s,
            check=False,
        )
        out = proc.stdout.decode("utf-8", errors="replace") if proc.stdout else ""
        return int(proc.returncode), out
    except FileNotFoundError as exc:
        return 127, str(exc)
    except subprocess.TimeoutExpired:
        return -1, f"Command timed out ({timeout_s}s)"
    except Exception as exc:
        return -1, str(exc)


def manual_commands(ws_port: int = DEFAULT_WS_PORT, mdns_port: int = DEFAULT_MDNS_PORT) -> list[str]:
    safe_ws = max(1024, min(65535, int(ws_port)))
    safe_mdns = max(1, min(65535, int(mdns_port)))
    return [
        f'netsh advfirewall firewall add rule name="{RULE_NAME}" dir=in action=allow protocol=TCP localport={safe_ws}',
        f'netsh advfirewall firewall add rule name="{RULE_NAME}" dir=in action=allow protocol=UDP localport={safe_mdns}',
    ]


def _encode_ps(script: str) -> str:
    return base64.b64encode(script.encode("utf-16le")).decode("ascii")


def check_firewall(
    ws_port: int = DEFAULT_WS_PORT,
    mdns_port: int = DEFAULT_MDNS_PORT,
    *,
    platform_name: str | None = None,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Check whether Windows Firewall allows TCP ws_port and UDP mdns_port."""
    plat = platform_name if platform_name is not None else sys.platform
    safe_ws = max(1024, min(65535, int(ws_port)))
    safe_mdns = max(1, min(65535, int(mdns_port)))
    cmds = manual_commands(safe_ws, safe_mdns)

    if not str(plat).lower().startswith("win"):
        return {
            "isWindows": False,
            "ruleName": RULE_NAME,
            "wsPort": safe_ws,
            "mdnsPort": safe_mdns,
            "tcpAllowed": False,
            "udpAllowed": False,
            "allAllowed": False,
            "status": "non-windows",
            "needsAdmin": False,
            "manualCommands": cmds,
        }

    run_fn = runner or _default_runner
    code, out = run_fn(
        ["netsh", "advfirewall", "firewall", "show", "rule", f"name={RULE_NAME}"],
        QUERY_TIMEOUT_S,
    )
    if code != 0:
        return {
            "isWindows": True,
            "ruleName": RULE_NAME,
            "wsPort": safe_ws,
            "mdnsPort": safe_mdns,
            "tcpAllowed": False,
            "udpAllowed": False,
            "allAllowed": False,
            "status": "missing",
            "needsAdmin": True,
            "detail": out.strip()[:300],
            "manualCommands": cmds,
        }

    # Parse rule blocks separated by blank lines
    tcp_ok = False
    udp_ok = False
    for block in out.split("\n\n"):
        low = block.lower()
        if "enabled:" in low and "no" in low.split("enabled:", 1)[1].splitlines()[0]:
            continue
        if "tcp" in low and str(safe_ws) in low:
            tcp_ok = True
        if "udp" in low and str(safe_mdns) in low:
            udp_ok = True

    all_ok = tcp_ok and udp_ok
    return {
        "isWindows": True,
        "ruleName": RULE_NAME,
        "wsPort": safe_ws,
        "mdnsPort": safe_mdns,
        "tcpAllowed": tcp_ok,
        "udpAllowed": udp_ok,
        "allAllowed": all_ok,
        "status": "allowed" if all_ok else "partial",
        "needsAdmin": not all_ok,
        "detail": out.strip()[:300],
        "manualCommands": cmds,
    }


def allow_firewall_rules(
    ws_port: int = DEFAULT_WS_PORT,
    mdns_port: int = DEFAULT_MDNS_PORT,
    *,
    platform_name: str | None = None,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Request UAC elevation to add Inbound Allow rules for TCP ws_port and UDP mdns_port."""
    plat = platform_name if platform_name is not None else sys.platform
    safe_ws = max(1024, min(65535, int(ws_port)))
    safe_mdns = max(1, min(65535, int(mdns_port)))
    cmds = manual_commands(safe_ws, safe_mdns)

    if not str(plat).lower().startswith("win"):
        return {
            "ok": False,
            "ruleName": RULE_NAME,
            "needsAdmin": True,
            "error": "Administrator privileges on Windows are required",
            "manualCommands": cmds,
        }

    inner = "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f'netsh advfirewall firewall delete rule name="{RULE_NAME}" | Out-Null',
            f'netsh advfirewall firewall add rule name="{RULE_NAME}" dir=in action=allow protocol=TCP localport={safe_ws} | Out-Null',
            f'netsh advfirewall firewall add rule name="{RULE_NAME}" dir=in action=allow protocol=UDP localport={safe_mdns} | Out-Null',
        ]
    )
    inner_enc = _encode_ps(inner)
    outer = (
        "$ErrorActionPreference = 'Stop'\n"
        f"$p = Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -PassThru -WindowStyle Hidden "
        f"-ArgumentList @('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-EncodedCommand','{inner_enc}')\n"
        "exit $p.ExitCode\n"
    )
    outer_enc = _encode_ps(outer)

    run_fn = runner or _default_runner
    code, out = run_fn(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            outer_enc,
        ],
        ELEVATE_TIMEOUT_S,
    )
    if code != 0:
        msg = out.strip()[:240] or f"Elevation failed or cancelled (exit={code})"
        return {
            "ok": False,
            "ruleName": RULE_NAME,
            "needsAdmin": True,
            "error": f"Administrator permission required: {msg}",
            "manualCommands": cmds,
        }

    status = check_firewall(safe_ws, safe_mdns, platform_name=plat, runner=run_fn)
    return {
        "ok": bool(status.get("allAllowed")),
        "ruleName": RULE_NAME,
        "needsAdmin": not bool(status.get("allAllowed")),
        "status": status,
        "manualCommands": cmds,
    }
