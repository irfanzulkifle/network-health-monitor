from nhm.alerts import Transition, detect_transitions, dispatch
from nhm.checks import CheckResult
from nhm.history import History


def _r(host, up):
    return CheckResult(host, "1.1.1.1", icmp_up=up, icmp_latency_ms=1.0 if up else None)


def test_first_seen_up_does_not_alert(tmp_path):
    h = History(tmp_path / "h.db")
    ts = detect_transitions(h, [_r("a", True)])
    assert ts == []


def test_first_seen_down_alerts(tmp_path):
    h = History(tmp_path / "h.db")
    ts = detect_transitions(h, [_r("a", False)])
    assert len(ts) == 1 and ts[0].went_down is True


def test_up_to_down_alerts(tmp_path):
    h = History(tmp_path / "h.db")
    h.record([_r("a", True)])
    ts = detect_transitions(h, [_r("a", False)])
    assert len(ts) == 1 and ts[0].went_down is True


def test_down_to_up_recovers(tmp_path):
    h = History(tmp_path / "h.db")
    h.record([_r("a", False)])
    ts = detect_transitions(h, [_r("a", True)])
    assert len(ts) == 1 and ts[0].went_down is False


def test_steady_state_no_alert(tmp_path):
    h = History(tmp_path / "h.db")
    h.record([_r("a", True)])
    ts = detect_transitions(h, [_r("a", True)])
    assert ts == []


def test_transition_message():
    t = Transition("web", "example.com", went_down=True)
    assert "DOWN" in t.message and "web" in t.message
    t2 = Transition("web", "example.com", went_down=False)
    assert "RECOVERED" in t2.message


def test_dispatch_without_webhook_is_safe(caplog):
    # no webhook url: should log and not raise
    dispatch([Transition("a", "1.1.1.1", went_down=True)], webhook_url=None)
