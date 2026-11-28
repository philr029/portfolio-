#!/usr/bin/env python3
"""Review exported sign-in events offline."""
import argparse
from collections import defaultdict, deque
import csv
from datetime import datetime, timedelta, timezone
import ipaddress
import json
from pathlib import Path
import sys

FIELDS = {"timestamp", "account", "source_ip", "outcome"}


def load_events(path):
    events = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not FIELDS.issubset(reader.fieldnames or []):
            raise ValueError("CSV must contain timestamp, account, source_ip and outcome")
        for row in reader:
            try:
                timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    raise ValueError("timestamp needs a timezone")
                account = row["account"].strip().casefold()
                source_ip = str(ipaddress.ip_address(row["source_ip"].strip()))
                outcome = row["outcome"].strip().lower()
                if not account or outcome not in {"failure", "success"}:
                    raise ValueError("expected an account and a success or failure outcome")
            except (ValueError, AttributeError, TypeError) as error:
                raise ValueError(f"CSV line {reader.line_num}: {error}") from error
            events.append((timestamp.astimezone(timezone.utc), account, source_ip, outcome, reader.line_num))
    return sorted(events, key=lambda event: (event[0], event[4]))


def find_alerts(events, threshold, window):
    failures = defaultdict(deque)
    alerts = []
    for timestamp, account, source_ip, outcome, line in events:
        key = account, source_ip
        recent = failures[key]
        while recent and recent[0][0] < timestamp - window:
            recent.popleft()
        if outcome == "failure":
            recent.append((timestamp, line))
            rule = "repeated_failures" if len(recent) == threshold else None
        else:
            rule = "success_after_failures" if len(recent) >= threshold else None
        if rule:
            alerts.append({
                "rule": rule,
                "timestamp_utc": timestamp.isoformat(),
                "account": account,
                "source_ip": source_ip,
                "failure_count": len(recent),
                "evidence_csv_lines": [item[1] for item in recent] + ([line] if outcome == "success" else []),
            })
        if outcome == "success":
            failures.pop(key)
    return alerts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--threshold", type=int, default=5)
    parser.add_argument("--window-minutes", type=int, default=10)
    args = parser.parse_args()
    if args.threshold < 1 or not 1 <= args.window_minutes <= 525600:
        parser.error("threshold must be positive and window-minutes must be between 1 and 525600")
    try:
        events = load_events(args.csv_file)
        alerts = find_alerts(events, args.threshold, timedelta(minutes=args.window_minutes))
    except (OSError, ValueError, OverflowError, csv.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"events_reviewed": len(events), "alerts": alerts}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
