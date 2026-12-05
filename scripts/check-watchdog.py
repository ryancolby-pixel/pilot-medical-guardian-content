#!/usr/bin/env python3
"""Has each scheduled safeguard actually run recently?

WHY. On 2026-07-11 an automated drift check was built at Ryan's request. It did not run
once for 27 days: it sat on a branch where a cron trigger cannot fire, its activation was
gated behind an App Review that never happened, and its YAML would not parse. None of
that was visible, because a workflow that never runs produces nothing to look at. It
looked like insurance and was not.

So this asks the question nobody was asking: for every workflow in this repo that has a
schedule, when did it last actually execute? A scheduled job that has been silent for
well past its own interval has stopped working, whatever its file says.

It reads the workflow files for their cron intervals rather than hardcoding a list, so a
new scheduled check is covered the day it is added and nobody has to remember.

USAGE
    python3 scripts/check-watchdog.py          # exit 1 if a scheduled workflow has gone quiet
"""

import datetime
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"

# A scheduled job is considered silent once this much of its own interval has passed with
# no run. Generous on purpose: GitHub delays scheduled runs under load, sometimes by
# hours, and a watchdog that fires on ordinary lateness is noise, which is the exact
# failure this whole exercise was about.
GRACE_MULTIPLIER = 2.5


def cron_interval_days(expr: str) -> float | None:
    """Rough interval for the cron forms this repo uses. None if not recognised."""
    fields = expr.split()
    if len(fields) != 5:
        return None
    _, _, dom, _, dow = fields
    if dow != "*":          # weekly, e.g. "0 15 * * 1"
        return 7.0
    if dom == "*":          # daily, e.g. "0 13 * * *"
        return 1.0
    return None


# This file's own workflow is excluded. It cannot meaningfully watch itself: on its very
# first run it would report itself as never having run, and if it ever stopped it would
# not be around to say so. That blind spot is real and unavoidable, so it is named here
# rather than papered over. Its own last-run time is visible on the Actions tab.
SELF = "watchdog.yml"


def scheduled_workflows() -> dict[str, float]:
    """{workflow filename: expected interval in days} for everything with a schedule."""
    found = {}
    for path in sorted(WORKFLOWS.glob("*.yml")):
        if path.name == SELF:
            continue
        text = path.read_text()
        crons = re.findall(r'cron:\s*"([^"]+)"', text)
        intervals = [d for d in (cron_interval_days(c) for c in crons) if d]
        if intervals:
            found[path.name] = min(intervals)
    return found


def last_run(workflow_file: str) -> datetime.datetime | None:
    """When did this workflow last run ON ITS SCHEDULE?

    🚨 `--event schedule` IS LOAD-BEARING (added 2026-08-17). Without it this asked
    "when did this workflow last run by ANY means", which a push or a manual
    workflow_dispatch satisfies just as well as a cron firing. The question this whole
    script exists to answer is whether a SCHEDULE has quietly stopped, and a workflow
    being run by hand every few days would have masked a dead cron indefinitely.

    check-med-claims.yml is the live illustration: 18 runs, 17 of them push-triggered.
    Its cron could have been broken for a month and this check would have reported it
    healthy every single Monday, on the strength of push runs alone.

    That is precisely the blind spot the watchdog was written to remove, sitting inside
    the watchdog. A returned None (no scheduled run ever) is the correct, loud answer for
    a workflow whose cron has never fired - which is the 27-day failure in the header.
    """
    r = subprocess.run(
        ["gh", "run", "list", "--workflow", workflow_file, "--event", "schedule",
         "--limit", "1", "--json", "createdAt", "--jq", ".[0].createdAt"],
        cwd=ROOT, capture_output=True, text=True,
    )
    stamp = r.stdout.strip()
    sched = (datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
             if r.returncode == 0 and stamp else None)
    timer = last_timer_run(workflow_file)
    if sched and timer:
        return max(sched, timer)
    return sched or timer


# 2026-12-05: the Cloudflare timer (docs repo cron-timer/) starts these on the clock, as a workflow_dispatch whose run
# name says "(timer)", because GitHub's own schedule fired site-up on time only twice in a day. A timer run answers the
# same question as a cron firing (did it run on a clock, without anyone?), so it counts. A plain run by hand still
# does not (see last_run). Keep the name in step with the workflow's run-name line and cron-timer/worker.js.
TIMER_RUNS = {"site-up.yml": "Site is up (timer)"}


