# Philip Ruttley

**IT operations · Cybersecurity · Automation**

I build tools for everyday IT work, from checking that website forms and phone lines work to monitoring domain reputation and automating routine tasks. I’m developing my cybersecurity and Microsoft 365 administration skills alongside these projects.

[GitHub profile](https://github.com/philr029)

## Endpoint Monitor for Windows and macOS

Collect sign-in or session records, restart evidence, uptime and disk space from laptops you manage. Combine local snapshots into a traffic-light fleet report with stale-device, log-coverage and input-idle statuses. Admin installers schedule protected background collection on both platforms.

[Read the setup guide](endpoint-monitor/) · [View the synthetic report source](endpoint-monitor/demo.html)

## Cybersecurity project — Sign-in Log Triage

I built an offline Python tool that flags repeated sign-in failures and a successful sign-in after a burst of failures from the same source. Each finding points to the original CSV rows so an analyst can review the evidence.

[Run the sample and read the methodology](sign-in-triage/) · [View example findings](sign-in-triage/sample-findings.json)

## Analyst Workbench

Open the HTML file in your browser to use nine local tools. Each has a built-in sample.

- **Indicator Extractor** finds and defangs URLs and IPv4 addresses and lists file hashes.
- **URL Inspector** shows the parsed hostname and flags details such as embedded user information or a non-default port.
- **File Fingerprint** calculates SHA-256 for files up to 32 MiB and compares the result with an optional reference. Requires browser Web Crypto.
- **Certificate Expiry Checker** reads the validity dates from a pasted PEM certificate.
- **Checksum List Verifier** checks local files against a SHA-256 manifest and reports missing, unexpected and mismatched files.
- **CSV Log Profiler** counts missing values, uneven rows and duplicate records.
- **Endpoint Snapshot Comparison** compares two local Endpoint Monitor JSON snapshots from one laptop and highlights changes in storage, OS, boot time and log visibility.
- **JSON Configuration Comparison** identifies added, removed and changed paths between configurations.
- **UTC Timestamp Converter** normalises timezone-aware ISO 8601 timestamps for incident review.

[Get the Analyst Workbench](analyst-workbench/index.html)

## Incident Toolkit

- **File Integrity Checker** compares SHA-256 snapshots to find added, removed and changed files.
- **Incident Timeline Builder** merges timestamped CSV logs in UTC and preserves source file and row references.

[Run both tools](incident-toolkit/)

## IT automation project — QA Testing Dashboard

Website forms, phone lines and domain records can each fail in different ways. I brought checks for all three into one toolkit so the results can be reviewed together.

- **Website QA** uses Playwright to exercise forms and check elements such as pop-ups and live chat. A submission guard controls whether tests submit forms.
- **Phone and domain checks** use Twilio for call testing and an external domain health API with a DNS fallback.
- **Reporting** includes a dashboard, sample spreadsheet uploads, and HTML and JSON reports.

[Project and setup](https://github.com/philr029/site-test-phone-test-and-domain-checks) · [Dashboard source](https://github.com/philr029/site-test-phone-test-and-domain-checks/blob/main/docs/index.html)

## Selected projects

| Project | What it does |
| --- | --- |
| [Domain & IP Reputation Monitor](https://github.com/philr029/Domain-test-engine-) | Schedules reputation checks across multiple providers, keeps run history, and generates an Excel report showing new listings and clearances. |
| [Phone Test Engine](https://github.com/philr029/Phone-test-engine-) | Uses Node.js, Express and Twilio callbacks to record outcomes such as voicemail, busy and no answer. Includes CSV export and a local simulation mode. |
| [Automation Agents](https://github.com/philr029/Automation-Agents) | Uses Python to organise files, extract structured data and summarise repositories. Dry runs let users review proposed changes before applying them. |

## What I’m learning

I practise cybersecurity through TryHackMe and build Microsoft 365 administration skills through MS-102 study and hands-on work. I also use [small Python projects](https://github.com/philr029/Python---Learning) to practise writing command-line tools.

### Endpoint inventory and change reporting

Compare enrolled laptops with their latest check-ins and review changes in operating systems, disk space and log coverage. [Setup and usage](endpoint-monitor/#endpoint-inventory-and-changes)
