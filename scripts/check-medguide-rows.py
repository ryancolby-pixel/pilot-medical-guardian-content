#!/usr/bin/env python3
"""Do the FAA MedGuide table's rows still match our pinned copy? (The comparison half of the weekly row check.)

WHY (2026-12-13): the FAA changed its MedGuide table (11 new rows, 2 changed) while the faa.gov page kept "Last
updated: Tuesday, October 27, 2026". Every weekly check read our PINNED copy (.fidelity-pinned/faa-medguide-v1.json)
and the page-date watcher saw no change, so nothing alerted. The FAA's viewer (explore.dot.gov) answers only a real
browser, so the table is read in Chrome on Ryan's Mac by scripts/medguide-probe.js (a weekly task there), and the
compact result comes here: .github/workflows/check-medguide-rows.yml runs this script on it.
.github/workflows/check-medguide-captures.yml raises the alarm when no capture has arrived for 10 days.

This script never fetches anything. It compares a capture with the pinned rows and says which rows the FAA added,
dropped or changed, by row hash and first drug name. It never says what a change means (information, not advice).

    python3 scripts/check-medguide-rows.py CAPTURE.json --report report.md   # CAPTURE or "-" for stdin
    python3 scripts/check-medguide-rows.py --verify-full ROWS.json            # full rows from medguide-probe.js full()
    python3 scripts/check-medguide-rows.py --staleness RUNS.json --workflow-created ISO --report stale.md
    python3 scripts/check-medguide-rows.py --selftest

Exit codes: 0 clean (or fresh), 1 finding (or stale), 2 instrument problem: a bad, short, old, edited or mis-copied
capture, a decode warning from the probe, a probe that is not this repo's file, a pinned-file schema change, or
anything else that means we could not look. A crash is exit 2 too, never 1.

HASHES (identical to build_mg.py, docs repo content/audit/2026-12-13-medguide/, and to medguide-probe.js): a row's
hash is the first 12 hex of sha256 over the compact JSON (ensure_ascii off) of its 8 cells in the order K below,
missing = null. The table hash is the same over the list of every row's cells, in order. rowsDigest is the same over
the capture's [[hash, name], ...] list (names decoded). captureDigest is the same over the summary fields in
DIGEST_KEYS order, so no field can be edited, dropped or carried over from another run. codeHash is the same over the
probe function's own text, and must equal that text in scripts/medguide-probe.js here.

THE KNOWN DRUG(S) LIST LENGTH is KNOWN_DOMAIN_COUNT below, not a field in the pinned file (its schema is read by
gen_faa_pages.py and stays as it is) and not a capture history (the workflow can only read this repo, so it could not
record one). A constant beside the code means any change is a reviewed commit, the same way gen_faa_pages.py keeps its
MG_* constants. Change it together with the re-pin.

THE PROBE (scripts/medguide-probe.js). Read this before using or changing it.
  WHERE: only in the Chrome extension's JavaScript tool, in a tab of its own that has freshly loaded
    https://explore.dot.gov/t/FAA/views/AAM_MedGuide/MedGuideMain?:embed=y&:toolbar=no
  NEVER read explore.dot.gov any other way (curl, requests, urllib, a headless script, a faked User-Agent or headers).
  The viewer refuses scripts and getting around that is not ok. The probe only makes the calls the viewer itself makes
  when a person ticks names in its lists, from the page, with the page's own session.
  HOW TO USE (the tool caps a result at about 1,000 characters per string and 100 items per array, so results come
  back in small pieces):
    1. Fresh page load, wait about 8 seconds, touch nothing on the page. Paste the WHOLE file. It returns
       "started medguide-probe/2" at once (anything else: reload the page and paste again, once).
    2. Poll until done is true (each call waits up to 25 s):  await window.__mgProbe.wait(25)   (about 2 minutes)
    3. window.__mgProbe.summary(). error not null, or any warning, means the instrument failed.
    4. window.__mgProbe.page(i) for i = 0 .. pages - 1. Each row is one string, "<12-hex row hash> <first drug name>",
       pure ASCII: any other character is a backslash-u escape of 4 hex digits. The capture file is every summary
       field except "pages", plus "rows": every page's strings, in order, copied as they are. An escape may land in
       the file as the 6 characters or as the JSON escape; both decode to the same name here.
    5. Full rows, at most 3 per call: window.__mgProbe.full(['b8a297c74f05', ...]). Each is {hash, row} with the
       FAA's exact text, except the wait cell's divider lines, written [DOTS16] and [TILDE29], and non-ASCII escaped
       as in step 4. Save them as one JSON list and run --verify-full on it: it decodes, puts the dividers back and
       re-hashes every row against its hash.
  THE METHOD is the 12/13 capture (docs repo content/audit/2026-12-13-medguide/README.md): re-bootstrap the session
  (fresh defaults: User Selector = Pilot, Use = (All)), then categorical-filter-by-index with filter-replace, 20
  indices per call, over EVERY index of the Drug(s) list (its length is read from the page, never typed in), then one
  index past its end, which must select nothing. A reply with about 100 rows or more carries no table (the viewer
  draws it on its own side), so that batch is split in halves. Then the same over the Underlying Condition(s) list, a
  second, independent way in: both passes must give the same rows. Cells are decoded by each column's
  paneIndices/columnIndices (never by position), aliasIndices else valueIndices, negative = null. Rows are kept once
  per drugs|condition|wait, in first-seen order; a fresh page gives the 312 rows of the 12/13 pin in another order,
  and order alone is not a change.
  THE STRING DICTIONARY TRAP (12/13 evening): each reply sends only strings the session has not seen, as numbered
  segments, and cells index into all of them joined. A second run on the same page load, or any click in the viewer
  first, leaves a gap and the rows come out scrambled but believable (318 rows that evening, 19 fake "new" ones). The
  probe stops on a gap in the segment numbers or on a cell that points past the end. Rule: fresh page load, then paste.
  OTHER STOPS (each a warning, so exit 2 here): a caption the 12/13 table did not have, a column we read that is not
  text or has a cell count other than the row count, a decoded row with no Drugs value, an empty cell (the FAA sends an
  empty cell as text), two different rows with one drugs|condition|wait key, a row only one pass found.
  CHANGING IT: keep the function ASCII only, with no backslashes, tabs or trailing spaces (a backslash escape can be
  rewritten on its way into the tool, which would change codeHash); the selftest checks this. Bump the version in both
  files when the capture's fields change.
"""
from __future__ import annotations