def last_timer_run(workflow_file: str) -> datetime.datetime | None:
    title = TIMER_RUNS.get(workflow_file)
    if not title:
        return None
    r = subprocess.run(
        ["gh", "run", "list", "--workflow", workflow_file, "--event", "workflow_dispatch",
         "--limit", "50", "--json", "createdAt,displayTitle"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if r.returncode != 0:
        return None
    try:
        runs = json.loads(r.stdout or "[]")
    except ValueError:
        return None
    stamps = [x["createdAt"] for x in runs if x.get("displayTitle") == title and x.get("createdAt")]
    return datetime.datetime.fromisoformat(max(stamps).replace("Z", "+00:00")) if stamps else None


def registered_at(workflow_file: str) -> datetime.datetime | None:
    """When GitHub first saw this workflow file (the Actions API's `created_at`).

    Added 2026-10-13 after a false alarm: check-faa-additions.yml landed on 10/5 and the
    10/12 watchdog run reported it as "never run" 40 minutes before its first Monday cron
    fired (GitHub ran both about 7 hours late). A workflow younger than its own allowance
    has not had a chance to miss a run yet, so "never run" is not evidence of anything.
    None (lookup failed) keeps the loud answer.
    """
    r = subprocess.run(
        ["gh", "api", f"repos/{{owner}}/{{repo}}/actions/workflows/{workflow_file}",
         "--jq", ".created_at"],
        cwd=ROOT, capture_output=True, text=True,
    )
    stamp = r.stdout.strip()
    if r.returncode != 0 or not stamp:
        return None
    return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def schedule_added_at(workflow_file: str) -> datetime.datetime | None:
    """When the workflow's current cron line(s) landed in git (the commit date).

    Added 2026-12-01 after a false alarm: pages.yml is months old (so `registered_at`
    is old) but its weekly cron was only added on 11/30. The Monday watchdog ran 14.5
    hours late, before that cron's first chance to fire, and reported "never run". A
    schedule is no older than the commit that added it, so its allowance starts there.

    For each cron in the file, the newest commit that changed that line is the one that
    added the current copy (it is present now). The OLDEST of those across the file's
    crons is used: the workflow has had a schedule at least since then.

    Returns None in a shallow clone (a one-commit history makes every line look added
    today, which would hide a dead cron) or when git finds nothing. None keeps the loud
    answer, so watchdog.yml checks out with fetch-depth 0.
    """
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"],
                             cwd=ROOT, capture_output=True, text=True)
    if shallow.returncode != 0 or shallow.stdout.strip() != "false":
        return None
    rel = f".github/workflows/{workflow_file}"
    crons = re.findall(r'cron:\s*"([^"]+)"', (WORKFLOWS / workflow_file).read_text())
    dates = []
    for c in crons:
        r = subprocess.run(["git", "log", "-1", "--format=%cI", f'-Scron: "{c}"', "--", rel],
                           cwd=ROOT, capture_output=True, text=True)
        stamp = r.stdout.strip()
        if r.returncode == 0 and stamp:
            dates.append(datetime.datetime.fromisoformat(stamp))
    return min(dates) if dates else None


def main() -> int:
    now = datetime.datetime.now(datetime.timezone.utc)
    workflows = scheduled_workflows()
    if not workflows:
        print("No scheduled workflows found. Nothing to watch.")
        return 0

    silent = []
    print(f"checking {len(workflows)} scheduled workflow(s)\n")
    for name, interval in sorted(workflows.items()):
        when = last_run(name)
        allowed = interval * GRACE_MULTIPLIER
        if when is None:
            stamps = [t for t in (registered_at(name), schedule_added_at(name)) if t]
            born = max(stamps) if stamps else None
            if born is not None and (now - born).total_seconds() / 86400 <= allowed:
                age = (now - born).total_seconds() / 86400
                print(f"  NEW         {name}  added {age:.1f}d ago, no scheduled run yet "
                      f"(every {interval:g}d)")
                continue
            silent.append(f"- `{name}`: **has never run**, and it is scheduled every "
                          f"{interval:g} day(s)")
            print(f"  NEVER RUN   {name}  (every {interval:g}d)")
            continue
        age = (now - when).total_seconds() / 86400
        if age > allowed:
            silent.append(f"- `{name}`: last ran **{age:.1f} days ago**, but it is "
                          f"scheduled every {interval:g} day(s)")
            print(f"  SILENT      {name}  last run {age:.1f}d ago (every {interval:g}d)")
        else:
            print(f"  ok          {name}  last run {age:.1f}d ago (every {interval:g}d)")

    print()
    if not silent:
        print("Every scheduled safeguard has run recently.")
        return 0

    report = [
        "A scheduled check has stopped running.",
        "",
        "This matters more than it looks. A workflow that never runs produces no output, "
        "so nothing about it looks wrong. In July 2026 a drift check sat dead for 27 days "
        "for three separate reasons and appeared to be working the entire time.",
        "",
        *silent,
        "",
        "**Check, in this order:** is the workflow file on the repository's DEFAULT branch "
        "(scheduled runs fire from nowhere else)? Does its YAML parse? Has GitHub disabled "
        "it for inactivity, which it does to scheduled workflows in repos with no pushes "
        "for 60 days?",
    ]
    (ROOT / "watchdog-report.md").write_text("\n".join(report) + "\n")
    print("\n".join(silent))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
