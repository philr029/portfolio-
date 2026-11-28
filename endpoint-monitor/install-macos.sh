#!/bin/bash
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
if [[ $(/usr/bin/id -u) != 0 ]]; then
  echo 'Run as an administrator using sudo.' >&2
  exit 1
fi
label=org.portfolio.endpoint-monitor
folder=/Library/PortfolioEndpointMonitor
plist="/Library/LaunchDaemons/$label.plist"
if [[ ${1:-} == --uninstall ]]; then
  if /bin/launchctl print "system/$label" >/dev/null 2>&1; then
    /bin/launchctl bootout "system/$label"
  fi
  /bin/rm -f "$plist"
  echo "Background collection stopped. Files and the last snapshot remain in $folder."
  exit 0
fi
device=${1:-$(/bin/hostname -s)}
interval=${2:-15}
if [[ ! $device =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$ ||
      ! $interval =~ ^([5-9]|[1-5][0-9]|60)$ ]]; then
  echo 'Supply an optional device ID (letters, numbers, dots, underscores or hyphens) and interval (5–60 minutes).' >&2
  exit 1
fi
python=/usr/bin/python3
if ! "$python" -I -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)'; then
  echo 'Apple-provided Python 3.9+ is required. Install approved Apple developer tools first.' >&2
  exit 1
fi
if [[ -L $folder ]]; then
  echo 'The installation directory must not be a symlink.' >&2
  exit 1
fi
if [[ -e $folder ]]; then
  if [[ ! -d $folder || $(/usr/bin/stat -f '%u:%Lp' "$folder") != 0:700 ]]; then
    echo 'The existing installation directory must be owned by root with mode 700.' >&2
    exit 1
  fi
else
  /usr/bin/install -d -o root -g wheel -m 700 "$folder"
fi
for target in "$folder/monitor.py" "$folder/snapshot.json" "$folder/collector.stderr" "$plist"; do
  if [[ -L $target || ( -e $target && ! -f $target ) ]]; then
    echo "Unexpected installation target: $target" >&2
    exit 1
  fi
done
if /bin/launchctl print "system/$label" >/dev/null 2>&1; then
  /bin/launchctl bootout "system/$label"
fi
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
staged=$(/usr/bin/mktemp "$folder/.install.XXXXXX")
plist_temp=$(/usr/bin/mktemp "/Library/LaunchDaemons/.$label.XXXXXX")
trap '/bin/rm -f "$staged" "$plist_temp"' EXIT
/usr/bin/install -o root -g wheel -m 600 "$source_dir/monitor.py" "$staged"
/bin/mv -f "$staged" "$folder/monitor.py"
cat > "$plist_temp" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$label</string>
<key>ProgramArguments</key><array>
<string>$python</string><string>-I</string><string>$folder/monitor.py</string>
<string>collect</string><string>--device</string><string>$device</string>
<string>--out</string><string>$folder/snapshot.json</string>
</array>
<key>WorkingDirectory</key><string>$folder</string>
<key>RunAtLoad</key><true/>
<key>StartInterval</key><integer>$((interval * 60))</integer>
<key>StandardErrorPath</key><string>$folder/collector.stderr</string>
</dict></plist>
PLIST
/usr/bin/plutil -lint "$plist_temp"
/usr/sbin/chown root:wheel "$plist_temp"
/bin/chmod 644 "$plist_temp"
/bin/mv -f "$plist_temp" "$plist"
/bin/launchctl bootstrap system "$plist"
echo "Collection started. Latest snapshot: $folder/snapshot.json"
