"""SQLite history store: persist each check run and compute uptime."""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .checks import CheckResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        REAL    NOT NULL,
    host      TEXT    NOT NULL,
    address   TEXT    NOT NULL,
    up        INTEGER NOT NULL,
    latency_ms REAL
);
CREATE INDEX IF NOT EXISTS idx_checks_host_ts ON checks(host, ts);
"""


class History:
    """Thin wrapper over a SQLite file storing one row per host per run."""

    def __init__(self, db_path: str | Path = "history/nhm.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as c:
            c.executescript(SCHEMA)
            c.commit()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def record(self, results: list[CheckResult], ts: float | None = None) -> None:
        ts = ts if ts is not None else time.time()
        rows = [
            (ts, r.host, r.address, int(r.up), r.icmp_latency_ms)
            for r in results
        ]
        with closing(self._conn()) as c:
            c.executemany(
                "INSERT INTO checks (ts, host, address, up, latency_ms) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )
            c.commit()

    def uptime(self, host: str, since_seconds: float | None = None) -> dict:
        """Return uptime stats for a host over an optional trailing window."""
        q = "SELECT up, latency_ms FROM checks WHERE host = ?"
        params: list = [host]
        if since_seconds is not None:
            q += " AND ts >= ?"
            params.append(time.time() - since_seconds)
        with closing(self._conn()) as c:
            rows = c.execute(q, params).fetchall()

        total = len(rows)
        if total == 0:
            return {"host": host, "checks": 0, "uptime_pct": None, "avg_latency_ms": None}

        up_count = sum(r["up"] for r in rows)
        latencies = [r["latency_ms"] for r in rows if r["latency_ms"] is not None]
        avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else None
        return {
            "host": host,
            "checks": total,
            "uptime_pct": round(up_count / total * 100, 2),
            "avg_latency_ms": avg_latency,
        }

    def last_state(self, host: str) -> bool | None:
        """Return the most recent up/down state for a host, or None if unseen."""
        with closing(self._conn()) as c:
            row = c.execute(
                "SELECT up FROM checks WHERE host = ? ORDER BY ts DESC LIMIT 1",
                (host,),
            ).fetchone()
        return bool(row["up"]) if row else None
