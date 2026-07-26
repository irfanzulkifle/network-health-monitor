"""Async reachability and TCP port checks. Standard library only."""
from __future__ import annotations

import asyncio
import shutil
import time
from dataclasses import dataclass, field


@dataclass
class CheckResult:
    host: str
    address: str
    icmp_up: bool | None          # None = not checked
    icmp_latency_ms: float | None
    ports: dict[int, bool] = field(default_factory=dict)  # port -> open?

    @property
    def up(self) -> bool:
        """Host counts as up if ICMP replied or any checked port is open."""
        if self.icmp_up:
            return True
        return any(self.ports.values())


async def _tcp_check(address: str, port: int, timeout: float) -> bool:
    """Return True if a TCP connection to address:port succeeds."""
    try:
        fut = asyncio.open_connection(address, port)
        reader, writer = await asyncio.wait_for(fut, timeout=timeout)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True
    except (OSError, asyncio.TimeoutError):
        return False


async def _icmp_check(address: str, timeout: float) -> tuple[bool, float | None]:
    """Ping via the system ping binary. No root needed, portable enough.

    Returns (reachable, latency_ms). ponytail: shells out to `ping` instead of
    raw ICMP sockets to avoid needing CAP_NET_RAW / root; swap to icmplib if
    unprivileged raw sockets are available.
    """
    ping = shutil.which("ping")
    if not ping:
        return (False, None)
    # -c 1 one packet, -w whole-command deadline (Linux). count timeout as int.
    args = [ping, "-c", "1", "-w", str(max(1, int(timeout))), address]
    start = time.perf_counter()
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    await proc.communicate()
    elapsed_ms = (time.perf_counter() - start) * 1000
    return (proc.returncode == 0, elapsed_ms if proc.returncode == 0 else None)


async def check_host(host: dict, timeout: float) -> CheckResult:
    """Run ICMP and TCP checks for one host concurrently."""
    address = host["address"]
    do_icmp = host.get("icmp", False)
    ports = host.get("ports", []) or []

    icmp_task = (
        asyncio.create_task(_icmp_check(address, timeout)) if do_icmp else None
    )
    port_tasks = {p: asyncio.create_task(_tcp_check(address, p, timeout)) for p in ports}

    icmp_up: bool | None = None
    latency: float | None = None
    if icmp_task is not None:
        icmp_up, latency = await icmp_task

    port_results = {p: await t for p, t in port_tasks.items()}

    return CheckResult(
        host=host["name"],
        address=address,
        icmp_up=icmp_up,
        icmp_latency_ms=round(latency, 1) if latency is not None else None,
        ports=port_results,
    )


async def check_all(hosts: list[dict], timeout: float) -> list[CheckResult]:
    """Check every host concurrently."""
    tasks = [check_host(h, timeout) for h in hosts]
    return await asyncio.gather(*tasks)
