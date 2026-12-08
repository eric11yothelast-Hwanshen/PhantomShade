#!/usr/bin/env python3
"""Cross-platform idle CPU & RSS memory sampler for PhantomShade (#78).

Measures CPU (%) and resident memory (MB) of PhantomShade (and optional WebView2
child processes) using pure stdlib (`ps` on POSIX, PowerShell CIM on Windows),
without requiring third-party packages like `psutil`.

Also exposes pure functions (`parse_ps_output`, `summarize_samples`) and a
`--mock-samples` flag so automated tests can verify threshold logic offline.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from typing import Any


def parse_ps_output(output: str) -> tuple[float, float] | None:
    """Parse `ps -o %cpu=,rss=` lines (possibly multiple PIDs) into `(total_cpu_pct, total_ram_mb)`."""
    lines = [ln.strip() for ln in str(output or "").splitlines() if ln.strip()]
    if not lines:
        return None
    total_cpu = 0.0
    total_kb = 0.0
    parsed_any = False
    for line in lines:
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            cpu = float(parts[0])
            rss_kb = float(parts[1])
        except ValueError:
            continue
        if math.isfinite(cpu) and math.isfinite(rss_kb):
            total_cpu += max(0.0, cpu)
            total_kb += max(0.0, rss_kb)
            parsed_any = True
    if not parsed_any:
        return None
    return round(total_cpu, 4), round(total_kb / 1024.0, 2)


def summarize_samples(
    samples: list[dict[str, float]],
    *,
    budget_cpu: float = 1.0,
    budget_ram_mb: float = 250.0,
) -> dict[str, Any]:
    """Compute mean/p95/max CPU & RAM statistics and evaluate governance budgets."""
    if not samples:
        return {
            "count": 0,
            "mean_cpu_pct": 0.0,
            "p95_cpu_pct": 0.0,
            "max_cpu_pct": 0.0,
            "mean_ram_mb": 0.0,
            "max_ram_mb": 0.0,
            "budget_cpu_pct": budget_cpu,
            "budget_ram_mb": budget_ram_mb,
            "cpu_ok": False,
            "ram_ok": False,
            "passed": False,
        }

    cpus = sorted(float(s.get("cpu", 0.0)) for s in samples)
    rams = [float(s.get("ram_mb", 0.0)) for s in samples]
    n = len(cpus)
    p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
    mean_cpu = round(sum(cpus) / n, 3)
    p95_cpu = round(cpus[p95_idx], 3)
    max_cpu = round(cpus[-1], 3)
    mean_ram = round(sum(rams) / n, 2)
    max_ram = round(max(rams), 2)

    cpu_ok = mean_cpu <= budget_cpu
    ram_ok = max_ram <= budget_ram_mb
    return {
        "count": n,
        "mean_cpu_pct": mean_cpu,
        "p95_cpu_pct": p95_cpu,
        "max_cpu_pct": max_cpu,
        "mean_ram_mb": mean_ram,
        "max_ram_mb": max_ram,
        "budget_cpu_pct": budget_cpu,
        "budget_ram_mb": budget_ram_mb,
        "cpu_ok": cpu_ok,
        "ram_ok": ram_ok,
        "passed": cpu_ok and ram_ok,
    }


def _discover_pids_posix(name: str) -> list[int]:
    try:
        proc = subprocess.run(
            ["pgrep", "-f", name],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        pids: list[int] = []
        for ln in proc.stdout.splitlines():
            ln = ln.strip()
            if ln.isdigit():
                pids.append(int(ln))
        return pids
    except Exception:
        return []


def _sample_posix(pids: list[int]) -> tuple[float, float] | None:
    if not pids:
        return None
    pid_arg = ",".join(str(p) for p in pids)
    proc = subprocess.run(
        ["ps", "-p", pid_arg, "-o", "%cpu=,rss="],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return parse_ps_output(proc.stdout)


def _sample_windows(pid: int | None, name: str, include_children: bool) -> dict[str, Any] | None:
    filter_expr = (
        f"ProcessId -eq {int(pid)}"
        if pid is not None
        else f"Name -like '*{name}*'"
    )
    child_snippet = (
        f" OR ParentProcessId -eq {int(pid)}"
        if (pid is not None and include_children)
        else ""
    )
    ps_script = (
        "$procs = Get-CimInstance Win32_Process -Filter \""
        + filter_expr
        + child_snippet
        + "\"; "
        "$ids = @($procs | ForEach-Object { $_.ProcessId }); "
        "if ($ids.Count -eq 0) { exit 2 }; "
        "$gps = Get-Process -Id $ids -ErrorAction SilentlyContinue; "
        "$cpuSec = ($gps | Measure-Object -Property CPU -Sum).Sum; "
        "$ws = ($gps | Measure-Object -Property WorkingSet64 -Sum).Sum; "
        "$cores = [Environment]::ProcessorCount; "
        "Write-Output (\"{0},{1},{2}\" -f $cpuSec, $ws, $cores)"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    parts = proc.stdout.strip().splitlines()[-1].split(",")
    if len(parts) < 3:
        return None
    try:
        return {
            "cpu_sec": float(parts[0] or 0.0),
            "ram_mb": round(float(parts[1] or 0.0) / (1024.0 * 1024.0), 2),
            "cores": max(1, int(float(parts[2] or 1))),
        }
    except ValueError:
        return None


def collect_live_samples(
    *,
    pid: int | None = None,
    name: str = "PhantomShade",
    duration: float = 30.0,
    interval: float = 1.0,
    include_children: bool = True,
) -> list[dict[str, float]]:
    """Sample live process CPU (%) and RAM (MB) over `duration` seconds."""
    samples: list[dict[str, float]] = []
    steps = max(1, int(round(duration / max(0.2, interval))))

    if sys.platform == "win32":
        prev = _sample_windows(pid, name, include_children)
        prev_ts = time.monotonic()
        if prev is None:
            return []
        for _ in range(steps):
            time.sleep(max(0.2, interval))
            cur = _sample_windows(pid, name, include_children)
            cur_ts = time.monotonic()
            if cur is None:
                break
            dt = max(0.05, cur_ts - prev_ts)
            d_cpu = max(0.0, cur["cpu_sec"] - prev["cpu_sec"])
            cpu_pct = round((d_cpu / (dt * cur["cores"])) * 100.0, 3)
            samples.append({"cpu": cpu_pct, "ram_mb": cur["ram_mb"]})
            prev, prev_ts = cur, cur_ts
        return samples

    for i in range(steps):
        if i > 0:
            time.sleep(max(0.2, interval))
        target_pids = [pid] if pid is not None else _discover_pids_posix(name)
        res = _sample_posix(target_pids)
        if res is not None:
            samples.append({"cpu": res[0], "ram_mb": res[1]})
    return samples


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure idle CPU (%) and RAM (MB) of PhantomShade.")
    parser.add_argument("--pid", type=int, default=None, help="Target process PID.")
    parser.add_argument("--name", default="PhantomShade", help="Process name pattern if --pid is omitted.")
    parser.add_argument("--duration", type=float, default=30.0, help="Sampling duration in seconds.")
    parser.add_argument("--interval", type=float, default=1.0, help="Sampling interval in seconds.")
    parser.add_argument("--include-children", action="store_true", help="Include WebView2 child processes (Windows).")
    parser.add_argument("--budget-cpu", type=float, default=1.0, help="Mean CPU %% budget (default: 1.0).")
    parser.add_argument("--budget-ram-mb", type=float, default=250.0, help="Max RAM MB budget (default: 250.0).")
    parser.add_argument("--mock-samples", default=None, help="JSON list of {cpu, ram_mb} samples for offline testing.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary.")
    args = parser.parse_args(argv)

    if args.mock_samples is not None:
        raw = json.loads(args.mock_samples)
        samples = [{"cpu": float(x["cpu"]), "ram_mb": float(x["ram_mb"])} for x in raw]
    else:
        samples = collect_live_samples(
            pid=args.pid,
            name=args.name,
            duration=args.duration,
            interval=args.interval,
            include_children=args.include_children,
        )

    summary = summarize_samples(
        samples,
        budget_cpu=args.budget_cpu,
        budget_ram_mb=args.budget_ram_mb,
    )

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        if summary["count"] == 0:
            print("FAIL: No matching process samples collected.", file=sys.stderr)
        else:
            status = "PASS" if summary["passed"] else "FAIL"
            print(
                f"{status}: samples={summary['count']} "
                f"mean_cpu={summary['mean_cpu_pct']}% (budget <= {args.budget_cpu}%), "
                f"p95_cpu={summary['p95_cpu_pct']}%, max_cpu={summary['max_cpu_pct']}%, "
                f"max_ram={summary['max_ram_mb']} MB (budget <= {args.budget_ram_mb} MB)"
            )
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
