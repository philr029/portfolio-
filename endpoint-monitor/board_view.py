"""A single-device executive view of the endpoint collector's evidence."""
from collections import Counter, defaultdict
from datetime import timedelta
from html import escape
from monitor import health, utc


def board_view(report, watch=False):
    captured = utc(report["collected_utc"])
    colour, status = health(report, captured, captured, 1)
    disk = report["free_disk_percent"]
    events = report["events"]
    sources = report["sources"]
    missing = [name for name, info in sources.items() if info["status"] == "unavailable"]
    capped = [name for name, info in sources.items() if info.get("limit_reached")]
    headline = {
        "Collection needs review": "Monitoring coverage needs review.",
        "Disk critically low": "Storage needs immediate attention.",
        "Low disk space": "Storage is running low.",
        "Current": "Monitored checks are within threshold.",
    }[status]
    actions = []
    if disk < 20:
        actions.append("Review disk usage and reclaim space. Confirm the next snapshot shows at least 20% free.")
    for name in missing:
        actions.append(f"Check access to {name} under the installed collector account and verify that the next snapshot contains a reading.")
    if capped:
        actions.append("Review the event cap for " + ", ".join(capped) + " to determine whether relevant records were omitted.")
    items = "".join("<li>" + escape(item) + "</li>" for item in actions)
    if not items:
        items = "<li>Continue routine collection and review the next scheduled snapshot.</li>"
    coverage = "".join(
        f"<li><b>{escape(name)}</b><span>{escape(info['status'].capitalize())}"
        + (" · cap reached" if info.get("limit_reached") else "") + "</span></li>"
        for name, info in sources.items())
    explanations = {
        "Console session recorded": "A local graphical login session was recorded on this Mac.",
        "Terminal session recorded": "A terminal login session was recorded. The record contains no command history.",
        "Restart recorded": "The Mac started up after a restart or after being powered off.",
        "Shutdown recorded": "The system recorded a shutdown. Retained boot and shutdown counts can differ.",
    }
    groups = defaultdict(list)
    for event in events:
        groups[event["activity"]].append(event)
    sections = []
    for name, group in sorted(groups.items(), key=lambda item: -len(item[1])):
        rows = []
        for event in group:
            when = event.get("timestamp_utc") or event.get("local_time_label") or "Time unavailable"
            rows.append(f"<li><b>{escape(when)}</b><span>{escape(event['source'])}</span></li>")
        latest = group[0].get("timestamp_utc") or group[0].get("local_time_label") or "Unavailable"
        explanation = explanations.get(name, "The operating system recorded this event type.")
        title = "Restart / power-on" if name == "Restart recorded" else name
        sections.append(f"<details><summary>{escape(title)} · {len(group)} of {len(events)}"
                        f"<small>Latest recorded · {escape(latest)}</small></summary>"
                        f"<p>{escape(explanation)}</p><ul>{''.join(rows)}</ul></details>")
    breakdown = "".join(sections) or "<p>No activity records were available at capture.</p>"
    time_note = ("macOS shows device-local times and omits the year and UTC offset."
                 if any(event.get("local_time_label") for event in events) else "Windows times are shown in UTC.")
    labels = {"Restart recorded": "Restart / power-on", "Shutdown recorded": "Shutdown",
              "Console session recorded": "Console login", "Terminal session recorded": "Terminal login"}
    timeline_rows = []
    latest_times = {}
    for event in events:
        label = labels.get(event["activity"], event["activity"])
        timestamp = event.get("local_time_label") or event.get("timestamp_utc") or "Unavailable"
        latest_times.setdefault(label, timestamp)
        timeline_rows.append(f"<tr><td>{escape(timestamp)}</td><td>{escape(label)}</td></tr>")
    timeline = "".join(timeline_rows) or '<tr><td colspan="2">No retained activity</td></tr>'
    latest_summary = "".join(f"<li><b>{escape(label)}</b><span>{escape(stamp)}</span></li>"
                             for label, stamp in latest_times.items())
    daily = Counter()
    for event in reversed(events):
        if event["activity"] == "Restart recorded":
            day, _, _ = event["local_time_label"].rpartition(" ")
            daily[" ".join(day.split())] += 1
        elif event["activity"] == "Boot following unclean shutdown":
            daily[event["timestamp_utc"][:10]] += 1
    local_day = captured.astimezone().date()
    recent_days = {}
    for age in range(30):
        day = local_day - timedelta(days=age)
        recent_days[f"{day:%a %b} {day.day}"] = age
        recent_days[(captured.date() - timedelta(days=age)).isoformat()] = age
    peak = max(daily.values(), default=1)
    bars = "".join(
        f'<li class="chart-row" data-age="{recent_days.get(day, -1)}" data-count="{count}">'
        f'<span>{escape(day)}</span><span class="track" aria-hidden="true">'
        f'<i style="width:{count / peak:.1%}"></i></span><b>{count}</b></li>'
        for day, count in reversed(daily.items()))
    chart_note = ("Dates with a recorded Mac startup, in device-local time. Each bar counts restarts and power-ons together."
                  if any(e.get("source") == "macOS last" for e in events)
                  else "Dates with a recorded startup after an unclean shutdown, in UTC."
                  if report.get("windows_lookback_hours") else "Dates with retained startup records.")
    chart_script = """<script>
const chart = document.getElementById('startup-chart');
const rows = Array.from(chart.querySelectorAll('[data-count]'));
const buttons = chart.querySelectorAll('button[data-days]');
function showRange(days) {
  const visible = rows.filter(row => {
    const age = Number(row.dataset.age);
    row.hidden = days > 0 && (age < 0 || age >= days);
    return !row.hidden;
  });
  const counts = visible.map(row => Number(row.dataset.count));
  const total = counts.reduce((sum, count) => sum + count, 0);
  const peak = counts.reduce((largest, count) => Math.max(largest, count), 0);
  const top = visible.filter(row => Number(row.dataset.count) === peak);
  const peakLabel = top.length === 1 ? top[0].firstElementChild.textContent : top.length + ' tied days';
  chart.querySelector('output').textContent = visible.length
    ? total + ' recorded · ' + visible.length + ' active day' + (visible.length === 1 ? '' : 's')
      + ' · Peak ' + peak + ' (' + peakLabel + ')'
    : 'No retained startups in this range.';
  buttons.forEach(button => button.setAttribute('aria-pressed', String(Number(button.dataset.days) === days)));
}
buttons.forEach(button => button.addEventListener('click', () => showRange(Number(button.dataset.days))));
showRange(0);
</script>"""
    storage_note = "Below the 10% critical threshold" if disk < 10 else (
        "Below the 20% review threshold" if disk < 20 else "Above the 20% review threshold" if disk > 20 else "At the 20% review threshold")
    stamp = captured.strftime("%d %b %Y · %H:%M UTC")
    refresh = '<meta http-equiv="refresh" content="60">' if watch else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">{refresh}
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Endpoint oversight | Board dashboard</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f4f3ee;color:#192f31;font:16px/1.5 system-ui}}
main{{max-width:1100px;margin:auto;padding:36px clamp(18px,5vw,55px)}}header,footer,.pair,li{{display:flex;justify-content:space-between;gap:18px}}
header,footer{{align-items:center;flex-wrap:wrap;font-size:.85rem}}header{{padding-bottom:18px;border-bottom:1px solid #a8b4ad}}
h1,h2,p{{margin:0}}h1{{font:normal clamp(2.3rem,5.5vw,4.7rem)/1.03 Georgia,serif;letter-spacing:-.045em;max-width:17ch;margin:16px 0}}
h2{{font-size:1.15rem}}.hero{{margin:28px 0 18px;background:#173739;color:white;padding:clamp(24px,5vw,50px);border-radius:18px}}
.hero p{{color:#e1ebe7}}.badge{{display:inline-block;color:#122b28;padding:4px 12px;border-radius:20px;font-weight:700}}
.amber{{background:#ffda94}}.green{{background:#b5efcd}}.red{{background:#ffb8ac}}
.metrics{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}article,aside,details{{background:#fff;border:1px solid #d7ded6;border-radius:14px;padding:22px}}
article strong{{display:block;font:normal 2.7rem Georgia,serif}}article small{{color:#536763}}
aside{{margin:14px 0 20px;border-left:4px solid #547b70}}ol{{padding-left:20px;margin:8px 0 0}}ol li{{display:list-item}}
.pair>*{{flex:1}}ul{{list-style:none;padding:0;margin:12px 0 0}}ul li{{padding:8px 0;border-top:1px solid #dde3df}}ul b{{font-weight:500}}
.activity{{margin:22px 0}}.activity>p{{margin:6px 0 12px}}.activity details{{margin:6px 0;padding:14px 20px}}.activity small{{display:block;font-weight:400;color:#455e56}}.activity details p{{margin-top:10px}}summary{{cursor:pointer;font-weight:650}}footer{{margin-top:22px;color:#52615d}}
@media(max-width:650px){{.metrics{{grid-template-columns:1fr}}.pair{{display:grid}}main{{padding-top:20px}}}}
table{{border-collapse:collapse;width:100%;background:white}}th,td{{text-align:left;padding:8px 14px;border-bottom:1px solid #d7ded6}}th{{background:#e5ebe5}}
@media print{{body{{background:white}}main{{padding:0}}.hero{{background:white;color:#172f31;border:1px solid #999}}.hero p{{color:#172f31}}article,aside{{break-inside:avoid}}}}
.chart-row{{display:grid;grid-template-columns:minmax(7em,auto) 1fr 2em;align-items:center;gap:12px}}.track{{border-radius:4px;background:#edf1ef;height:12px}}.track i{{display:block;background:#28766d;border-radius:4px;height:100%}}
.chart-row[hidden]{{display:none}}.ranges{{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0}}.ranges button{{background:white;color:#173739;border:1px solid #9ba9a4;border-radius:24px;padding:8px 16px;cursor:pointer;font:inherit}}.ranges button[aria-pressed=true]{{background:#173739;color:white}}output{{font-weight:650}}
</style><main><header><b>Endpoint oversight</b><span>Single-laptop board dashboard · {stamp}</span></header>
<section class="hero"><span class="badge {colour}">{colour.capitalize()} at capture</span><h1>{headline}</h1>
<p>Scope covers device availability, storage and the visibility of retained activity records.</p></section>
<div class="metrics"><article><h2>Free disk space</h2><strong>{disk:.1f}%</strong><small>{storage_note}</small></article>
<article><h2>Unavailable sources</h2><strong>{len(missing)} / {len(sources)}</strong><small>Collection sources checked</small></article>
<article><h2>Retained activity</h2><strong>{len(events)}</strong><small>Records visible in this snapshot</small></article></div>
<aside><h2>Management action</h2><ol>{items}</ol></aside>
<section class="activity"><h2>Latest recorded times</h2><ul>{latest_summary}</ul></section>
<section class="activity" id="startup-chart"><h2>Restarts and power-ons by day</h2><p>{chart_note}</p>
<div class="ranges" role="group" aria-label="Time range ending at snapshot date"><button data-days="7">7 days</button><button data-days="30">30 days</button><button data-days="0" aria-pressed="true">All retained</button></div>
<output aria-live="polite">{sum(daily.values())} recorded</output><ul>{bars}</ul>
<small>Ranges end on the capture date. Mac history supplies weekday, month and day. Bars use the same scale in every range.</small></section>{chart_script}
<section class="activity"><h2>Login and power timeline</h2><p>Newest first. {time_note} Events in the same minute may share a timestamp.</p>
<table><thead><tr><th scope="col">Recorded time</th><th scope="col">Event</th></tr></thead><tbody>{timeline}</tbody></table></section>
<section class="activity"><h2>Activity breakdown</h2><p>Counts cover the retained records in this snapshot. {time_note} Expand a category to review its entries.</p>{breakdown}</section>
<details><summary>Collection coverage</summary><ul>{coverage}</ul></details>
<footer><span>Private · One managed laptop</span><span>Assessment as of collection time</span></footer></main></html>"""
