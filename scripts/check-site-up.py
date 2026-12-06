#!/usr/bin/env python3
"""Hourly check that the website and the content manifest answer.

WHY (Ryan 2026-12-04, the "free watching pieces"): if pilotmedicalguardian.com or v1/manifest.json
stops answering, nothing told Ryan until a pilot did. This asks both, and says so only when one
is really down.

What counts as up:
  home      https://pilotmedicalguardian.com/              HTTP 200 and the page contains "Pilot Medical Guardian"
  manifest  https://pilotmedicalguardian.com/v1/manifest.json  HTTP 200, valid JSON, a contentVersion and a non-empty files list
Every fetch carries a cache-busting query so a CDN copy cannot hide an outage.

What counts as DOWN: a target that fails 3 tries about 90 seconds apart inside this one run.
One blip is not a finding (Ryan's rule: a gate never tunes itself in his inbox).

Before calling it down, a control fetch to a site we do not run checks the runner's own network.
If that fails too, this run could not tell (exit 2), which is a broken instrument, never a finding.
The control is deliberately NOT GitHub: the site is served by GitHub Pages, so a GitHub outage
takes the site down too, and a GitHub control would call that outage "could not tell".

Exit 0: both up. Exit 1: down; the finding is written to site-down-report.md for
scripts/file-finding.sh. Exit 2: the instrument could not tell.

LOGS ARE PUBLIC (this repo is public): print URLs, status codes and short reasons only. Never a page body.

QUIET=1 (env): on a finding print "would file: ..." and nothing else changes; the workflow skips filing.

Env overrides, for testing only (the workflow sets none of them):
  SITE_UP_HOME_URL  SITE_UP_MANIFEST_URL  SITE_UP_CONTROL_URL  SITE_UP_ATTEMPTS  SITE_UP_WAIT_SECONDS

usage:
  check-site-up.py
  check-site-up.py --selftest
"""
import datetime
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HOME_URL = os.environ.get("SITE_UP_HOME_URL") or "https://pilotmedicalguardian.com/"
MANIFEST_URL = os.environ.get("SITE_UP_MANIFEST_URL") or "https://pilotmedicalguardian.com/v1/manifest.json"
# Google's plain connectivity check (answers 204, no body). Any HTTP answer at all proves the runner's network works.
CONTROL_URL = os.environ.get("SITE_UP_CONTROL_URL") or "https://www.google.com/generate_204"
ATTEMPTS = int(os.environ.get("SITE_UP_ATTEMPTS") or 3)
WAIT_SECONDS = int(os.environ.get("SITE_UP_WAIT_SECONDS") or 90)

HOME_TEXT = b"Pilot Medical Guardian"
TIMEOUT = 20
MAX_BYTES = 2_000_000
UA = "pmg-ops-check/1.0 (+https://pilotmedicalguardian.com)"
REPORT = "site-down-report.md"

# Keep these three in step with the "File the finding" step in .github/workflows/site-up.yml.
LABEL = "site-down"
# "or the content manifest": a manifest-only outage (the app cannot fetch content) must not read as
# "the website is down" when Ryan opens the site on his phone and it loads fine.
TITLE = "The website or the content manifest is down"
SUBJECT = "PMG: the website or the content manifest is down"


def bust(url, stamp):
    """The URL with a cache-busting query added (keeps any query it already has)."""
    sep = "&" if urllib.parse.urlsplit(url).query else "?"
    return f"{url}{sep}cb={stamp}"


