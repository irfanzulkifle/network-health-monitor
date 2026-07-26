"""Load and validate the YAML inventory."""
from __future__ import annotations

from pathlib import Path

import yaml


def load_inventory(path: str | Path) -> tuple[list[dict], dict]:
    """Return (hosts, settings) from the inventory file.

    Validates that each host has a name and an address, and that it defines at
    least one check (icmp or ports). Raises ValueError on bad input so a typo in
    the inventory fails loudly rather than silently skipping a host.
    """
    data = yaml.safe_load(Path(path).read_text()) or {}
    hosts = data.get("hosts") or []
    settings = data.get("settings") or {}

    if not hosts:
        raise ValueError(f"No hosts defined in {path}")

    for i, h in enumerate(hosts):
        if not h.get("name"):
            raise ValueError(f"Host #{i} is missing 'name'")
        if not h.get("address"):
            raise ValueError(f"Host '{h.get('name')}' is missing 'address'")
        if not h.get("icmp") and not h.get("ports"):
            raise ValueError(
                f"Host '{h['name']}' has no checks; set icmp: true or add ports"
            )

    settings.setdefault("timeout", 3)
    settings.setdefault("latency_warn_ms", 200)
    return hosts, settings
