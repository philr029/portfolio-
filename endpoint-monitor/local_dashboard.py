"""Archive local endpoint reports and build a dashboard on the analyst's laptop."""
import argparse
from datetime import datetime, timezone
import hashlib
from html import escape
import json
import os
from pathlib import Path
import sys
import webbrowser

from board_view import board_view
from monitor import collect, fleet, utc, write_atomic


def default_folder():
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "EndpointMonitor" / "Dashboard"
    return Path.home() / "Library/Application Support/EndpointMonitor/Dashboard"


def build(folder, incoming):
    folder = folder.resolve()
    if any((parent / ".git").exists() for parent in (folder, *folder.parents)):
        raise ValueError("Choose a private data folder outside a Git checkout.")
    archive = folder / "snapshots"
    archive.mkdir(mode=0o700, parents=True, exist_ok=True)
    for report in incoming:
        if report.get("schema") != 1 or not isinstance(report["device"], str) or not report["device"].strip():
            raise ValueError("Expected an Endpoint Monitor snapshot with a device ID.")
        body = board_view(report)
        stamp = utc(report["collected_utc"])
        payload = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        identity = hashlib.sha256(report["device"].encode()).hexdigest()
        key = stamp.strftime("%Y%m%dT%H%M%S%fZ") + "-" + identity
        path = archive / (key + ".json")
        if path.exists() and json.loads(path.read_text(encoding="utf-8")) != report:
            raise ValueError("A different snapshot already exists for this device and time.")
        write_atomic(path, payload)
        write_atomic(folder / "reports" / (key + ".html"), body)

    paths = sorted(archive.glob("*.json"), reverse=True)
    rows = []
    for path in paths:
        report = json.loads(path.read_text(encoding="utf-8"))
        stamp = utc(report["collected_utc"]).strftime("%d %b %Y %H:%M:%S UTC")
        target = folder / "reports" / (path.stem + ".html")
        if not target.is_file():
            write_atomic(target, board_view(report))
        rows.append(f'<tr><td>{escape(report["device"])}</td><td>{stamp}</td>'
                    f'<td><a href="reports/{escape(target.name, quote=True)}">Open snapshot</a></td></tr>')
    write_atomic(folder / "fleet.html", fleet(paths, 1))
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Endpoint dashboard archive</title><style>body{font:16px/1.55 system-ui;color:#183c39;background:#f3f5f2;max-width:960px;margin:48px auto;padding:0 20px}
table{width:100%;background:white;border-collapse:collapse}th,td{text-align:left;padding:12px;border-bottom:1px solid #dce5e1}
a{color:#12554e}h1{font-size:2.5rem;line-height:1.1}</style><h1>Endpoint dashboard archive</h1>
<p><a href="fleet.html">Open latest fleet health</a></p>"""
    page += f"<h2>Snapshot history ({len(rows)})</h2><table><thead><tr><th>Device</th><th>Collected</th><th>Report</th></tr></thead><tbody>"
    target = folder / "index.html"
    write_atomic(target, page + "".join(rows) + "</tbody></table></html>")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=default_folder())
    parser.add_argument("--import", dest="imports", type=Path, nargs="+", help="Archive existing JSON snapshots instead of collecting locally")
    parser.add_argument("--device", help="Stable label when collecting on this computer")
    parser.add_argument("--open", action="store_true", help="Open the dashboard in the default browser")
    args = parser.parse_args()
    args.hours, args.limit, args.include_accounts = 24, 250, False
    try:
        reports = ([json.loads(path.read_text(encoding="utf-8-sig")) for path in args.imports]
                   if args.imports else [collect(args)])
        target = build(args.folder, reports)
        print(target)
        if args.open:
            webbrowser.open(target.as_uri())
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"Dashboard error: {error}\n")


if __name__ == "__main__":
    main()
