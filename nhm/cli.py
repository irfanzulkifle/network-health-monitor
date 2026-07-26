"""CLI entry point: run checks from an inventory and print a status table."""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys

from .alerts import detect_transitions, dispatch
from .checks import CheckResult, check_all
from .history import History
from .inventory import load_inventory

GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"


def _color(text: str, code: str, use_color: bool) -> str:
    return f"{code}{text}{RESET}" if use_color else text


def format_table(results: list[CheckResult], latency_warn_ms: float, use_color: bool) -> str:
    rows = []
    header = f"{'HOST':<16}{'ADDRESS':<20}{'STATUS':<10}{'LATENCY':<12}{'PORTS'}"
    rows.append(header)
    rows.append("-" * len(header))

    for r in sorted(results, key=lambda x: x.host):
        if r.up:
            status = _color("UP", GREEN, use_color)
        else:
            status = _color("DOWN", RED, use_color)

        if r.icmp_latency_ms is None:
            latency = "-"
        elif r.icmp_latency_ms > latency_warn_ms:
            latency = _color(f"{r.icmp_latency_ms}ms", YELLOW, use_color)
        else:
            latency = f"{r.icmp_latency_ms}ms"

        port_bits = []
        for p, ok in sorted(r.ports.items()):
            mark = _color(str(p), GREEN, use_color) if ok else _color(f"{p}!", RED, use_color)
            port_bits.append(mark)
        ports = " ".join(port_bits) if port_bits else "-"

        # pad status/latency accounting for invisible color codes
        status_pad = status + " " * (10 - _visible_len(status))
        latency_pad = latency + " " * (12 - _visible_len(latency))
        rows.append(f"{r.host:<16}{r.address:<20}{status_pad}{latency_pad}{ports}")

    return "\n".join(rows)


def _visible_len(text: str) -> int:
    """Length of visible text, ignoring ANSI color codes."""
    import re
    return len(re.sub(r"\033\[[0-9;]*m", "", text))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Async network health monitor")
    parser.add_argument("-i", "--inventory", default="inventory.yaml")
    parser.add_argument("--no-color", action="store_true", help="disable colored output")
    parser.add_argument("--db", default="history/nhm.db", help="SQLite history file")
    parser.add_argument("--no-record", action="store_true", help="do not write to history")
    parser.add_argument(
        "--uptime", action="store_true", help="print uptime summary and exit"
    )
    parser.add_argument("--log-file", help="append alert logs to this file")
    parser.add_argument("--html", metavar="PATH", help="write an HTML report and exit")
    parser.add_argument("--csv", metavar="PATH", help="write a CSV report and exit")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.FileHandler(args.log_file)] if args.log_file
        else [logging.StreamHandler(sys.stderr)],
    )

    try:
        hosts, settings = load_inventory(args.inventory)
    except (FileNotFoundError, ValueError) as e:
        print(f"inventory error: {e}", file=sys.stderr)
        return 2

    if args.uptime:
        hist = History(args.db)
        print(f"{'HOST':<16}{'CHECKS':<10}{'UPTIME':<10}{'AVG LATENCY'}")
        print("-" * 46)
        for h in sorted(hosts, key=lambda x: x["name"]):
            s = hist.uptime(h["name"])
            pct = f"{s['uptime_pct']}%" if s["uptime_pct"] is not None else "-"
            lat = f"{s['avg_latency_ms']}ms" if s["avg_latency_ms"] is not None else "-"
            print(f"{s['host']:<16}{s['checks']:<10}{pct:<10}{lat}")
        return 0

    if args.html or args.csv:
        from .report import write_csv, write_html
        hist = History(args.db)
        if args.html:
            p = write_html(hist, hosts, args.html)
            print(f"wrote {p}")
        if args.csv:
            p = write_csv(hist, hosts, args.csv)
            print(f"wrote {p}")
        return 0

    results = asyncio.run(check_all(hosts, settings["timeout"]))

    if not args.no_record:
        hist = History(args.db)
        # detect transitions against the PREVIOUS run before recording this one
        transitions = detect_transitions(hist, results)
        webhook_url = os.environ.get("NHM_WEBHOOK_URL")
        dispatch(transitions, webhook_url)
        hist.record(results)

    use_color = sys.stdout.isatty() and not args.no_color
    print(format_table(results, settings["latency_warn_ms"], use_color))

    down = [r.host for r in results if not r.up]
    if down:
        print(f"\n{len(down)} host(s) down: {', '.join(down)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
