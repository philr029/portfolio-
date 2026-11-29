"""Generate a private dashboard for the computer running this script."""
import argparse
from datetime import datetime, timezone
from html import escape
from pathlib import Path
import time

from monitor import activity, collect, health, utc, write_atomic


def dashboard(report, watch):
    captured = utc(report["collected_utc"])
    colour, status = health(report, captured, datetime.now(timezone.utc), 1)
    idle = activity(report, captured, captured, 1, 15)
    events = report["events"]
    def tile(label, value):
        return f"<section><small>{escape(label)}</small><strong>{escape(value)}</strong></section>"
    metrics = "".join([
        tile("Health at capture", status), tile("System disk free", f'{report["free_disk_percent"]:.1f}%'),
        tile("Input activity", idle), tile("Last boot · UTC", report["last_boot_utc"] or "Unavailable")])
    rows = "".join("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in
        (event.get("timestamp_utc") or event.get("local_time_label", "Unavailable"),
         event["activity"], event["source"])) + "</tr>" for event in events)
    sources = "".join(f'<li>{escape(name)} · {escape(info["status"])}'
                      + (" · collection limit reached" if info.get("limit_reached") else "") + "</li>"
                      for name, info in report["sources"].items())
    refresh = '<meta http-equiv="refresh" content="60">' if watch else ''
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">{refresh}
<meta name="viewport" content="width=device-width,initial-scale=1"><title>My laptop · Endpoint Monitor</title>
<style>*{{box-sizing:border-box}}body{{background:#f1f4fa;color:#19243a;font:16px/1.5 system-ui;margin:0}}
main{{max-width:1080px;margin:48px auto;padding:0 22px}}h1{{font-size:clamp(2.8rem,7vw,5rem);letter-spacing:-.065em;margin:0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(195px,1fr));gap:12px}}
section,article{{background:white;border:1px solid #dbe2ee;border-radius:18px;padding:20px}}
strong,small{{display:block}}strong{{margin-top:10px}}section:first-child{{border-top:5px solid var(--state)}}
.green{{--state:#247846}}.amber{{--state:#ba7912}}.red{{--state:#b02e40}}article{{margin-top:24px;overflow:auto}}
table{{border-collapse:collapse;width:100%;text-align:left}}td,th{{padding:10px;border-bottom:1px solid #dbe2ee}}
</style><main class="{colour}"><h1>My laptop</h1><p>{escape(report["os"])} · Captured {escape(captured.astimezone().strftime("%d %b %Y at %H:%M:%S %Z"))}</p>
<div class="grid">{metrics}</div><article><h2>Recent endpoint activity</h2>
<p>{len(events)} retained events. macOS history uses device-local times. Windows event times are UTC.</p>
<table><thead><tr><th>Recorded time</th><th>Activity</th><th>Source</th></tr></thead><tbody>{rows}</tbody></table></article>
<details><summary>Collection coverage</summary><ul>{sources}</ul></details></main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("my-laptop.html"))
    parser.add_argument("--watch", action="store_true", help="refresh the snapshot every minute until stopped")
    parser.add_argument("--board", action="store_true", help="render the board-level summary")
    args = parser.parse_args()
    render = dashboard
    if args.board:
        from board_view import board_view
        render = board_view
    args.device, args.hours, args.limit, args.include_accounts = "My laptop", 24, 250, False
    while True:
        write_atomic(args.out, render(collect(args), args.watch))
        if not args.watch:
            break
        time.sleep(60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
