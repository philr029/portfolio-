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
python3 monitor.py fleet win-laptop-01.json mac-laptop-01.json --stale-hours 1 --out fleet.html
```

Use the admin installers below to schedule collection. Set the fleet freshness threshold to match how often you can transfer snapshots. The collector writes files locally. The fleet report refreshes when regenerated with fresh snapshots. Archived snapshots are separate inputs. The HTML view selects the newest snapshot for each device ID.

## Coverage boundaries

macOS session history may omit failed sign-ins, screen unlocks, and sessions or power events that were never retained. Its history labels omit the year and UTC offset, so the dashboard displays them as recorded. Power log entries are signals, and one restart may have several related Windows records. Use existing endpoint security or device management for continuous telemetry such as patching, malware detections and encrypted fleet transport. Keep real snapshots and generated fleet reports out of the public repository.

Sources: [Microsoft Get-WinEvent](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent) · [Microsoft Windows Event Forwarding](https://learn.microsoft.com/en-us/windows/security/operating-system-security/device-management/use-windows-event-forwarding-to-assist-with-intrusion-detection) · [Apple PowerManagement source](https://github.com/apple-oss-distributions/PowerManagement/blob/main/pmset/pmset.m)

## Admin-only background setup

Run the installer from a trusted local copy of this folder on a managed laptop after notifying its users. Both jobs run on a 15-minute interval by default while the device is awake. Each job writes one latest snapshot and can run when nobody is signed in. The jobs do not wake sleeping laptops. Review the setup on a test laptop before fleet deployment.

**Windows** — install a signed, machine-wide Python 3.9+ under Program Files using your approved software source. In an elevated Windows PowerShell session, supply its actual path:

```powershell
.\install-windows.ps1 -PythonPath 'C:\Program Files\Python313\python.exe' -DeviceId win-laptop-01
```

The scheduled task is named `Portfolio Endpoint Monitor`. SYSTEM and local Administrators have access to the install directory and latest snapshot under `%ProgramFiles%\PortfolioEndpointMonitor`. Windows console idle time uses session metadata. Remote sessions are outside this measurement. Stop future collection with `.\install-windows.ps1 -Uninstall` from an elevated session.

**macOS** — use Apple-provided Python 3.9+ from approved developer tools:

```sh
sudo /bin/bash install-macos.sh mac-laptop-01
```

The system job is named `org.portfolio.endpoint-monitor`. Root owns the private directory `/Library/PortfolioEndpointMonitor`. Retrieve its snapshot through an approved admin workflow. Stop future collection with `sudo /bin/bash install-macos.sh --uninstall`. Both uninstall commands leave the last snapshot for an administrator to handle under the existing retention policy.

### Read the traffic lights

- **Green — Current.** The snapshot is recent and no configured health check needs attention.
- **Amber — Review.** The snapshot is older than one hour by default, disk space is below 20%, or a log source is unavailable or capped.
- **Red — Attention.** The snapshot is older than two hours by default, or available disk space is below 10%.

Tune the freshness cutoff with `fleet --stale-hours`. Run the fleet command again after transferring fresh snapshots. Idle is a separate status. It reports elapsed time since physical console input on Windows or device input on macOS, sampled at collection time. The default idle threshold is 15 minutes, configurable with `--idle-minutes`. Idle data may be unavailable and cannot establish who is at the laptop or whether they are working. The monitor stores elapsed idle time rather than the input itself, and does not collect screenshots, keystrokes, or browsing history.

Background jobs have no network listener or upload function. Keep the installed program, interpreter, logs and fleet reports under admin control. Only move snapshots through an existing authenticated, encrypted company channel with restricted access. Manage user notice, access, and retention through your organisation’s existing policies.

[Microsoft session metadata reference](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfow) · [Apple launchd guide](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)

## Endpoint inventory and changes

Create a CSV with a `device` header and one unique collector device ID per row. Put JSON snapshots in a separate private directory. Keep timestamped copies from successive collections to see changes between the two latest snapshots per laptop.

```sh
python3 inventory.py roster.csv snapshots --hours 24 --out inventory.html
```

The report includes enrolled laptops that have never submitted a snapshot, late check-ins, and devices outside the roster. It compares OS versions, free disk space (changes of at least one percentage point), and changes to previously recorded log-source statuses. Freshness reflects the collection timestamp. Render the report again to update it.

For a private dashboard of the current laptop, run `python3 my_laptop.py --board --out board-dashboard.html`. Add `--watch` for minute-by-minute updates while running. On Windows, use `py -3` in place of `python3`.

## Device maintenance queue

Supply a private task CSV to track work alongside each device’s last check-in. Open tasks appear first in deadline order. Deadlines use the UTC calendar date. Set a row’s status to `done` and regenerate the report when the work is complete.

```csv
device,task,owner,due,status
demo-mac,Verify boot log coverage,IT Operations,2026-12-01,open
demo-win,Review storage after cleanup,Support,2026-11-25,done
```

```sh
python3 inventory.py roster.csv snapshots --tasks tasks.csv --out inventory.html
```

## Work laptop dashboard and history

From the endpoint-monitor folder run `py -3 local_dashboard.py --open` on Windows or `python3 local_dashboard.py --open` on macOS. Each run collects the local laptop and opens a dashboard with the latest fleet health and a dated board report for every archived snapshot. Reopen the saved index.html at any time. Health and history refresh when the command runs.

Windows stores data under `%LOCALAPPDATA%\EndpointMonitor\Dashboard`. macOS uses `~/Library/Application Support/EndpointMonitor/Dashboard`. A private folder outside Git can be selected with `--folder`. The snapshots directory contains the source JSON. Reports stay on disk until removed under your retention policy. Restrict access to the folder according to your work device policy.

To include another managed laptop, transfer its snapshot through your approved channel and run `py -3 local_dashboard.py --import device.json --open` (macOS: `python3`). Repeat imports of the same snapshot produce one history entry. The collector does not send data to GitHub. For regularly archived snapshots, schedule this command without `--open` under the workstation account that owns the dashboard. The existing background collector writes only its latest snapshot unless you arrange a periodic import.
