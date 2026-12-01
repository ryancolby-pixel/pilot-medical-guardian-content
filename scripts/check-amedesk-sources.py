#!/usr/bin/env python3
"""Weekly check that the FAA documents AME Desk relies on have not changed.

AME Desk (myamedesk.com) is a separate YellowArc web app for AME offices. It copies a few FAA lists word for word
(the AMCS Document Types) and builds rules on a few FAA documents (the HIMS checklist, the Huddle FAQ, the 14 days
to transmit). Its own repo has no CI, so the watch lives here next to PMG's other FAA checks (Ryan 2026-12-01:
"Yes. Fix them.").

The list is .amedesk-faa-sources.json. A "pdf" source is tracked by its SHA-256 (any reissue counts); a "quote"
source is a web page that must still contain one sentence (page chrome changes too often to hash the whole page).

usage:
  check-amedesk-sources.py            check every source
  check-amedesk-sources.py --print    print each source's current SHA-256 (to update the list after a reviewed change)

Exit 0: everything matches. Exit 1: a FINDING, written to amedesk-sources-report.md (findings first, then
"## Details") for file-finding.sh. Exit 2: the check itself is broken (bad list, or no source could be fetched).
A single source that could not be fetched is a warning, not a finding: the FAA site flakes.
"""
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / ".amedesk-faa-sources.json"
REPORT = ROOT / "amedesk-sources-report.md"
UA = "pilot-medical-guardian-content/1.0 (+https://github.com/ryancolby-pixel/pilot-medical-guardian-content)"


def fetch(url):
    # curl, like PMG's other FAA checks: it carries its own certificates, so it works the same on a runner and a Mac.
    r = subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "2", "--retry-delay", "5", "--max-time", "60", "-A", UA, url],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", errors="replace").strip() or f"curl exit {r.returncode}")
    return r.stdout


def page_text(raw):
    t = raw.decode("utf-8", errors="replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t)


def main():
    try:
        sources = json.loads(LIST.read_text())["sources"]
        assert sources and all(s.get("kind") in ("pdf", "quote") and s.get("url") for s in sources)
    except Exception as e:
        print(f"broken list {LIST.name}: {e}")
        return 2

    if "--print" in sys.argv:
        for s in sources:
            if s["kind"] == "pdf":
                print(hashlib.sha256(fetch(s["url"])).hexdigest(), s["name"])
        return 0

    findings, warnings, details = [], [], []
    fetched = 0
    for s in sources:
        try:
            raw = fetch(s["url"])
            fetched += 1
        except Exception as e:
            warnings.append(f"- could not fetch {s['name']} ({s['url']}): {e}")
            continue
        if s["kind"] == "pdf":
            sha = hashlib.sha256(raw).hexdigest()
            ok = sha == s["sha256"]
            details.append(f"- {'same' if ok else 'CHANGED'}: {s['name']} (sha {sha[:12]}, tracked {s['sha256'][:12]})")
            if not ok:
                findings.append(f"- **{s['name']}** was reissued by the FAA. {s['url']}\n  Feeds: {s['feeds']}")
        else:
            ok = re.sub(r"\s+", " ", s["quote"]) in page_text(raw)
            details.append(f"- {'still there' if ok else 'MISSING'}: {s['name']}")
            if not ok:
                findings.append(f"- **{s['name']}** no longer says \"{s['quote']}\". {s['url']}\n  Feeds: {s['feeds']}")

    if not fetched:
        print("no source could be fetched")
        print("\n".join(warnings))
        return 2

    body = []
    if findings:
        body += ["An FAA document AME Desk relies on has changed. Read it, update the AME Desk code it feeds, deploy",
                 "AME Desk (test, then prod), then update the sha or quote in .amedesk-faa-sources.json.", ""]
        body += findings
        body.append("")
    if warnings:
        body += ["## Warnings", *warnings, ""]
    body += ["## Details", *details]
    REPORT.write_text("\n".join(body) + "\n")
    print("\n".join(body))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
