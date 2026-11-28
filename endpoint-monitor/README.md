# Endpoint Monitor

Collect security and uptime evidence on Windows and macOS laptops you administer. Combine snapshots into a local HTML report that shows the latest submission per device, stale devices, disk space, recorded boot time, and recent activity.

| Coverage | Windows | macOS |
| --- | --- | --- |
| Sign-in activity | Security log sign-in successes and failures, sign-outs, and lock/unlock where auditing records them. Windows logon events include service and network logons. | Retained console and terminal sessions from `last`. These are session records, with local time labels. |
| Restart and power | System log power events, restart/shutdown requests and unexpected shutdown evidence, plus OS boot time. | Retained restart and shutdown entries from `last`, plus OS boot time when endpoint permissions allow it. |
| Health | OS version, system drive free space, and uptime when boot time is available. | OS version, free space reported for the system volume, and uptime when boot time is available. |

## Collect a snapshot

Use Python 3.9 or newer. Assign a stable, unique device ID to each laptop. Store each report outside the source checkout in a protected folder.

Windows PowerShell:

```powershell
py -3 monitor.py collect --device win-laptop-01 --hours 24 --out "$env:LOCALAPPDATA\EndpointMonitor\win-laptop-01.json"
```

macOS:

```sh
python3 monitor.py collect --device mac-laptop-01 --out "$HOME/Library/Application Support/EndpointMonitor/mac-laptop-01.json"
```

On Windows, the collection identity needs permission to read the Security log. Review the access and audit configuration through your existing device management process. The report records unavailable sources separately from readable sources with zero matching events. `--limit` sets the event cap per Windows channel or the macOS history limit. `--hours` applies to Windows. Account names are omitted by default. Use `--include-accounts` only where your monitoring process needs that detail. A missing event can reflect audit policy, log retention, or unsupported coverage.

## Build a fleet view

Place laptop snapshots in an access-controlled folder via an approved transfer method. Run this on an analyst machine and open the resulting HTML in a browser.

```sh
python3 monitor.py fleet win-laptop-01.json mac-laptop-01.json --stale-hours 30 --out fleet.html
```

Use Task Scheduler on Windows or launchd on macOS to schedule the same collection command through your normal device management process. A daily collection pairs with the default 30-hour stale threshold. Schedule report generation separately or rerun it after gathering new snapshots. The prototype writes files locally and has no upload service, live alerting, or installer. Archived snapshots are separate inputs. The HTML view selects the newest snapshot for each device ID.

## Coverage boundaries

macOS session history may omit failed sign-ins, screen unlocks, and sessions or power events that were never retained. Its history labels omit the year and UTC offset, so the dashboard displays them as recorded. Power log entries are signals, and one restart may have several related Windows records. Use existing endpoint security or device management for continuous telemetry such as patching, malware detections and encrypted fleet transport. Keep real snapshots and generated fleet reports out of the public repository.

Sources: [Microsoft Get-WinEvent](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent) · [Microsoft Windows Event Forwarding](https://learn.microsoft.com/en-us/windows/security/operating-system-security/device-management/use-windows-event-forwarding-to-assist-with-intrusion-detection) · [Apple PowerManagement source](https://github.com/apple-oss-distributions/PowerManagement/blob/main/pmset/pmset.m)
