#!/usr/bin/env python3
"""Collect endpoint activity locally and render an offline fleet report."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile

WINDOWS_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$start = (Get-Date).AddHours(-__HOURS__)
$limit = __LIMIT__
function Read-Events($channel, $ids) {
    try {
        $items = @(Get-WinEvent -FilterHashtable @{
            LogName = $channel; Id = $ids; StartTime = $start
        } -MaxEvents $limit | ForEach-Object {
            $fields = @{}
            if (__ACCOUNTS__ -and $channel -eq 'Security') {
                foreach ($field in ([xml]$_.ToXml()).Event.EventData.Data) {
                    $fields[[string]$field.Name] = [string]$field.'#text'
                }
            }
            @{
                id = $_.Id; record = $_.RecordId; provider = $_.ProviderName
                timestamp = $_.TimeCreated.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", [Globalization.CultureInfo]::InvariantCulture)
                account = $fields['TargetUserName']
            }
        })
        return @{ status = 'ok'; events = $items; limit_reached = ($items.Count -ge $limit) }
    } catch {
        if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') {
            return @{ status = 'ok'; events = @(); limit_reached = $false }
        }
        return @{ status = 'unavailable'; events = @(); reason = $_.FullyQualifiedErrorId }
    }
}
$boot = $null
try { $boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", [Globalization.CultureInfo]::InvariantCulture) } catch {}
@{
    last_boot = $boot
    Security = (Read-Events 'Security' @(4624, 4625, 4634, 4647, 4800, 4801))
    System = (Read-Events 'System' @(1, 41, 42, 1074, 6005, 6006, 6008))
} | ConvertTo-Json -Depth 6 -Compress
"""

SECURITY = {4624: "Sign-in succeeded", 4625: "Sign-in failed", 4634: "Logon session ended",
            4647: "User initiated sign-out", 4800: "Workstation locked", 4801: "Workstation unlocked"}
SYSTEM = {
    ("microsoft-windows-power-troubleshooter", 1): "Wake recorded",
    ("microsoft-windows-kernel-power", 41): "Boot following unclean shutdown",
    ("microsoft-windows-kernel-power", 42): "Sleep recorded",
    ("user32", 1074): "Planned shutdown or restart requested",
    ("eventlog", 6005): "Event Log service started",
    ("eventlog", 6006): "Event Log service stopped",
    ("eventlog", 6008): "Unexpected shutdown recorded",
}


def run_command(args):
    return subprocess.run(args, check=True, capture_output=True, encoding="utf-8",
                          errors="replace", timeout=45).stdout


