# network-health-monitor

An async command line tool that monitors host reachability and TCP service
ports from a YAML inventory, stores results in SQLite, tracks uptime and
latency and sends an alert only when a host changes state. The core uses the
Python standard library, so the single dependency is a YAML parser.

## What it does

- Checks each host with an ICMP ping and TCP connects to named ports, all
  concurrently with asyncio
- Records every run in SQLite and computes uptime percentage and average
  latency per host
- Fires an alert on a state change (up to down or down to recovered) rather
  than on every run, so a host that stays down does not spam you
- Sends alerts to a webhook (Slack or Discord style) and writes a structured
  log line
- Produces a CSV or a self contained HTML report from the history
- Runs on a schedule through a systemd timer

## Why state-change alerting

Polling every few minutes and alerting on every down result floods the channel
and trains people to ignore it. This tool reads the previous state from the
history before recording the new run, so it only alerts on the transition. A
host that has been down for an hour produces one alert, not twelve an hour.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q

# run a check against the sample inventory
python -m nhm.cli --inventory inventory.yaml
```

Example output:

```
HOST            ADDRESS             STATUS    LATENCY     PORTS
---------------------------------------------------------------
cloudflare-dns  1.1.1.1             UP        12.0ms      53
github          github.com          UP        45.0ms      22 443
```

The process exits 0 when every host is up and 1 when any host is down, so it
works as a health gate in a cron job or a CI step.

## Inventory

Hosts and thresholds live in `inventory.yaml`:

```yaml
hosts:
  - name: github
    address: github.com
    icmp: true
    ports: [443, 22]

settings:
  timeout: 3
  latency_warn_ms: 200
```

A host with no `icmp` and no `ports` is rejected at load time, so a typo fails
loudly instead of silently skipping a target.

## Alerts

Set a webhook URL in the environment and the tool posts a JSON payload on each
transition:

```bash
export NHM_WEBHOOK_URL="https://hooks.example.com/xxxx"
python -m nhm.cli --inventory inventory.yaml --db history/nhm.db
```

Payload:

```json
{"text": "[DOWN] github (github.com)", "host": "github",
 "address": "github.com", "status": "down"}
```

With no webhook set, transitions are still written to the log.

## Reports

```bash
python -m nhm.cli --db history/nhm.db --uptime          # table in the terminal
python -m nhm.cli --db history/nhm.db --html report.html
python -m nhm.cli --db history/nhm.db --csv report.csv
```

## Scheduling with systemd

The `systemd/` directory has a oneshot service and a timer that runs it every
five minutes:

```bash
sudo cp -r . /opt/network-health-monitor
sudo cp systemd/nhm.service systemd/nhm.timer /etc/systemd/system/
sudo systemctl enable --now nhm.timer
systemctl list-timers nhm.timer
```

## How the checks work

- ICMP uses the system `ping` binary with a one packet count and a deadline, so
  it needs no raw socket privileges or root
- TCP uses `asyncio.open_connection` with a timeout; a successful connect means
  the port is open
- A host counts as up if the ping replies or any checked port is open, which
  handles targets that block ICMP but serve traffic

## Layout

```
nhm/checks.py      async ICMP and TCP checks
nhm/inventory.py   YAML load and validation
nhm/history.py     SQLite store, uptime and latency
nhm/alerts.py      transition detection and webhook
nhm/report.py      CSV and HTML reports
nhm/cli.py         command line entry point
systemd/           service and timer units
tests/             pytest suite
```

## Tests

The suite covers the check result logic, TCP connect against a real local
socket, inventory validation, uptime maths over a time window, transition
detection for every state change and report generation. Run `python -m pytest`.
