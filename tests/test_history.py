import time

from nhm.checks import CheckResult
from nhm.history import History


def _r(host, up, latency=None):
    return CheckResult(host, "1.1.1.1", icmp_up=up, icmp_latency_ms=latency)


def test_record_and_uptime(tmp_path):
    db = tmp_path / "h.db"
    h = History(db)
    h.record([_r("a", True, 10.0)])
    h.record([_r("a", False)])
    h.record([_r("a", True, 30.0)])
    s = h.uptime("a")
    assert s["checks"] == 3
    assert s["uptime_pct"] == round(2 / 3 * 100, 2)
    assert s["avg_latency_ms"] == 20.0  # (10+30)/2, down run has no latency


def test_uptime_unknown_host(tmp_path):
    h = History(tmp_path / "h.db")
    s = h.uptime("nope")
    assert s["checks"] == 0
    assert s["uptime_pct"] is None


def test_last_state(tmp_path):
    h = History(tmp_path / "h.db")
    assert h.last_state("a") is None
    h.record([_r("a", True, 5.0)])
    assert h.last_state("a") is True
    h.record([_r("a", False)])
    assert h.last_state("a") is False


def test_uptime_window(tmp_path):
    h = History(tmp_path / "h.db")
    old = time.time() - 3600
    h.record([_r("a", False)], ts=old)      # 1h ago, down
    h.record([_r("a", True, 5.0)])          # now, up
    # window of last 60s should only see the recent up check
    s = h.uptime("a", since_seconds=60)
    assert s["checks"] == 1
    assert s["uptime_pct"] == 100.0
