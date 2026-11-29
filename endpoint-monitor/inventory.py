"""Compare enrolled devices with locally collected endpoint snapshots."""
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path

from monitor import utc, write_atomic


def load_inventory(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if "device" not in (reader.fieldnames or []):
            raise ValueError("Inventory CSV requires a device column")
        devices = set()
        for row in reader:
            device = row["device"].strip()
            if not device or device in devices:
                raise ValueError(f"Empty or duplicate device on inventory line {reader.line_num}")
            devices.add(device)
    return devices


def changes(old, new):
    if old is None:
        return "First snapshot"
    notes = []
    if new["os"] != old["os"]:
        notes.append(f"OS changed from {old['os']} to {new['os']}")
    delta = new["free_disk_percent"] - old["free_disk_percent"]
    if abs(delta) >= 1:
        notes.append(f"Free disk {delta:+.1f} percentage points")
    for name, previous in sorted(old["sources"].items()):
        current = new["sources"].get(name, {}).get("status", "absent")
        if previous["status"] != current:
            notes.append(f"{name}: {previous['status']} → {current}")
    return " · ".join(notes) or "No tracked changes"


def load_tasks(path):
    tasks = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = ("device", "task", "owner", "due", "status")
        if not set(fields).issubset(reader.fieldnames or []):
            raise ValueError("Maintenance CSV requires " + ", ".join(fields))
        for row in reader:
            device, task, owner, due, status = [(row[key] or "").strip() for key in fields]
            if not device or not task or status not in {"open", "done"}:
                raise ValueError(f"Invalid maintenance task at line {reader.line_num}")
            try:
                deadline = date.fromisoformat(due)
            except ValueError as error:
                raise ValueError(f"Invalid due date at line {reader.line_num}") from error
            tasks.append((status == "done", deadline, device, task, owner or "Unassigned"))
    return sorted(tasks)


def render(enrolled, reports, now, hours, tasks=None):
    history = {}
    for report in reports:
        if report.get("schema") != 1:
            raise ValueError("Unsupported snapshot schema")
        key = report["device"]
        stamp = utc(report["collected_utc"])
        by_time = history.setdefault(key, {})
        if stamp in by_time and by_time[stamp] != report:
            raise ValueError(f"Conflicting snapshots for {key} at {stamp}")
        by_time[stamp] = report
    rows = []
    missing = 0
    for device in sorted(enrolled | history.keys()):
        records = sorted(history.get(device, {}).items(), reverse=True)
        membership = "Enrolled" if device in enrolled else "Outside inventory"
        if records:
            stamp, latest = records[0]
            age = now - stamp
            status = "Check device clock" if age < timedelta(0) else (
                "Overdue" if age > timedelta(hours=hours) else "Current")
            baseline = records[1][1] if len(records) > 1 else None
            values = [device, membership, status, stamp.strftime("%Y-%m-%d %H:%M UTC"),
                      latest["os"], changes(baseline, latest)]
        else:
            missing += 1
            values = [device, membership, "Never reported", "—", "—", "Awaiting first snapshot"]
        rows.append("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in values) + "</tr>")
    maintenance = ""
    if tasks is not None:
        task_rows = []
        overdue = 0
        for done, due, device, task, owner in tasks:
            days = (due - now.date()).days
            state = "Completed" if done else ("Overdue" if days < 0 else "Due today" if days == 0 else "Upcoming")
            overdue += state == "Overdue"
            checkins = history.get(device)
            last_seen = max(checkins).strftime("%Y-%m-%d %H:%M UTC") if checkins else "Never reported"
            cells = (state, due.isoformat(), device, task, owner, last_seen)
            task_rows.append("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in cells) + "</tr>")
        maintenance = (f"<h2>Maintenance queue</h2><p>{overdue} overdue · {len(tasks)} total tasks</p>"
                       "<section><table><thead><tr><th>Status</th><th>Due (UTC)</th><th>Device</th>"
                       "<th>Task</th><th>Owner</th><th>Last check-in</th></tr></thead><tbody>"
                       + "".join(task_rows) + "</tbody></table></section>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Endpoint inventory</title><style>body{{background:#f2f5f3;color:#173739;font:16px/1.5 system-ui;margin:0}}
main{{max-width:1200px;margin:auto;padding:32px 20px}}section{{overflow:auto;background:white;border-radius:16px}}
table{{border-collapse:collapse;width:100%}}th,td{{padding:14px;text-align:left;border-bottom:1px solid #dce6df}}
th{{background:#183d3c;color:white}}td:nth-child(3){{font-weight:650}}</style><main><h1>Endpoint inventory</h1>
<p>{len(enrolled)} enrolled · {missing} awaiting first snapshot · Overdue after {hours} hours</p>
<p>Latest check-in and changes since the previous available snapshot. Generated {now:%Y-%m-%d %H:%M UTC}.</p>
<section><table><thead><tr><th>Device</th><th>Inventory</th><th>Check-in</th><th>Last seen</th><th>OS</th><th>Changes</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></section>{maintenance}</main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path)
    parser.add_argument("snapshots", type=Path, help="Directory of JSON snapshots")
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--tasks", type=Path, help="Optional maintenance task CSV")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.hours < 1 or not args.snapshots.is_dir():
        parser.error("Supply a snapshot directory and a positive check-in interval")
    try:
        reports = [json.loads(path.read_text(encoding="utf-8-sig"))
                   for path in sorted(args.snapshots.glob("*.json"))]
        result = render(load_inventory(args.roster), reports, datetime.now(timezone.utc), args.hours,
                        load_tasks(args.tasks) if args.tasks else None)
        write_atomic(args.out, result)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"Inventory error: {error}\n")


if __name__ == "__main__":
    main()
