# Incident Toolkit

Two offline defensive tools. Run with Python 3.9 or newer. No packages or API keys are required.

## File integrity checker

Take a SHA-256 snapshot of a folder, then compare it with a later snapshot to report added, removed and content-changed files.

```sh
python3 toolkit.py snapshot ./evidence > baseline.json
python3 toolkit.py snapshot ./evidence > later.json
python3 toolkit.py compare baseline.json later.json
```

Save manifests outside the scanned directory. The snapshot covers regular files and skips symlinks. Keep the trusted baseline protected and snapshot a stable directory. File hashes cover contents and do not capture ownership, permissions or timestamps.

## Incident timeline builder

Give each input CSV the columns `timestamp` and `event`. Use ISO 8601 timestamps with explicit UTC offsets. For example, save the two blocks as `identity.csv` and `endpoint.csv`.

```csv
timestamp,event
2026-01-01T10:02:00+01:00,Sign-in reviewed
```

```csv
timestamp,event
2026-01-01T09:01:00Z,Endpoint alert recorded
```

```sh
python3 toolkit.py timeline identity.csv endpoint.csv > timeline.csv
```

The endpoint event appears first at 09:01 UTC and the identity event follows at 09:02 UTC. Every row includes the source file and line. Review raw exports with a CSV or text viewer. If importing real logs into a spreadsheet, import all fields as text so log values are treated as data.
