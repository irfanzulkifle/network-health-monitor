"""Generate CSV and HTML summary reports from history."""
from __future__ import annotations

import csv
import html
from pathlib import Path

from .history import History


def write_csv(history: History, hosts: list[dict], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["host", "checks", "uptime_pct", "avg_latency_ms"])
        for h in sorted(hosts, key=lambda x: x["name"]):
            s = history.uptime(h["name"])
            w.writerow([s["host"], s["checks"], s["uptime_pct"], s["avg_latency_ms"]])
    return path


def write_html(history: History, hosts: list[dict], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for h in sorted(hosts, key=lambda x: x["name"]):
        s = history.uptime(h["name"])
        last = history.last_state(h["name"])
        state = "up" if last else ("down" if last is False else "unknown")
        pct = s["uptime_pct"]
        pct_txt = f"{pct}%" if pct is not None else "-"
        lat = s["avg_latency_ms"]
        lat_txt = f"{lat} ms" if lat is not None else "-"
        rows.append(
            f"<tr class='{state}'>"
            f"<td>{html.escape(s['host'])}</td>"
            f"<td class='state'>{state.upper()}</td>"
            f"<td>{s['checks']}</td><td>{pct_txt}</td><td>{lat_txt}</td></tr>"
        )
    body = "\n".join(rows)
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Network Health Report</title>
<style>
  body {{ font-family: system-ui, sans-serif; background:#0f172a; color:#e2e8f0; margin:2rem; }}
  h1 {{ font-size:1.3rem; }}
  table {{ border-collapse:collapse; width:100%; max-width:720px; }}
  th, td {{ text-align:left; padding:.5rem .75rem; border-bottom:1px solid #1e293b; }}
  th {{ color:#94a3b8; font-weight:600; }}
  .state {{ font-weight:700; }}
  tr.up .state {{ color:#22c55e; }}
  tr.down .state {{ color:#ef4444; }}
  tr.unknown .state {{ color:#eab308; }}
</style></head><body>
<h1>Network Health Report</h1>
<table>
<thead><tr><th>Host</th><th>State</th><th>Checks</th><th>Uptime</th><th>Avg latency</th></tr></thead>
<tbody>
{body}
</tbody></table>
</body></html>
"""
    path.write_text(doc)
    return path