import argparse
import ast
import copy
import datetime as dt
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PINNED = ROOT / ".fidelity-pinned" / "faa-medguide-v1.json"
GEN = ROOT / "scripts" / "gen_faa_pages.py"
PROBE = ROOT / "scripts" / "medguide-probe.js"
PROBE_START, PROBE_END = "function medguideProbe() {", "}\nmedguideProbe();"
# The 12/13 hash list lives in the private docs repo; read it when this checkout sits beside it (Ryan's Mac).
LIVE_ORDER_FILE = ROOT.parent / "pilot-medical-guardian" / "content" / "audit" / "2026-12-13-medguide" / "live_order.txt"

K = ["drugs", "cond", "freq", "wait", "use", "link", "link2", "body"]
ROW_OPTIONAL = {"user": "Pilot", "useStatus": "ALLOW"}   # gen_faa_pages.py MG_ROW_OPTIONAL: allowed per row, these values only
PROBE_VERSIONS = {"medguide-probe/2"}
KNOWN_DOMAIN_COUNT = 798          # names in the viewer's Drug(s) list (771 on 10/05 and 11/02)
KNOWN_DOMAIN_SEEN = "2026-12-13"
BATCH = 20                        # indices per filter call in medguide-probe.js
PAYLOAD_MAX = 40000               # GitHub caps workflow_dispatch inputs at 65,535 characters in all; stay well under
MAX_AGE_DAYS = 3                  # an older capture is not this week's look at the FAA
STALE_DAYS = 10                   # no good capture for this long = the Mac task stopped reporting
NAME_MAX = 60                     # medguide-probe.js firstLine keeps at most 60 characters
PIN_1213_TABLE = "d077dcb02474"   # table hash of the 12/13 re-pin (312 rows, its capture order)
LIVE_ORDER_1213_SHA = "50c7648fda196a9d9b2fd1c4d991fb10196206ce267511d85e7eb662d29f7efd"   # sha256 of live_order.txt's 312 hashes, space-joined
DOTS, TILDES = chr(0xB7) * 16, "~" * 29                                # the FAA's two divider lines (gen_faa_pages.py MG_DOTS, MG_TILDE)
TOKENS = {"[DOTS16]": DOTS, "[TILDE29]": TILDES}              # how medguide-probe.js full() writes them
ASCII_WS = " \t\n\r\x0b\x0c"                                  # what firstLine trims, on both sides (medguide-probe.js WS)
HEX12 = re.compile(r"[0-9a-f]{12}")
ESC = re.compile(r"\\u([0-9a-fA-F]{4})")
# The summary fields captureDigest covers, in this order (medguide-probe.js DIGEST is the same list).
DIGEST_KEYS = ["version", "capturedAt", "codeHash", "userSelector", "domainCount", "conditionCount", "useValues",
               "useAll", "batches", "skipped", "nullCells", "rowCount", "tableHash", "rowsDigest", "warnings", "error"]
REQUIRED_KEYS = DIGEST_KEYS + ["captureDigest", "rows"]
CAPTURE_KEYS = set(REQUIRED_KEYS) | {"pages"}


class Instrument(Exception):
    """We could not look (exit 2)."""


def compact_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def h12(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]


def row_cells(r: dict) -> list:
    return [r.get(k) for k in K]


def row_hash(r: dict) -> str:
    return h12(compact_json(row_cells(r)))


def table_hash(rows: list) -> str:
    return h12(compact_json([row_cells(r) for r in rows]))


def first_line(drugs) -> str:
    """The first drug name of a Drugs cell (the generic), up to 60 characters: same rule as medguide-probe.js."""
    lines = [x.strip(ASCII_WS) for x in str(drugs if drugs is not None else "").split("\n")]
    lines = [x for x in lines if x]
    name = (lines[1] if len(lines) > 1 else "") if lines and lines[0] == "Generic:" else (lines[0] if lines else "")
    return name[:NAME_MAX]


def letters(hexstr: str) -> str:
    """Hex written in the letters a..p. file-finding.sh drops every digit before it fingerprints a report."""
    return hexstr.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))


def unescape(s: str) -> str:
    """Undo medguide-probe.js esc(): backslash-u escapes of UTF-16 code units back to text."""
    if "\\u" not in s:
        return s
    out = ESC.sub(lambda m: chr(int(m.group(1), 16)), s)
    try:
        return out.encode("utf-16", "surrogatepass").decode("utf-16")
    except UnicodeError as exc:
        raise Instrument(f"a copied escape does not decode to text: {exc}")


def shown(name: str) -> str:
    """A name as printed into a public issue and an email: never an @mention."""
    return name.replace("@", "(at)")


def expected_batches(domain: int, conditions: int) -> int:
    return math.ceil(domain / BATCH) + math.ceil(conditions / BATCH)


def capture_digest(cap: dict) -> str:
    return h12(compact_json([cap.get(k) for k in DIGEST_KEYS]))


def probe_source(path: Path = PROBE) -> str:
    """The probe function's text exactly as Function.prototype.toString gives it in the page."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise Instrument(f"could not read {path.name}: {exc}")
    a, b = text.find(PROBE_START), text.rfind(PROBE_END)
    if a < 0 or b < a:
        raise Instrument(f"{path.name} does not hold the function medguideProbe followed by the line medguideProbe();")
    return text[a:b + 1]


def probe_code_hash(path: Path = PROBE) -> str:
    return h12(probe_source(path))


# ----------------------------------------------------------------------------------------------- the pinned side
def load_pinned(path: Path = PINNED) -> list:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Instrument(f"could not read the pinned file {path.name}: {exc}")
    rows = d.get("rows") if isinstance(d, dict) else None
    if not isinstance(rows, list) or not rows:
        raise Instrument(f"the pinned file {path.name} has no rows list")
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise Instrument(f"pinned row {i} is not an object")
        extra = set(r) - set(K)
        if set(K) - set(r) or any(k not in ROW_OPTIONAL or r[k] != ROW_OPTIONAL[k] for k in extra):
            raise Instrument(f"pinned row {i} has keys {sorted(r)}, not the 8 this check hashes (schema changed?)")
        if any(not isinstance(r[k], str) for k in K):
            raise Instrument(f"pinned row {i} has a cell that is not text")
    return rows


def use_seen(path: Path = GEN):
    """MG_USE_SEEN["viewer"] from gen_faa_pages.py, read without importing it: (date, (choice, ...))."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        raise Instrument(f"could not read {path.name}: {exc}")
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "MG_USE_SEEN" for t in node.targets):
            try:
                seen = ast.literal_eval(node.value)
                day, choices = seen["viewer"]
                return str(day), tuple(str(c) for c in choices)
            except (ValueError, KeyError, TypeError) as exc:
                raise Instrument(f"MG_USE_SEEN in {path.name} is not in its known shape: {exc}")
    raise Instrument(f"no MG_USE_SEEN in {path.name}")


