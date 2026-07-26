import re

from nhm.checks import CheckResult
from nhm.history import History
from nhm.report import write_csv, write_html

HOSTS = [{"name": "a", "address": "1.1.1.1"}, {"name": "b", "address": "8.8.8.8"}]


def _seed(db):
    h = History(db)
    h.record([CheckResult("a", "1.1.1.1", True, 12.0),
              CheckResult("b", "8.8.8.8", False, None)])
    return h


def test_csv_report(tmp_path):
    h = _seed(tmp_path / "h.db")
    p = write_csv(h, HOSTS, tmp_path / "out.csv")
    text = p.read_text()
    assert "host,checks,uptime_pct,avg_latency_ms" in text
    assert "a,1,100.0,12.0" in text


def test_html_report(tmp_path):
    h = _seed(tmp_path / "h.db")
    p = write_html(h, HOSTS, tmp_path / "out.html")
    text = p.read_text()
    assert "<table" in text
    assert "UP" in text and "DOWN" in text
    # host name appears in a cell
    assert re.search(r"<td>a</td>", text)
