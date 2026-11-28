#!/usr/bin/env python3
"""Offline file integrity and incident timeline tools."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys


def snapshot(root):
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"expected a directory: {root}")
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        files[path.relative_to(root).as_posix()] = digest.hexdigest()
    return files


def compare(before, after):
    return {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": sorted(path for path in before.keys() & after.keys() if before[path] != after[path]),
    }


def merge_events(paths):
    events = []
    for source, path in enumerate(paths):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not {"timestamp", "event"}.issubset(reader.fieldnames or []):
                raise ValueError(f"{path}: CSV must contain timestamp and event columns")
            for row in reader:
                try:
                    value = row["timestamp"]
                    stamp = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
                    event = row["event"]
                    if stamp.tzinfo is None or not event or not event.strip():
                        raise ValueError("expected a timezone-aware timestamp and a nonempty event")
                    stamp = stamp.astimezone(timezone.utc)
                except (ValueError, OverflowError) as error:
                    raise ValueError(f"{path}:{reader.line_num}: {error}") from error
                events.append((stamp, source, reader.line_num, str(path), event))
    return sorted(events, key=lambda item: item[:3])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("snapshot", help="write a SHA-256 manifest to stdout")
    capture.add_argument("directory", type=Path)
    diff = commands.add_parser("compare", help="compare two saved manifests")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    timeline = commands.add_parser("timeline", help="merge CSV event logs in UTC")
    timeline.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            print(json.dumps(snapshot(args.directory), indent=2))
        elif args.command == "compare":
            before = json.loads(args.before.read_text(encoding="utf-8"))
            after = json.loads(args.after.read_text(encoding="utf-8"))
            if not all(isinstance(manifest, dict) and all(
                isinstance(value, str) and len(value) == 64
                and all(character in "0123456789abcdef" for character in value)
                for value in manifest.values()
            ) for manifest in (before, after)):
                raise ValueError("expected path-to-SHA-256 manifests")
            print(json.dumps(compare(before, after), indent=2))
        else:
            events = merge_events(args.inputs)
            writer = csv.writer(sys.stdout, lineterminator="\n")
            writer.writerow(["timestamp_utc", "source_file", "source_line", "event"])
            for stamp, _, line, path, event in events:
                writer.writerow([stamp.isoformat(), path, line, event])
    except (OSError, ValueError, csv.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