# ---------------------------------------------------------------------------------------------- the capture side
def parse_time(s) -> dt.datetime:
    if not isinstance(s, str):
        raise ValueError("not text")
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def parse_rows(raw) -> list:
    """[[hash, name], ...] from either form: "hash name" strings (page()) or [hash, name] pairs; names decoded."""
    if not isinstance(raw, list):
        raise Instrument("rows is not a list")
    out = []
    for i, x in enumerate(raw):
        if isinstance(x, str):
            h, _, name = x.partition(" ")
        elif isinstance(x, list) and len(x) == 2 and all(isinstance(v, str) for v in x):
            h, name = x
        else:
            raise Instrument(f"row {i} is neither a \"hash name\" string nor a [hash, name] pair")
        if not HEX12.fullmatch(h):
            raise Instrument(f"row {i} does not start with a 12-character row hash: {str(x)[:40]!r}")
        name = unescape(name)
        # The probe's names are one line of at most 60 characters. Anything else did not come from it, and a line
        # break could start a workflow command in the log.
        if len(name) > NAME_MAX or any(unicodedata.category(c) == "Cc" for c in name):
            raise Instrument(f"row {i} ({h}) has a name the probe cannot produce (a control character, or over "
                             f"{NAME_MAX} characters)")
        out.append([h, name])
    return out


