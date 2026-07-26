import asyncio

import pytest

from nhm.checks import CheckResult, _tcp_check, check_host
from nhm.inventory import load_inventory


def test_check_result_up_via_icmp():
    r = CheckResult("h", "1.1.1.1", icmp_up=True, icmp_latency_ms=10.0)
    assert r.up is True


def test_check_result_up_via_port():
    r = CheckResult("h", "1.1.1.1", icmp_up=False, icmp_latency_ms=None, ports={443: True})
    assert r.up is True


def test_check_result_down():
    r = CheckResult("h", "1.1.1.1", icmp_up=False, icmp_latency_ms=None, ports={443: False})
    assert r.up is False


def test_tcp_check_closed_port_is_false():
    # port 1 on localhost is almost certainly closed; connect must fail fast
    ok = asyncio.run(_tcp_check("127.0.0.1", 1, timeout=2))
    assert ok is False


def test_tcp_check_open_port_is_true():
    async def run():
        server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            return await _tcp_check("127.0.0.1", port, timeout=2)
        finally:
            server.close()
            await server.wait_closed()

    assert asyncio.run(run()) is True


def test_inventory_loads(tmp_path):
    p = tmp_path / "inv.yaml"
    p.write_text(
        "hosts:\n"
        "  - name: local\n"
        "    address: 127.0.0.1\n"
        "    ports: [22]\n"
    )
    hosts, settings = load_inventory(p)
    assert hosts[0]["name"] == "local"
    assert settings["timeout"] == 3  # default injected


def test_inventory_rejects_host_without_checks(tmp_path):
    p = tmp_path / "inv.yaml"
    p.write_text("hosts:\n  - name: bad\n    address: 1.1.1.1\n")
    with pytest.raises(ValueError):
        load_inventory(p)
