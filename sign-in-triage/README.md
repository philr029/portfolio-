# Sign-in Log Triage

An offline Python tool for reviewing exported sign-in events. It reports repeated failed sign-ins and successful sign-ins that follow them for the same account and source IP.

## Run with sample data

Requires Python 3.9 or later. Run from this directory.

```sh
python3 triage.py sample.csv
```

The bundled synthetic CSV contains seven events. It produces a repeated-failures finding at 09:04 UTC and a success-after-failures finding at 09:05 UTC. The JSON includes CSV line numbers so an analyst can review the original evidence.

## Review an export

Prepare a CSV with `timestamp`, `account`, `source_ip`, and `outcome`. Use ISO 8601 timestamps with an offset, valid IPv4 or IPv6 addresses, and outcomes of `success` or `failure`.

```sh
python3 triage.py signins.csv --threshold 5 --window-minutes 10 > findings.json
```

Events are sorted by time. For each account and IP pair, the tool reports when the failure count reaches the threshold in the rolling window. It then reports a subsequent success if enough failures are still in the window and clears that pair's failure history after a success.

Treat findings as leads. Check whether the user recognises the sign-in, review the authentication and MFA details in the source system, and examine the surrounding events. Shared IPs, legitimate retries, and missing log events can affect interpretation. The same-account, same-IP rule can miss activity spread across multiple accounts or addresses.

Keep real exports and findings in your approved location. The public sample uses reserved examples and test addresses.