def whole(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def load_capture(text: str, now: dt.datetime, probe_path: Path = PROBE) -> dict:
    """The capture, checked to the last field. Any doubt is an Instrument problem, never a finding."""
    if len(text) > PAYLOAD_MAX:
        raise Instrument(f"the capture is {len(text)} characters, over the {PAYLOAD_MAX} this check accepts")
    try:
        cap = json.loads(text)
    except ValueError as exc:
        raise Instrument(f"the capture is not JSON: {exc}")
    if not isinstance(cap, dict):
        raise Instrument("the capture is not a JSON object")
    unknown = set(cap) - CAPTURE_KEYS
    if unknown:
        raise Instrument(f"the capture has fields this check does not know: {sorted(unknown)}")
    if cap.get("version") not in PROBE_VERSIONS:
        raise Instrument(f"probe version {cap.get('version')!r} is not one this check knows ({sorted(PROBE_VERSIONS)})")
    # The probe's own verdict first, so a failed capture (sent with its summary only) says why.
    if cap.get("error") is not None:
        raise Instrument(f"the probe reported an error: {cap.get('error')}")
    warns = cap.get("warnings")
    if not isinstance(warns, list):
        raise Instrument("the capture has no warnings list")
    if warns:
        raise Instrument("the probe reported decode warnings: " + "; ".join(str(w) for w in warns[:10]))
    missing = [k for k in REQUIRED_KEYS if k not in cap]
    if missing:
        raise Instrument(f"the capture is missing fields: {missing}")
    want = probe_code_hash(probe_path)
    if cap["codeHash"] != want:
        raise Instrument(f"the probe that ran is not scripts/medguide-probe.js as it is here (codeHash "
                         f"{cap['codeHash']!r}, the file gives {want}): a paste slip or an old copy. Reload the viewer "
                         "page and paste the whole file again.")
    rows = parse_rows(cap["rows"])
    if not rows:
        raise Instrument("the capture has no rows")
    if cap["rowCount"] != len(rows):
        raise Instrument(f"rowCount says {cap['rowCount']!r} but the capture holds {len(rows)} rows (cut short when copied?)")
    if len({h for h, _ in rows}) != len(rows):
        raise Instrument("the capture lists the same row hash twice")
    if not isinstance(cap["rowsDigest"], str) or h12(compact_json(rows)) != cap["rowsDigest"]:
        raise Instrument("the rows digest does not match the rows: they were not copied out of the browser exactly. "
                         "Read the pages again and rewrite the capture.")
    if capture_digest(cap) != cap["captureDigest"]:
        raise Instrument("the summary fields do not match the capture's captureDigest: a field was edited, dropped or "
                         "copied from another run. Copy the summary again, exactly as the probe gave it.")
    # Each field on its own (the digest proves they are the probe's; these say the probe saw what we need).
    if cap["userSelector"] != "Pilot":
        raise Instrument(f"the viewer was not on User Selector = Pilot (capture says {cap['userSelector']!r})")
    dc, cc = cap["domainCount"], cap["conditionCount"]
    if not whole(dc) or dc <= 0 or not whole(cc) or cc <= 0:
        raise Instrument(f"domainCount {dc!r} or conditionCount {cc!r} is not a positive whole number")
    if cap["useAll"] is not True:
        raise Instrument("the viewer's Use filter was not on (All), so rows could have been hidden")
    uv = cap["useValues"]
    if not isinstance(uv, list) or not uv or not all(isinstance(v, str) for v in uv):
        raise Instrument("the probe could not read the viewer's Use choices")
    if not (whole(cap["skipped"]) and whole(cap["nullCells"]) and cap["skipped"] == 0 and cap["nullCells"] == 0):
        raise Instrument(f"the decoder lost cells (skipped {cap['skipped']!r} rows, {cap['nullCells']!r} empty cells): "
                         "a decoder fault, not an FAA change")
    if cap["batches"] != expected_batches(dc, cc):
        raise Instrument(f"the probe made {cap['batches']!r} filter batches, not the {expected_batches(dc, cc)} that "
                         "cover both lists: it stopped early")
    if not isinstance(cap["tableHash"], str) or not HEX12.fullmatch(cap["tableHash"]):
        raise Instrument("tableHash is missing or not 12 hex characters")
    try:
        when = parse_time(cap["capturedAt"])
    except ValueError:
        raise Instrument(f"capturedAt {cap['capturedAt']!r} is not a date and time")
    age = (now - when).total_seconds() / 86400
    if age > MAX_AGE_DAYS:
        raise Instrument(f"the capture is {age:.1f} days old (over {MAX_AGE_DAYS}): not this week's look at the FAA")
    if age < -1:
        raise Instrument("the capture is dated in the future")
    cap["rows"] = rows
    cap["_when"] = when
    return cap


# --------------------------------------------------------------------------------------------------- comparison
def compare(cap: dict, pinned: list, seen: tuple) -> dict:
    """{"status": "clean" | "finding", ...}. Raises Instrument when the capture disagrees with itself."""
    p_hash = [row_hash(r) for r in pinned]
    p_by = dict(zip(p_hash, pinned))
    live = [h for h, _ in cap["rows"]]
    names = {h: n for h, n in cap["rows"]}
    live_set, pin_set = set(live), set(p_hash)
    new_all = sorted(((h, names[h]) for h in live_set - pin_set), key=lambda x: (x[1], x[0]))
    gone_all = sorted(((h, first_line(p_by[h]["drugs"])) for h in pin_set - live_set), key=lambda x: (x[1], x[0]))
    # For the reader only: a changed row shows as one new and one gone row with the same first drug name. Pair them
    # only when that name is on exactly one new and one gone row, so the pairing never depends on the viewer's order.
    cn, cg = Counter(n for _, n in new_all), Counter(n for _, n in gone_all)
    changed = [(n, h, next(g for g, m in gone_all if m == n)) for h, n in new_all if cn[n] == 1 and cg[n] == 1]
    paired = {h for _, h, _ in changed} | {g for _, _, g in changed}
    added = [x for x in new_all if x[0] not in paired]
    removed = [x for x in gone_all if x[0] not in paired]
    notes = []
    if any(n in cg and (cn[n] > 1 or cg[n] > 1) for n in cn):
        notes.append("Some new and gone rows share a first drug name, so they are listed under New and Gone, not paired.")
    if not new_all and not gone_all:
        if live == p_hash:
            if cap["tableHash"] != table_hash(pinned):
                raise Instrument("every row hash matches the pinned file in order, but the capture's table hash does not: "
                                 "the capture disagrees with itself")
            notes.append(f"Table hash {cap['tableHash']} matches the pinned table.")
        else:
            reordered = [p_by[h] for h in live]
            if cap["tableHash"] != table_hash(reordered):
                raise Instrument("the rows match the pinned file but the capture's table hash does not fit them in the "
                                 "capture's order: the capture disagrees with itself")
            notes.append(f"Same rows as the pinned file, in a different order (not a change in any row). "
                         f"Table hash {cap['tableHash']} is the pinned rows in the viewer's order today; the pinned file's "
                         f"own order gives {table_hash(pinned)}.")
    domain_changed = cap["domainCount"] != KNOWN_DOMAIN_COUNT
    uv = cap["useValues"]
    use_changed = sorted(uv) != sorted(seen)
    finding = bool(new_all or gone_all or domain_changed or use_changed)
    key = None
    if finding:
        # From the raw sets, never from the pairing: the same FAA change gives the same key in any row order.
        key = letters(hashlib.sha256(compact_json({
            "new": sorted(live_set - pin_set), "gone": sorted(pin_set - live_set),
            "domain": cap["domainCount"] if domain_changed else None,
            "use": sorted(uv) if use_changed else None}).encode("utf-8")).hexdigest()[:16])
    return {"status": "finding" if finding else "clean", "changed": changed, "added": added, "removed": removed,
            "domain_changed": domain_changed, "use_changed": use_changed, "notes": notes, "key": key,
            "pinned_count": len(pinned), "live_count": len(live)}


def capture_lines(cap: dict) -> list:
    return [f"- Probe: {cap['version']} (code {cap['codeHash']}), captured {cap['_when'].strftime('%Y-%m-%d %H:%M')} UTC",
            f"- Rows: {cap['rowCount']}, table hash {cap['tableHash']}, rows digest {cap['rowsDigest']}, "
            f"capture digest {cap['captureDigest']}",
            f"- Lists: Drug(s) {cap['domainCount']} names, Underlying Condition(s) {cap['conditionCount']} names; "
            f"Use choices: {', '.join(cap['useValues'])}"]


def report_finding(cap: dict, res: dict, seen: tuple) -> str:
    day = cap["_when"].strftime("%Y-%m-%d")
    out = [f"The FAA MedGuide table no longer matches our pinned copy (capture of {day}).", ""]
    if res["changed"]:
        out.append(f"- Rows changed (same first drug name, other text differs): {len(res['changed'])}")
    if res["added"]:
        out.append(f"- New rows: {len(res['added'])}")
    if res["removed"]:
        out.append(f"- Rows gone: {len(res['removed'])}")
    out.append(f"- Pilot rows: {res['live_count']} in the FAA viewer, {res['pinned_count']} in our pinned copy")
    if res["domain_changed"]:
        out.append(f"- Drug(s) list: {cap['domainCount']} names ({KNOWN_DOMAIN_COUNT} on {KNOWN_DOMAIN_SEEN})")
    if res["use_changed"]:
        out.append(f"- Use choices in the viewer: {', '.join(cap['useValues'])} (recorded: {', '.join(seen)})")
    out += ["", f"Finding key: {res['key']}", "", "## Which rows", ""]
    if res["changed"]:
        out.append("Changed:")
        out += [f"- {shown(n)} (row {new} now, was {old})" for n, new, old in res["changed"]]
        out.append("")
    if res["added"]:
        out.append("New:")
        out += [f"- {shown(n)} (row {h})" for h, n in res["added"]]
        out.append("")
    if res["removed"]:
        out.append("Gone:")
        out += [f"- {shown(n)} (row {h})" for h, n in res["removed"]]
        out.append("")
    if not (res["changed"] or res["added"] or res["removed"]):
        out += ["Every row matches the pinned copy.", ""]
    out += ["## What to do", "",
            "This check only says which rows differ. It does not say what a difference means.",
            "1. Read the full rows the weekly Mac task saved (docs repo, content/audit/medguide-row-check/, this date) "
            "against the FAA viewer.",
            "2. Re-pin as on 2026-12-13 (docs repo content/audit/2026-12-13-medguide/README.md): the pinned file, the "
            "MG_* dates in scripts/gen_faa_pages.py, and every entry that cites a changed row.",
            "3. If the Drug(s) list length changed, set KNOWN_DOMAIN_COUNT and KNOWN_DOMAIN_SEEN in "
            "scripts/check-medguide-rows.py in the same commit. If the Use choices changed, that is Ryan's call first "
            "(MG_USE_SEEN in gen_faa_pages.py).",
            "", "## Capture", ""] + capture_lines(cap)
    if res["notes"]:
        out += ["", "## Notes", ""] + [f"- {n}" for n in res["notes"]]
    return "\n".join(out) + "\n"


def report_clean(cap: dict, res: dict) -> str:
    out = [f"The FAA MedGuide table matches our pinned copy: {res['live_count']} Pilot rows, every row byte for byte "
           f"(capture of {cap['_when'].strftime('%Y-%m-%d')}).", "", "## Capture", ""] + capture_lines(cap)
    if res["notes"]:
        out += ["", "## Notes", ""] + [f"- {n}" for n in res["notes"]]
    return "\n".join(out) + "\n"


def report_instrument(problem: str) -> str:
    return ("The MedGuide row check could not trust this capture, so it compared nothing.\n\n"
            f"Problem: {problem}\n\n## What to do\n\n"
            "Run the weekly task on the Mac again (pmg-medguide-row-check-weekly: fresh viewer page, then the probe). "
            "If it keeps failing, the FAA viewer or the probe changed: see THE PROBE in "
            "scripts/check-medguide-rows.py.\n")


def run_check(text: str, now: dt.datetime, pinned_path: Path = PINNED, gen_path: Path = GEN, probe_path: Path = PROBE):
    """(exit code, report text)."""
    try:
        pinned = load_pinned(pinned_path)
        seen = use_seen(gen_path)[1]
        cap = load_capture(text, now, probe_path)
        res = compare(cap, pinned, seen)
    except Instrument as exc:
        return 2, report_instrument(str(exc))
    if res["status"] == "clean":
        return 0, report_clean(cap, res)
    return 1, report_finding(cap, res, seen)


# --------------------------------------------------------------------------------------------------- staleness
def staleness(runs: list, created: str, now: dt.datetime):
    """(exit code, report). runs: gh run list --json createdAt,conclusion for workflow_dispatch runs of this check."""
    try:
        made = parse_time(created)
        good = sorted((parse_time(r["createdAt"]) for r in runs if r.get("conclusion") == "success"), reverse=True)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return 2, f"The MedGuide row check could not read GitHub's run list: {exc}\n"
    if good and (now - good[0]).total_seconds() <= STALE_DAYS * 86400:
        return 0, f"A MedGuide capture reached this check on {good[0].strftime('%Y-%m-%d')}, inside {STALE_DAYS} days.\n"
    if not good and (now - made).total_seconds() <= STALE_DAYS * 86400:
        return 0, (f"No MedGuide capture yet, but this check is new (added {made.strftime('%Y-%m-%d')}), inside its "
                   f"first {STALE_DAYS} days.\n")
    last = f"the last good one was on {good[0].strftime('%Y-%m-%d')}" if good else "none has ever arrived"
    return 1, (f"No MedGuide capture has reached this check for more than {STALE_DAYS} days ({last}), so nobody is "
               f"comparing the FAA's MedGuide rows with ours.\n\n## What to do\n\n"
               "The weekly task on the Mac (pmg-medguide-row-check-weekly) reads the FAA viewer in Chrome and "
               "sends the capture to check-medguide-rows.yml. On the Mac, look at that task's last run, and run it by "
               "hand. This issue closes by itself when a good capture arrives.\n")


# ------------------------------------------------------------------------------------------------- verify-full
def expand(v):
    if isinstance(v, str):
        v = unescape(v)
        for t, real in TOKENS.items():
            v = v.replace(t, real)
    return v


def verify_full(items, pinned: list):
    """(exit code, message lines, expanded items). items: [{hash, row}] from medguide-probe.js full()."""
    if not isinstance(items, list) or not items:
        return 2, ["the file is not a non-empty JSON list of {hash, row}"], None
    p_by = {row_hash(r): r for r in pinned}
    out, msgs, bad = [], [], 0
    for i, it in enumerate(items):
        row = it.get("row") if isinstance(it, dict) else None
        h = it.get("hash") if isinstance(it, dict) else None
        if not isinstance(row, dict) or set(row) != set(K) or not isinstance(h, str) or not HEX12.fullmatch(h):
            msgs.append(f"item {i}: not {{hash, row}} with the 8 cells")
            bad += 1
            continue
        try:
            row = {k: expand(row[k]) for k in K}
        except Instrument as exc:
            msgs.append(f"item {i}: {exc}")
            bad += 1
            continue
        got = row_hash(row)
        if got != h:
            msgs.append(f"item {i}: row hashes to {got}, not {h} (a copy slip, or a cell left out)")
            bad += 1
            continue
        pin = p_by.get(h)
        where = "in the pinned file, byte-identical" if pin is not None and {k: pin[k] for k in K} == row else "not in the pinned file"
        msgs.append(f"{h} {first_line(row['drugs'])}: hash verified, {where}")
        out.append({"hash": h, "row": row})
    return (2 if bad else 0), msgs, (None if bad else out)


# ------------------------------------------------------------------------------------------------------ selftest
FIXTURES = [   # two pinned rows exactly as the FAA viewer returned them on 12/13, with their live_order.txt hashes
    ("b8a297c74f05", {"drugs": "\nGeneric:\nalcaftadine (ophthalmic)\n\nBrand Name:\nLastacaft", "cond": "\nAllergic conjunctivitis",
                      "freq": "\nPer label directions",
                      "wait": f"\nInitial:\n- 48 hours\n{DOTS}\nSubsequent:\n- Do not fly or perform SRD while experiencing blurry vision or pain.\n{TILDES}\n\nDiscontinuation:\n- None\n\n",
                      "use": "\U0001F7E2", "link": "https://www.faa.gov/ame_guide/media/AllergyAntihistamineImmunotherapyMedication.pdf",
                      "link2": "%null%", "body": "OPHTHALMOLOGY (EYES)"}),
    ("8445a02b2361", {"drugs": "\nGeneric:\nalendronate\n\nBrand Name:\nFosamax", "cond": "\nOsteoporosis", "freq": "\nAs prescribed",
                      "wait": f"\nInitial:\n- 48 hours\n{DOTS}\nSubsequent:\n- None\n{TILDES}\n\nDiscontinuation:\n- None\n\n",
                      "use": "\U0001F7E2", "link": "%null%", "link2": "%null%", "body": "MUSCULOSKELETAL & RHEUMATOLOGY"}),
]


def js_esc(s: str, keep_ctl: bool = False) -> str:
    """medguide-probe.js esc(), for the selftest: UTF-16 code units outside printable ASCII, and the backslash."""
    units = s.encode("utf-16-le", "surrogatepass")
    out = []
    for i in range(0, len(units), 2):
        u = units[i] | (units[i + 1] << 8)
        out.append(chr(u) if ((u >= 32 or keep_ctl) and u <= 126 and u != 92) else f"\\u{u:04x}")
    return "".join(out)


def seal(cap: dict) -> dict:
    """Recompute rowsDigest and captureDigest the way the probe does (for selftest captures built by hand)."""
    comp = [[h, unescape(n)] for h, n in ((x.partition(" ")[::2] if isinstance(x, str) else x) for x in cap["rows"])]
    cap["rowCount"] = len(comp)
    cap["rowsDigest"] = h12(compact_json(comp))
    cap["captureDigest"] = capture_digest(cap)
    return cap


def make_capture(rows: list, now: dt.datetime, strings: bool = False, tamper: dict | None = None, drop=(), **over) -> str:
    """A capture exactly as medguide-probe.js builds one, from full rows (for the selftest). over = what an honest
    probe saw (sealed into the digests); tamper = edits made after sealing; drop = fields left out."""
    comp = [[row_hash(r), first_line(r["drugs"])] for r in rows]
    cap = {"version": "medguide-probe/2", "capturedAt": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "codeHash": probe_code_hash(),
           "userSelector": "Pilot", "domainCount": KNOWN_DOMAIN_COUNT, "conditionCount": 136, "useValues": ["ALLOW"],
           "useAll": True, "batches": None, "skipped": 0, "nullCells": 0, "rowCount": len(comp), "tableHash": table_hash(rows),
           "rowsDigest": h12(compact_json(comp)), "warnings": [], "error": None}
    cap.update(over)
    if cap["batches"] is None:
        cap["batches"] = expected_batches(cap["domainCount"], cap["conditionCount"]) \
            if whole(cap["domainCount"]) and whole(cap["conditionCount"]) else 0
    cap["captureDigest"] = capture_digest(cap)
    cap["rows"] = [f"{h} {js_esc(n)}" for h, n in comp] if strings else comp
    for k in drop:
        cap.pop(k, None)
    cap.update(tamper or {})
    return json.dumps(cap, ensure_ascii=False)


def selftest() -> int:
    fails = []

    def check(cond, what):
        print(("  ok   " if cond else "  FAIL ") + what)
        if not cond:
            fails.append(what)

    now = dt.datetime.now(dt.timezone.utc)
    pinned = load_pinned()
    seen = use_seen()[1]
    print("hash function")
    for h, r in FIXTURES:
        check(row_hash(r) == h, f"fixture row {first_line(r['drugs'])} hashes to its 12/13 hash {h}")
    hashes = [row_hash(r) for r in pinned]
    if table_hash(pinned) == PIN_1213_TABLE:
        check(len(hashes) == 312, "the 12/13 pin has 312 rows")
        check(hashlib.sha256(" ".join(hashes).encode()).hexdigest() == LIVE_ORDER_1213_SHA,
              "all 312 pinned row hashes, in order, equal live_order.txt (sha256 of the list)")
        if LIVE_ORDER_FILE.exists():
            order = LIVE_ORDER_FILE.read_text().split()
            check(order == hashes, f"all 312 pinned row hashes equal {LIVE_ORDER_FILE.name} one by one (docs repo copy)")
        else:
            print("  note docs repo live_order.txt not beside this checkout; the sha256 of the list stands for it")
        check(table_hash(pinned) == PIN_1213_TABLE, f"pinned table hash is {PIN_1213_TABLE} (the in-page hash of 12/13)")
        for h, r in FIXTURES:
            check(h in hashes, f"fixture {h} is a pinned row")
    else:
        print(f"  note the pinned file was re-pinned after 12/13 (table hash {table_hash(pinned)}); the 312-row "
              f"live_order.txt proof applies to the 12/13 pin only, the fixture rows above still prove the hash")

    print("the probe file")
    text = PROBE.read_text(encoding="utf-8")
    src = probe_source()
    check(src.isascii() and "\\" not in src and "\t" not in src and "\r" not in src,
          "the probe function is ASCII with no backslash, tab or carriage return (nothing a paste can rewrite)")
    check(not any(line != line.rstrip(" ") for line in text.split("\n")), "no trailing spaces anywhere in the probe file")
    check(text.rstrip("\n").endswith(PROBE_END) and text.count(PROBE_START) == 1,
          "the probe file ends with the function and the call, and holds the function once")
    js_digest = re.search(r"const DIGEST = \[([^\]]*)\]", src)
    check(js_digest is not None and re.findall(r"'([A-Za-z]+)'", js_digest.group(1)) == DIGEST_KEYS,
          "the probe's DIGEST list equals DIGEST_KEYS")
    check(re.search(r"const VERSION = '([^']+)'", src).group(1) in PROBE_VERSIONS, "the probe's VERSION is one this check knows")

    print("comparison")
    code, rep = run_check(make_capture(pinned, now), now)
    check(code == 0 and "matches our pinned copy" in rep, "identical capture: clean (0)")
    code, rep = run_check(make_capture(pinned, now, strings=True), now)
    check(code == 0, "identical capture with \"hash name\" string rows (non-ASCII escaped): clean (0)")
    # Synthetic when the pin has no non-ASCII name (12/13 has one, BCG), so a re-pin can never break this test.
    esc_rows, esc_want = pinned, 0
    if all(first_line(r["drugs"]).isascii() for r in pinned):
        syn = copy.deepcopy(pinned[0])
        syn["drugs"] = "\nGeneric:\nselftest-gu" + chr(0xE9) + "rin\n"
        esc_rows, esc_want = pinned + [syn], 1
        print("  note no pinned name is non-ASCII; the escape tests use a made-up row (a New row finding, 1)")
    esc_cap = make_capture(esc_rows, now, strings=True)
    check("\\\\u00e9" in esc_cap and run_check(esc_cap, now)[0] == esc_want,
          "a non-ASCII name is carried as an escape in the string form and decodes back")
    as_json_escape = esc_cap.replace("\\\\u", "\\u")   # the agent wrote the escape as a JSON escape instead
    check(run_check(as_json_escape, now)[0] == esc_want, "the same escape written as a JSON escape decodes the same")
    shuffled = pinned[1:] + pinned[:1]
    code, rep = run_check(make_capture(shuffled, now), now)
    check(code == 0 and "different order" in rep, "same rows in another order: clean (0) with an order note")
    firsts = [first_line(r["drugs"]) for r in pinned]
    mi = next(i for i, n in enumerate(firsts) if firsts.count(n) == 1)   # a unique first name, chosen in code (re-pin safe)
    mut = copy.deepcopy(pinned)
    mut[mi]["wait"] = mut[mi]["wait"].replace("None", "48 hours", 1) if "None" in mut[mi]["wait"] else mut[mi]["wait"] + "x"
    code, rep = run_check(make_capture(mut, now), now)
    check(code == 1 and "Rows changed" in rep and firsts[mi] in rep, "one pinned row mutated: finding (1), named as changed")
    code, rep = run_check(make_capture(pinned[:-1], now), now)
    check(code == 1 and "Rows gone: 1" in rep and first_line(pinned[-1]["drugs"]) in rep, "a row dropped: finding (1), named from the pinned file")
    extra = copy.deepcopy(pinned[0])
    extra["drugs"] = "\nGeneric:\nselftestamab\n\nBrand Name:\nSelftest"
    code, rep = run_check(make_capture(pinned + [extra], now), now)
    check(code == 1 and "New rows: 1" in rep and "selftestamab" in rep, "a row added: finding (1), named")
    at = copy.deepcopy(extra)
    at["drugs"] = "\nGeneric:\nself@test\n"
    code, rep = run_check(make_capture(pinned + [at], now), now)
    check(code == 1 and "self(at)test" in rep and "@" not in rep, "an added name with @ is printed without the @ (no mention)")
    code, rep = run_check(make_capture(pinned, now, domainCount=KNOWN_DOMAIN_COUNT + 1), now)
    check(code == 1 and "Drug(s) list" in rep, "Drug(s) list one longer (as the probe saw it): finding (1)")
    code, rep = run_check(make_capture(pinned, now, useValues=["ALLOW", "CONDITIONAL"]), now)
    check(code == 1 and "Use choices" in rep, "a new Use choice: finding (1)")

    print("instrument (2), never a finding")
    cases = [
        ("a decode warning", dict(warnings=["column missing: Link"])),
        ("a probe error", dict(error="viewer not loaded")),
        ("rowCount disagrees with the rows", dict(rowCount=len(pinned) + 1)),
        ("identical rows but a wrong table hash", dict(tableHash="0" * 12)),
        ("User Selector not Pilot", dict(userSelector="FAA ATCS")),
        ("an unknown probe version", dict(version="medguide-probe/1")),
        ("useValues null", dict(useValues=None)),
        ("useValues empty", dict(useValues=[])),
        ("Use filter not on (All)", dict(useAll=False)),
        ("6 skipped rows", dict(skipped=6)),
        ("3 empty cells", dict(nullCells=3)),
        ("3 of 47 batches", dict(batches=3)),
        ("a wrong codeHash (a paste slip)", dict(codeHash="0" * 12)),
        ("conditionCount 0", dict(conditionCount=0)),
    ]
    for what, over in cases:
        check(run_check(make_capture(pinned, now, **over), now)[0] == 2, f"{what}: instrument (2)")
    later = now + dt.timedelta(days=7)
    code, rep = run_check(make_capture(pinned, now, tamper={"capturedAt": later.strftime("%Y-%m-%dT%H:%M:%S.000Z")}), later)
    check(code == 2 and "captureDigest" in rep, "last week's capture re-sent with a new capturedAt: instrument (2)")
    check(run_check(make_capture(pinned, now, tamper={"domainCount": KNOWN_DOMAIN_COUNT + 1}), now)[0] == 2,
          "domainCount edited after the probe sealed it: instrument (2)")
    check(run_check(make_capture(pinned, now, tamper={"warnings": []}, warnings=["x"]), now)[0] == 2,
          "a warning deleted by hand: instrument (2)")
    for k in ("error", "useValues", "skipped", "useAll", "batches", "nullCells", "captureDigest", "codeHash"):
        check(run_check(make_capture(pinned, now, drop=(k,)), now)[0] == 2, f"field {k} left out: instrument (2)")
    code, rep = run_check(make_capture([], now), now)
    check(code == 2, "rowCount 0, no rows: instrument (2)")
    slip = json.loads(make_capture(pinned, now))
    slip["rows"][7][1] = slip["rows"][7][1] + "x"
    code, rep = run_check(json.dumps(slip, ensure_ascii=False), now)
    check(code == 2 and "not copied out of the browser exactly" in rep, "a copy slip in one name: instrument (2)")
    slip = json.loads(make_capture(pinned, now))
    slip["rows"][9][0] = "0" * 12
    check(run_check(json.dumps(slip, ensure_ascii=False), now)[0] == 2, "a copy slip in one hash: instrument (2)")
    bad = json.loads(make_capture(pinned + [extra], now))
    bad["rows"][-1][1] = "x\n::error title=injected::hello"
    code, rep = run_check(json.dumps(seal(bad), ensure_ascii=False), now)
    check(code == 2 and "::error" not in rep, "a name with a line break (sealed): instrument (2), not echoed")
    bad["rows"][-1][1] = "a" * (NAME_MAX + 1)
    check(run_check(json.dumps(seal(bad), ensure_ascii=False), now)[0] == 2, "a name over 60 characters (sealed): instrument (2)")
    old = now - dt.timedelta(days=MAX_AGE_DAYS + 1)
    check(run_check(make_capture(pinned, old), now)[0] == 2, f"a capture older than {MAX_AGE_DAYS} days: instrument (2)")
    check(run_check(make_capture(pinned, now, padding="x" * PAYLOAD_MAX), now)[0] == 2, f"a capture over {PAYLOAD_MAX} characters: instrument (2)")
    check(run_check("not json", now)[0] == 2, "not JSON: instrument (2)")
    big = len(make_capture(pinned, now, strings=True))
    check(big < PAYLOAD_MAX, f"today's 312-row capture in the probe's string form is {big} characters, under {PAYLOAD_MAX}")

    print("finding key and wording")
    fp = lambda rep: re.sub(r"\d", "", rep.split("\n## ")[0])   # what file-finding.sh fingerprints
    _, r1 = run_check(make_capture(mut, now), now)
    _, r1b = run_check(make_capture(mut, now - dt.timedelta(hours=30)), now)
    _, r1c = run_check(make_capture(mut[7:] + mut[:7], now), now)
    _, r2 = run_check(make_capture(pinned[:-1], now), now)
    check(fp(r1) == fp(r1b), "the same finding a day later fingerprints the same (no second email)")
    check(fp(r1) == fp(r1c), "the same finding in another row order fingerprints the same")
    check(fp(r1) != fp(r2), "a different finding fingerprints differently (a new email)")
    check(re.search(r"Finding key: [a-p]{16}\n", r1) is not None, "the finding key has no digits (file-finding.sh drops digits)")
    twin = copy.deepcopy(mut[mi])   # a second new row with the same first drug name as the changed row
    twin["cond"] = twin["cond"] + " (selftest)"
    o1 = mut + [twin]
    o2 = [twin] + mut[:mi] + mut[mi + 1:] + [mut[mi]]
    _, d1 = run_check(make_capture(o1, now), now)
    _, d2 = run_check(make_capture(o2, now), now)
    check(fp(d1) == fp(d2) and re.search(r"Finding key: (\w+)", d1).group(1) == re.search(r"Finding key: (\w+)", d2).group(1),
          "a changed row plus a new row with the same first name: same key and fingerprint in either order")
    check("Changed:" not in d1 and "New rows: 2" in d1 and "Rows gone: 1" in d1 and "not paired" in d1,
          "rows sharing a first name are listed under New and Gone, not guessed into a pair")
    texts = [r1, r2, d1, rep, report_instrument("x"), staleness([], "2026-01-01T00:00:00Z", now)[1]]
    check(not any((chr(0x2014) in t or chr(0x2013) in t) for t in texts), "no em or en dashes in any report")

    print("staleness")
    iso = lambda days: (now - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    check(staleness([{"createdAt": iso(3), "conclusion": "success"}], iso(60), now)[0] == 0, "a good capture 3 days ago: fresh (0)")
    check(staleness([{"createdAt": iso(11), "conclusion": "success"}], iso(60), now)[0] == 1, "last good capture 11 days ago: stale (1)")
    check(staleness([{"createdAt": iso(1), "conclusion": "failure"}], iso(60), now)[0] == 1, "only a failed capture run: stale (1)")
    check(staleness([], iso(2), now)[0] == 0, "no capture yet, check 2 days old: fresh (0)")
    check(staleness([], iso(20), now)[0] == 1, "no capture ever, check 20 days old: stale (1)")
    s1, s2 = staleness([{"createdAt": iso(11), "conclusion": "success"}], iso(60), now)[1], \
        staleness([{"createdAt": iso(11), "conclusion": "success"}], iso(60), now + dt.timedelta(days=7))[1]
    check(fp(s1) == fp(s2), "the same staleness a week later fingerprints the same (no weekly email)")
    check(staleness([{"createdAt": "junk", "conclusion": "success"}], iso(60), now)[0] == 2, "an unreadable run list: instrument (2)")

    print("full rows")
    items = [{"hash": h, "row": {k: js_esc(v.replace(DOTS, "[DOTS16]").replace(TILDES, "[TILDE29]"), True) for k, v in r.items()}}
             for h, r in FIXTURES]
    check("\\ud83d\\udfe2" in items[0]["row"]["use"], "full() form carries the Use dot as escapes (ASCII only)")
    code, msgs, out = verify_full(items, pinned)
    check(code == 0 and out[0]["row"] == FIXTURES[0][1], "full rows with [DOTS16]/[TILDE29] and escapes: decoded and hash-verified")
    if table_hash(pinned) == PIN_1213_TABLE:
        check(all("byte-identical" in m for m in msgs), "fixture full rows are byte-identical to the pinned rows")
    bad = copy.deepcopy(items)
    bad[1]["row"]["wait"] = bad[1]["row"]["wait"].replace("[TILDE29]", "~" * 28)
    code, _, _ = verify_full(bad, pinned)
    check(code == 2, "a full row with 28 tildes instead of 29: rejected (2)")

    print(f"\n{'SELFTEST FAILED: ' + str(len(fails)) if fails else 'selftest passed'}")
    return 1 if fails else 0


# ----------------------------------------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("capture", nargs="?", help='compact capture JSON from medguide-probe.js ("-" = stdin)')
    ap.add_argument("--report", help="write the markdown report here")
    ap.add_argument("--now", help="ISO time to judge the capture's age against (tests)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--verify-full", metavar="ROWS_JSON", help="re-hash full rows saved from the probe's full(); rewrites the file with the dividers put back")
    ap.add_argument("--staleness", metavar="RUNS_JSON", help="gh run list --json createdAt,conclusion of this check's dispatched runs")
    ap.add_argument("--workflow-created", help="the workflow's created_at (GitHub API), for --staleness")
    a = ap.parse_args(argv)
    now = parse_time(a.now) if a.now else dt.datetime.now(dt.timezone.utc)

    def emit(code, text):
        print(text)
        if a.report:
            Path(a.report).write_text(text, encoding="utf-8")
        return code

    if a.selftest:
        return selftest()
    if a.verify_full:
        p = Path(a.verify_full)
        try:
            items = json.loads(p.read_text(encoding="utf-8"))
            pinned = load_pinned()
        except (OSError, ValueError, Instrument) as exc:
            print(f"could not read: {exc}")
            return 2
        code, msgs, out = verify_full(items, pinned)
        print("\n".join(msgs))
        if out is not None:
            p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"{len(out)} rows verified; {p} rewritten with the FAA's text decoded and its divider lines put back")
        return code
    if a.staleness:
        try:
            runs = json.loads(Path(a.staleness).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return emit(2, f"The MedGuide row check could not read GitHub's run list: {exc}\n")
        if not a.workflow_created:
            return emit(2, "The MedGuide row check got no workflow creation date for the staleness check.\n")
        return emit(*staleness(runs if isinstance(runs, list) else [], a.workflow_created, now))
    if not a.capture:
        ap.error("give a capture file (or - for stdin), --verify-full, --staleness or --selftest")
    try:
        text = sys.stdin.read() if a.capture == "-" else Path(a.capture).read_text(encoding="utf-8")
    except OSError as exc:
        return emit(2, report_instrument(f"could not read the capture: {exc}"))
    return emit(*run_check(text.strip(), now))


if __name__ == "__main__":
    # A crash must never look like a finding: Python exits 1 on an uncaught exception, and 1 means "finding" to the
    # workflow (it would file an issue). Anything unexpected is an instrument problem, exit 2.
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as exc:   # noqa: BLE001
        print(f"check-medguide-rows.py crashed: {type(exc).__name__}: {exc}")
        sys.exit(2)
