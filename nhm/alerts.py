"""State-change alerting: fire only on transitions, not every run."""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass

from .checks import CheckResult
from .history import History

logger = logging.getLogger("nhm.alerts")


@dataclass
class Transition:
    host: str
    address: str
    went_down: bool  # True = up->down, False = down->up (recovered)

    @property
    def message(self) -> str:
        state = "DOWN" if self.went_down else "RECOVERED"
        return f"[{state}] {self.host} ({self.address})"


def detect_transitions(history: History, results: list[CheckResult]) -> list[Transition]:
    """Compare each result against the last recorded state.

    Call this BEFORE recording the new results, so last_state reflects the
    previous run. A host with no history is treated as its current state, so a
    first-ever DOWN still alerts but a first-ever UP does not spam.
    """
    transitions = []
    for r in results:
        prev = history.last_state(r.host)
        if prev is None:
            # unseen host: alert only if it starts down
            if not r.up:
                transitions.append(Transition(r.host, r.address, went_down=True))
            continue
        if prev and not r.up:
            transitions.append(Transition(r.host, r.address, went_down=True))
        elif not prev and r.up:
            transitions.append(Transition(r.host, r.address, went_down=False))
    return transitions


def send_webhook(url: str, transition: Transition, timeout: float = 5) -> bool:
    """POST a JSON payload to a webhook. Returns True on 2xx.

    Payload shape works for a generic endpoint; a `text` field also renders in
    Slack/Discord-style incoming webhooks.
    """
    payload = {
        "text": transition.message,
        "host": transition.host,
        "address": transition.address,
        "status": "down" if transition.went_down else "recovered",
    }
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, OSError) as e:
        logger.error("webhook failed for %s: %s", transition.host, e)
        return False


def dispatch(transitions: list[Transition], webhook_url: str | None) -> None:
    """Log every transition and optionally send a webhook for each."""
    for t in transitions:
        if t.went_down:
            logger.warning(t.message)
        else:
            logger.info(t.message)
        if webhook_url:
            send_webhook(webhook_url, t)