def fetch(url):
    """(status, body) for any HTTP answer, or (None, short reason) when nothing answered."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read(MAX_BYTES)
    except urllib.error.HTTPError as e:
        return e.code, b""
    except TimeoutError:
        return None, "timed out"
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            return None, "timed out"
        if isinstance(e.reason, ssl.SSLError):
            return None, "certificate or TLS error"   # an expired certificate is DOWN for every pilot
        return None, "no connection"
    except Exception as e:  # noqa: BLE001  a broken socket must read as "not up", never crash the check
        return None, f"no answer ({type(e).__name__})"


# ----------------------------------------------------------------------------------- judgments
# Each returns None when the target is up, else a short reason that is safe for a public log.

def judge_home(status, body):
    if status != 200:
        return f"HTTP {status}"
    if HOME_TEXT not in body:
        return 'HTTP 200 but the page is missing "Pilot Medical Guardian"'
    return None


def judge_manifest(status, body):
    if status != 200:
        return f"HTTP {status}"
    try:
        data = json.loads(body)
    except ValueError:
        return "HTTP 200 but not valid JSON"
    if not isinstance(data, dict):
        return "HTTP 200 but not a JSON object"
    if not data.get("contentVersion"):
        return "HTTP 200 but no contentVersion"
    files = data.get("files")
    if not isinstance(files, (list, dict)) or not files:
        return "HTTP 200 but no files list"
    return None


# ----------------------------------------------------------------------------------- the run
def run(targets, fetcher=fetch, sleeper=time.sleep, attempts=ATTEMPTS, wait=WAIT_SECONDS,
        control_url=CONTROL_URL, now=None):
    """targets: [(url, judge)]. Returns the exit code and writes REPORT on a finding."""
    if os.path.exists(REPORT):
        os.remove(REPORT)   # a stale report from an earlier run must never be filed as this run's finding
    tries = {url: [] for url, _ in targets}
    pending = list(targets)
    for attempt in range(1, attempts + 1):
        stamp = int(time.time() * 1000)
        still = []
        for url, judge in pending:
            status, body = fetcher(bust(url, stamp))
            reason = body if status is None else judge(status, body)
            if reason is None:
                print(f"  up      {url}  HTTP {status}  (try {attempt})")
            else:
                print(f"  failed  {url}  {reason}  (try {attempt} of {attempts})")
                tries[url].append(reason)
                still.append((url, judge))
        pending = still
        if not pending:
            break
        if attempt < attempts:
            print(f"  waiting {wait} s before trying again")
            sleeper(wait)

    if not pending:
        print("\nBoth answered. Site is up.")
        return 0

    status, _ = fetcher(bust(control_url, int(time.time() * 1000)))
    if status is None:
        print(f"\n  control {control_url}  no answer")
        print("Could not tell: the runner's own network failed the control fetch too. Not a finding.")
        return 2
    print(f"\n  control {control_url}  HTTP {status} (the runner's network works)")

    down = {url for url, _ in pending}
    when = (now or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%dT%H:%MZ")
    run_url = ""
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/"
                   f"{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ['GITHUB_RUN_ID']}")
    # The FINDINGS part (everything before the first "## ") is the fingerprint file-finding.sh keys on.
    # It is the same words for every outage on purpose, so the hourly runs during ONE outage stay quiet
    # (one email), and the issue closes when the site is back. Which target failed goes below the heading.
    # The email is plain text read on a phone: one short sentence per line, no long wrapped lines.
    lines = [
        "The website or the content manifest the app reads is not answering.",
        "It failed 3 tries in a row, about 90 seconds apart.",
        "What failed (below) says which one.",
        "",
        "What to do:",
        "1. Open https://pilotmedicalguardian.com on your phone.",
        "2. If it does not load, check https://www.githubstatus.com",
        "   (the site runs on GitHub Pages).",
        "",
        "This issue closes itself when an hourly check finds both up again.",
        "",
        "## What failed",
        "",
    ]
    for url, _ in targets:
        got = ", ".join(tries[url]) if url in down else "up"
        lines.append(f"- {url}: {got}")
    lines += ["", f"Checked {when} (UTC)." + (f" Run: {run_url}" if run_url else ""), ""]
    # site-up.yml REOPEN_WITHIN_HOURS (file-finding.sh): a second drop soon after this one sends no email, so
    # the email says so. Below the first "## ", so it never changes the fingerprint.
    hours = os.environ.get("REOPEN_WITHIN_HOURS", "")
    if hours.isdigit() and int(hours) > 0:
        lines += [
            "## If it comes back and goes down again",
            "",
            f"Within {hours} hours of coming back, this issue reopens",
            "and there is no second email.",
            "If it is still down at 7:30 am, the daily email's",
            "Needs you list shows it.",
            "",
        ]
    with open(REPORT, "w") as f:
        f.write("\n".join(lines))

    print(f"DOWN: {', '.join(sorted(down))}")
    if os.environ.get("QUIET") == "1":
        print(f'would file: "{TITLE}" (label {LABEL}), one issue and one email "{SUBJECT}". '
              f"QUIET is 1, so nothing is filed or sent.")
    return 1


# ----------------------------------------------------------------------------------- selftest
def selftest():
    good_home = b"<html><title>Pilot Medical Guardian</title></html>"
    good_manifest = json.dumps({"contentVersion": "2026-12-04.1", "files": [{"name": "a.json"}]}).encode()

    # Positive controls: a healthy answer is up.
    assert judge_home(200, good_home) is None
    assert judge_manifest(200, good_manifest) is None
    # Negative controls: each way of being broken is caught.
    assert judge_home(404, b"") == "HTTP 404"
    assert judge_home(503, good_home) == "HTTP 503"
    assert judge_home(200, b"<html>parked domain</html>") is not None
    assert judge_manifest(404, b"") == "HTTP 404"
    assert judge_manifest(200, b"<html>not json</html>") is not None
    assert judge_manifest(200, b"[1, 2]") is not None
    assert judge_manifest(200, json.dumps({"files": [1]}).encode()) is not None
    assert judge_manifest(200, json.dumps({"contentVersion": "x", "files": []}).encode()) is not None
    assert judge_manifest(200, json.dumps({"contentVersion": "x"}).encode()) is not None
    assert bust("https://a.test/", 5) == "https://a.test/?cb=5"
    assert bust("https://a.test/m.json?x=1", 5) == "https://a.test/m.json?x=1&cb=5"

    targets = [("https://a.test/", judge_home), ("https://a.test/v1/manifest.json", judge_manifest)]

    def stub(script):
        """script: {url prefix: [answers in order]}; the last answer repeats."""
        calls = {k: 0 for k in script}

        def f(url):
            for prefix, answers in script.items():
                if url.startswith(prefix):
                    a = answers[min(calls[prefix], len(answers) - 1)]
                    calls[prefix] += 1
                    return a
            raise AssertionError(f"unexpected fetch {url}")
        f.calls = calls
        return f

    up = (200, good_home)
    mf = (200, good_manifest)
    ctl = (204, b"")
    nothing = (None, "no connection")
    sleeps = []
    saved = os.environ.pop("QUIET", None)
    saved_hours = os.environ.pop("REOPEN_WITHIN_HOURS", None)
    try:
        # 1. Both up on the first try: exit 0, no sleeping, no report.
        f = stub({"https://a.test/v1/": [mf], "https://a.test/": [up], "https://ctl.test/": [ctl]})
        assert run(targets, f, sleeps.append, 3, 90, "https://ctl.test/") == 0 and not sleeps
        assert not os.path.exists(REPORT)
        # 2. One blip, then up: exit 0 (a blip is not a finding), one wait of 90 s.
        f = stub({"https://a.test/v1/": [mf], "https://a.test/": [(503, b""), up], "https://ctl.test/": [ctl]})
        assert run(targets, f, sleeps.append, 3, 90, "https://ctl.test/") == 0 and sleeps == [90]
        # 3. Down on all 3 tries with the runner's network fine: exit 1 and a report, 2 waits, manifest asked once.
        sleeps.clear()
        f = stub({"https://a.test/v1/": [mf], "https://a.test/": [(404, b"")], "https://ctl.test/": [ctl]})
        assert run(targets, f, sleeps.append, 3, 90, "https://ctl.test/") == 1 and sleeps == [90, 90]
        assert f.calls["https://a.test/v1/"] == 1 and f.calls["https://a.test/"] == 3
        body = open(REPORT).read()
        assert "## What failed" in body and "HTTP 404, HTTP 404, HTTP 404" in body
        findings = body.split("## ")[0]
        assert "a.test" not in findings, "which target failed must stay out of the fingerprint"
        assert "goes down again" not in body
        os.remove(REPORT)
        # 3b. With REOPEN_WITHIN_HOURS set the email explains the quiet reopen, and the fingerprint part is unchanged.
        os.environ["REOPEN_WITHIN_HOURS"] = "6"
        f = stub({"https://a.test/v1/": [mf], "https://a.test/": [(404, b"")], "https://ctl.test/": [ctl]})
        assert run(targets, f, lambda s: None, 3, 90, "https://ctl.test/") == 1
        body6 = open(REPORT).read()
        assert "Within 6 hours of coming back" in body6 and body6.split("## ")[0] == findings
        del os.environ["REOPEN_WITHIN_HOURS"]
        os.remove(REPORT)
        # 4. Down AND the control fails: exit 2 (could not tell), no report.
        f = stub({"https://a.test/v1/": [nothing], "https://a.test/": [nothing], "https://ctl.test/": [nothing]})
        assert run(targets, f, lambda s: None, 3, 90, "https://ctl.test/") == 2
        assert not os.path.exists(REPORT)
        # 5. A control that answers with any HTTP status proves the network: still a finding.
        f = stub({"https://a.test/v1/": [(500, b"")], "https://a.test/": [up], "https://ctl.test/": [(403, b"")]})
        assert run(targets, f, lambda s: None, 3, 90, "https://ctl.test/") == 1
        os.remove(REPORT)
    finally:
        if saved is not None:
            os.environ["QUIET"] = saved
        os.environ.pop("REOPEN_WITHIN_HOURS", None)
        if saved_hours is not None:
            os.environ["REOPEN_WITHIN_HOURS"] = saved_hours
        if os.path.exists(REPORT):
            os.remove(REPORT)
    print("selftest ok")
    return 0


def main(argv):
    sys.stdout.reconfigure(line_buffering=True)   # the workflow pipes through tee; stream each try as it happens
    if "--selftest" in argv:
        return selftest()
    print(f"Checking the site ({ATTEMPTS} tries, {WAIT_SECONDS} s apart, only for a target that fails)\n")
    return run([(HOME_URL, judge_home), (MANIFEST_URL, judge_manifest)])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