def utc(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("expected a timezone-aware timestamp")
    return stamp.astimezone(timezone.utc)


def normalise_windows(raw):
    events, sources = [], {}
    for channel in ("Security", "System"):
        result = raw[channel]
        sources[channel] = {key: value for key, value in result.items() if key != "events"}
        for event in result["events"]:
            event_id = event["id"]
            kind = (SECURITY.get(event_id) if channel == "Security" else
                    SYSTEM.get((event["provider"].casefold(), event_id)))
            if kind:
                events.append({"activity": kind, "timestamp_utc": utc(event["timestamp"]).isoformat(),
                               "source": channel, "event_id": event_id, "record": event["record"],
                               **({"account": event["account"]} if event.get("account") else {})})
    return raw.get("last_boot"), sorted(events, key=lambda row: row["timestamp_utc"], reverse=True), sources


def windows(hours, limit, accounts):
    script = (WINDOWS_QUERY.replace("__HOURS__", str(hours)).replace("__LIMIT__", str(limit))
              .replace("__ACCOUNTS__", "$true" if accounts else "$false"))
    root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    executable = root / "System32/WindowsPowerShell/v1.0/powershell.exe"
    output = run_command([str(executable), "-NoProfile", "-NonInteractive", "-Command", script])
    return normalise_windows(json.loads(output))


def parse_mac_history(lines, accounts):
    events = []
    for line in lines.splitlines():
        match = re.match(r"^\s*(\S+)\s+(\S+).*?\b((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+"
                         r"[A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}(?::\d{2})?)", line)
        if not match:
            continue
        account, terminal, time_label = match.groups()
        if account in {"wtmp", "utx.log"}:
            continue
        if account in {"reboot", "shutdown"} and terminal == "time":
            activity = "Restart recorded" if account == "reboot" else "Shutdown recorded"
        else:
            activity = "Console session recorded" if terminal == "console" else "Terminal session recorded"
        event = {"activity": activity, "local_time_label": time_label, "source": "macOS last"}
        if accounts and activity.endswith("session recorded"):
            event["account"] = account
        events.append(event)
    return events


def mac(limit, accounts):
    boot = None
    sources = {}
    try:
        output = run_command(["/usr/sbin/sysctl", "-n", "kern.boottime"])
        seconds = re.search(r"\bsec\s*=\s*(\d+)", output)
        if not seconds:
            raise ValueError("unrecognised boot time format")
        boot = datetime.fromtimestamp(int(seconds[1]), timezone.utc).isoformat()
        sources["macOS boot time"] = {"status": "ok"}
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        sources["macOS boot time"] = {"status": "unavailable", "reason": str(error)}
    try:
        # Use consistent weekday/month tokens independent of the laptop locale.
        output = subprocess.run(["/usr/bin/last", "-n", str(limit)], check=True, capture_output=True,
                                encoding="utf-8", errors="replace", timeout=45,
                                env={**os.environ, "LC_ALL": "C"}).stdout
        events = parse_mac_history(output, accounts)
        sources["macOS last"] = {"status": "limited", "limit_reached": len(events) >= limit,
                                 "reason": "Retained session history; local labels omit year and UTC offset."}
    except (OSError, subprocess.SubprocessError) as error:
        events = []
        sources["macOS last"] = {"status": "unavailable", "reason": str(error)}
    return boot, events, sources


def windows_idle():
    import ctypes as c
    from ctypes import wintypes as w

    class Session(c.Structure):
        _fields_ = (
            [("state", c.c_int), ("session_id", w.DWORD), ("counters", w.DWORD * 6)]
            + [("station", c.c_wchar * 32), ("domain", c.c_wchar * 17),
               ("user", c.c_wchar * 21)]
            + [(name, c.c_int64) for name in
               ("connected", "disconnected", "last_input", "logon", "current")]
        )

    kernel = c.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    kernel.WTSGetActiveConsoleSessionId.restype = w.DWORD
    session_id = kernel.WTSGetActiveConsoleSessionId()
    if session_id == 0xFFFFFFFF:
        return None
    api = c.WinDLL("wtsapi32", use_last_error=True, winmode=0x800)
    query = api.WTSQuerySessionInformationW
    query.argtypes = [w.HANDLE, w.DWORD, c.c_int, c.POINTER(c.c_void_p), c.POINTER(w.DWORD)]
    query.restype = w.BOOL
    api.WTSFreeMemory.argtypes = [c.c_void_p]
    api.WTSFreeMemory.restype = None
    buffer, size = c.c_void_p(), w.DWORD()
    # WTSSessionInfo returns WTSINFOW for the physical console session.
    if not query(None, session_id, 24, c.byref(buffer), c.byref(size)):
        return None
    try:
        if not buffer or size.value < c.sizeof(Session):
            return None
        session = c.cast(buffer, c.POINTER(Session)).contents
        if not session.user or not 0 < session.last_input <= session.current:
            return None
        return (session.current - session.last_input) // 10_000_000
    finally:
        api.WTSFreeMemory(buffer)


def mac_idle(output):
    values = re.findall(r'"HIDIdleTime"\s*=\s*(\d+)', output)
    return min(map(int, values)) // 1_000_000_000 if values else None


def input_idle(system):
    try:
        if system == "Windows":
            return windows_idle(), "Windows console session"
        output = run_command(["/usr/sbin/ioreg", "-r", "-c", "IOHIDSystem", "-d", "1"])
        return mac_idle(output), "macOS device input"
    except (OSError, subprocess.SubprocessError, AttributeError):
        return None, "Unavailable"


def health(report, stamp, now, stale_hours):
    if stamp < now - timedelta(hours=stale_hours * 2):
        return "red", "Overdue"
    disk = float(report["free_disk_percent"])
    if disk < 10:
        return "red", "Disk critically low"
    if stamp < now - timedelta(hours=stale_hours):
        return "amber", "Stale"
    if disk < 20:
        return "amber", "Low disk space"
    if any(info["status"] == "unavailable" or info.get("limit_reached")
           for info in report["sources"].values()):
        return "amber", "Collection needs review"
    return "green", "Current"


def activity(report, stamp, now, stale_hours, idle_minutes):
    seconds = report.get("idle_seconds")
    if seconds is None or stamp < now - timedelta(hours=stale_hours):
        return "Input state unavailable"
    state = "Idle" if seconds >= idle_minutes * 60 else "Recent input"
    return f"{state} at capture · {seconds // 60} min {seconds % 60} sec since input"


def collect(args):
    system = platform.system()
    if system == "Windows":
        boot, events, sources = windows(args.hours, args.limit, args.include_accounts)
        if not boot:
            sources["Windows boot time"] = {"status": "unavailable"}
    elif system == "Darwin":
        boot, events, sources = mac(args.limit, args.include_accounts)
    else:
        raise ValueError("collection runs on Windows or macOS")
    idle, idle_source = input_idle(system)
    disk = shutil.disk_usage(Path.home().anchor)
    now = datetime.now(timezone.utc)
    boot_time = utc(boot) if boot else None
    return {"schema": 1, "device": args.device or socket.gethostname(), "os": platform.platform(),
            "collected_utc": now.isoformat(), "last_boot_utc": boot_time.isoformat() if boot_time else None,
            "uptime_hours": round((now - boot_time).total_seconds() / 3600, 1) if boot_time else None,
            "free_disk_percent": round(100 * disk.free / disk.total, 1),
            "windows_lookback_hours": args.hours if system == "Windows" else None,
            "idle_seconds": idle, "idle_source": idle_source,
            "sources": sources, "events": events}


def write_atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".endpoint-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def fleet(paths, stale_hours, idle_minutes=15):
    latest = {}
    for path in paths:
        report = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(report, dict) or report.get("schema") != 1:
            raise ValueError(f"{path}: unsupported snapshot schema")
        report_time = utc(report["collected_utc"])
        device = report["device"]
        if device not in latest or report_time > latest[device][0]:
            latest[device] = report_time, report
    now = datetime.now(timezone.utc)
    escape = lambda value: html.escape(str(value))
    cards = []
    for device, (stamp, report) in sorted(latest.items()):
        colour, state = health(report, stamp, now, stale_hours)
        input_state = activity(report, stamp, now, stale_hours, idle_minutes)
        disk = float(report["free_disk_percent"])
        sources = "".join(
            "<li>" + escape(name) + " · " + escape(info["status"])
            + (" · event limit reached" if info.get("limit_reached") else "")
            + (" · " + escape(info["reason"]) if info.get("reason") else "") + "</li>"
            for name, info in report["sources"].items()
        )
        rows = "".join("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in (
            event.get("timestamp_utc") or event.get("local_time_label", "Unavailable"),
            event["activity"], event.get("account", "—"), event["source"]
        )) + "</tr>" for event in report["events"])
        cards.append(f"""<article><h2>{escape(device)} <small class="light {colour}">{state}</small></h2>
<p>{escape(report['os'])} · Collected {escape(stamp.isoformat())}</p>
<p>Last boot: {escape(report.get('last_boot_utc') or 'Unavailable')} · Free disk: {disk:.1f}%</p>
<p>{escape(input_state)} · {escape(report.get('idle_source', 'No input source in snapshot'))}</p>
<ul>{sources}</ul><details><summary>Activity ({len(report['events'])} records)</summary>
<div class="table"><table><thead><tr><th>Recorded time</th><th>Activity</th><th>Account</th><th>Source</th></tr></thead>
<tbody>{rows}</tbody></table></div></details></article>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Endpoint Monitor</title>
<style>body{font:16px/1.55 system-ui;background:#f1f4fa;color:#192435;margin:0}
main{max-width:1040px;margin:44px auto;padding:0 20px}h1{font-size:clamp(2rem,6vw,3.5rem);letter-spacing:-.05em}
article{background:white;margin:20px 0;padding:24px;border:1px solid #d8e1ef;border-radius:18px}
h2{margin:0}.light{font-size:.65em;padding:4px 10px;border-radius:20px;white-space:normal}.green{color:#124920;background:#d8f3df}.amber{color:#633800;background:#ffedc3}.red{color:#7e1a20;background:#ffe1e3}summary{cursor:pointer}
.table{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left}td,th{padding:8px;border-bottom:1px solid #d8e1ef}
</style><main><h1>Endpoint Monitor</h1>""" + (
        f"<p>{len(latest)} devices · Latest snapshot per device · Amber after {stale_hours} hours · Red after {stale_hours * 2} hours · Idle at {idle_minutes} minutes</p>"
        + "".join(cards) + "</main></html>"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot = commands.add_parser("collect")
    snapshot.add_argument("--out", required=True, type=Path)
    snapshot.add_argument("--device", help="Unique fleet ID; defaults to the hostname")
    snapshot.add_argument("--hours", type=int, default=24, help="Windows lookback in hours")
    snapshot.add_argument("--limit", type=int, default=250, help="Max events per source")
    snapshot.add_argument("--include-accounts", action="store_true")
    report = commands.add_parser("fleet")
    report.add_argument("snapshots", nargs="+", type=Path)
    report.add_argument("--out", required=True, type=Path)
    report.add_argument("--stale-hours", type=float, default=1)
    report.add_argument("--idle-minutes", type=int, default=15)
    args = parser.parse_args()
    try:
        if args.command == "collect":
            if not 1 <= args.hours <= 720 or not 1 <= args.limit <= 10000:
                parser.error("hours must be 1–720 and limit must be 1–10000")
            content = json.dumps(collect(args), indent=2) + "\n"
        else:
            if not 0.25 <= args.stale_hours <= 8760 or not 1 <= args.idle_minutes <= 1440:
                parser.error("stale-hours must be 0.25–8760 and idle-minutes 1–1440")
            content = fleet(args.snapshots, args.stale_hours, args.idle_minutes)
        write_atomic(args.out, content)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
