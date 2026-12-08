"""The faaWordingChange guard, run by validate.py.

WHAT THE FIELD IS. One optional field on a medication entry in v1/medications.json:

    "faaWordingChange": {"added": "2026-12-01",
                         "page": "https://www.faa.gov/ame_guide/media/Headache_Migraine.pdf"}

It tells a pilot's device "the FAA changed its own words about this drug, and we added those
words on this day". The device then says "New FAA wording" once, for a medication the pilot
has saved. Spec approved by Ryan 2026-12-08: docs repo FAA_MED_CHANGE_ALERT_SPEC.md. The
content-chat rule (when to set it, and never for our own edits): docs repo
CONTENT_PIPELINE2.md section 8 and GOTCHAS_CONTENT.md section 27.

WHY A GUARD. A wrong date sends a notification to real pilots, and the CDN reaches every
install within hours. So a date may only appear when the FAA page AND our quote of it both
changed. This file fails the run when:

  * the field is not exactly {"added": "YYYY-MM-DD", "page": "<url>"};
  * a new or changed date is not the push day (UTC);
  * a published date moves backward or disappears;
  * the page is not one the entry cites (envelope sourceURL, a URL in sourceCitation, links);
  * the entry's quoted FAA text (faaStatusDescription; our status, CACI, wait-hours and note
    fields do not count) did not change against the PUBLISHED version, ignoring dates,
    spacing, capitals and quote marks (a brand-new entry never gets the field);
  * there is no matching line in the registry (.faa-wording-registry.json, a dotfile, so it is
    never shipped to the app and never published on the site);
  * that line's fingerprint equals the last one we held for the page before this push
    (.faa-caci-pdf-shas, source-dates.json, the MedGuide pinned copy, an earlier registry
    line, or for an FAA PDF the printed date our published citations and link titles show);
  * more than 15 entries get a date in one push and a matching registry line has no "bulk"
    note naming Ryan's OK.

"PUBLISHED" IS NOT HEAD. Comparing against the local commit always passes: the date is
already in it. So this compares against origin/main (fetched first when any date is in play)
or, in CI, against PMG_PUBLISHED_REF, the commit before the push. A date that is committed
but not yet pushed is therefore still checked.

HONEST LIMITS (spec): a checkpoint, not a lock. The site publishes without waiting for CI.
A page we never fingerprinted cannot be compared the first time. The guard proves that the
FAA page and our text both changed, not that our new text reflects the FAA's change.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import subprocess
from pathlib import Path

FIELD = "faaWordingChange"
FIELD_KEYS = {"added", "page"}
MEDS = "medications.json"
REGISTRY = ".faa-wording-registry.json"
PDF_SHAS = ".faa-caci-pdf-shas"
SOURCE_DATES = "source-dates.json"
MEDGUIDE_PIN = ".fidelity-pinned/faa-medguide-v1.json"
PDF_BASE = "https://www.faa.gov/ame_guide/media/"
BULK_LIMIT = 15
CITED_DATES = "the printed dates our published citations and link titles show for this PDF"

REG_REQUIRED = {"date", "page", "codes", "fingerprint", "changeLog"}
REG_OPTIONAL = {"bulk"}

# The one field that holds the FAA's quoted words about the drug (spec: "the entry's quoted FAA
# text"). Everything else is ours and is left out ON PURPOSE, because a change to it is never an
# FAA change and must not satisfy the guard: faaStatus and isCACI are our grouping,
# preFlightWaitHours is our machine-readable copy of a number the description quotes,
# treatedConditionNote and informationalNote are our own sentences, and names, brand names,
# category and link titles are our labels. A real FAA change (a new wait time, a new status
# heading) always changes the quoted words too.
FAA_TEXT_FIELDS = ("faaStatusDescription",)

DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA_RE = re.compile(r"^(?:sha256:)?([0-9a-fA-F]{64})$")
US_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
URL_RE = re.compile(r"https?://[^\s\"'<>)\],;]+")

_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
          r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
_DATES = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:t\d{2}:\d{2}(?::\d{2})?z?)?\b"      # 2026-12-01, stamps
    r"|\b\d{1,2}/\d{1,2}/(?:\d{4}|\d{2})\b"                       # 08/27/2025, 8/27/25
    rf"|\b{_MONTH}\s+\d{{1,2}},?\s+\d{{4}}\b"                     # Dec 1, 2026
    rf"|\b\d{{1,2}}\s+{_MONTH}\s+\d{{4}}\b"                       # 1 December 2026
    rf"|\b{_MONTH}\s+\d{{4}}\b",                                  # December 2026
    re.IGNORECASE)
_QUOTES = re.compile("[\"'`‘’‚‛“”„‟′″«»]")
_PRINTED = re.compile(                                            # printed dates in our citations
    r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b"                        # 08/26/2026, 10-27-2026
    r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b",
    re.IGNORECASE)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


# --------------------------------------------------------------------------- small helpers

def _day(s) -> _dt.date | None:
    if not isinstance(s, str) or not DAY_RE.match(s):
        return None
    try:
        return _dt.date.fromisoformat(s)
    except ValueError:
        return None


def _norm(text: str) -> str:
    """Lower case, no dates, no quote marks, single spaces."""
    t = _DATES.sub(" ", text.lower())
    t = _QUOTES.sub("", t)
    return re.sub(r"\s+", " ", t).strip()


def faa_text(entry: dict) -> str:
    parts = []
    for k in FAA_TEXT_FIELDS:
        v = entry.get(k)
        if v is None:
            continue
        parts.append(f"{k}={_norm(v if isinstance(v, str) else json.dumps(v))}")
    return "\n".join(parts)


def cited_pages(entry: dict) -> set[str]:
    env = entry.get("envelope") or {}
    pages = set()
    if isinstance(env.get("sourceURL"), str):
        pages.add(env["sourceURL"].strip())
    if isinstance(env.get("sourceCitation"), str):
        pages.update(u.rstrip(".") for u in URL_RE.findall(env["sourceCitation"]))
    for link in entry.get("links") or []:
        if isinstance(link, dict) and isinstance(link.get("url"), str):
            pages.add(link["url"].strip())
    return pages


def printed_dates(text) -> set[str]:
    """Every date printed in a piece of our text, as YYYY-MM-DD."""
    out = set()
    for m in _PRINTED.finditer(text if isinstance(text, str) else ""):
        try:
            if m.group(1):
                d = _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
            else:
                d = _dt.date(int(m.group(6)), _MONTHS.index(m.group(4).lower()) + 1, int(m.group(5)))
        except ValueError:
            continue
        out.add(d.isoformat())
    return out


def cited_printed_dates(page: str, entries) -> set[str]:
    """The printed dates our published entries already show for this page: in the title of a
    link to it, and in a citation that names it (the ';' part holding its URL, or the whole
    citation when the page is the entry's sourceURL). The whole-citation case can also pick up
    another source's date; that only ever fails a run (the safe direction), and a PDF can then
    use its sha256 instead."""
    out: set[str] = set()
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict):
            continue
        env = e.get("envelope") or {}
        cit = env.get("sourceCitation") if isinstance(env.get("sourceCitation"), str) else ""
        if isinstance(env.get("sourceURL"), str) and env["sourceURL"].strip() == page:
            out |= printed_dates(cit)
        else:
            for part in cit.split(";"):
                if page in {u.rstrip(".") for u in URL_RE.findall(part)}:
                    out |= printed_dates(part)
        for link in e.get("links") or []:
            if isinstance(link, dict) and isinstance(link.get("url"), str) \
                    and link["url"].strip() == page:
                out |= printed_dates(link.get("title"))
    return out


def fingerprint(value) -> tuple[str, str] | None:
    """("sha", hex) or ("date", YYYY-MM-DD); None if it is neither."""
    if not isinstance(value, str):
        return None
    v = value.strip()
    m = SHA_RE.match(v)
    if m:
        return ("sha", m.group(1).lower())
    if _day(v):
        return ("date", v)
    m = US_DATE_RE.match(v)
    if m:
        try:
            return ("date", _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat())
        except ValueError:
            return None
    return None


def _code(entry) -> str | None:
    if not isinstance(entry, dict):
        return None
    return (entry.get("envelope") or {}).get("code")


def push_day(errors: list[str]) -> _dt.date:
    """The UTC day of this push. CI passes the push time in PMG_PUSH_TIME (the push event's
    repository.pushed_at, epoch seconds); a local run is about to push, so it uses now."""
    raw = (os.environ.get("PMG_PUSH_TIME") or "").strip()
    if raw:
        try:
            if raw.isdigit():
                return _dt.datetime.fromtimestamp(int(raw), _dt.timezone.utc).date()
            if DAY_RE.match(raw):
                return _dt.date.fromisoformat(raw)
            return _dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(_dt.timezone.utc).date()
        except (ValueError, OverflowError, OSError):
            errors.append(f"{FIELD}: PMG_PUSH_TIME '{raw}' is not a time this guard can read")
    return _dt.datetime.now(_dt.timezone.utc).date()


# --------------------------------------------------------------------------- git access

class Published:
    """Files as they were in the last PUBLISHED version (a git ref), read with git show."""

    def __init__(self, root: Path, ref: str):
        self.root, self.ref = root, ref
        self._cache: dict[str, str | None] = {}

    def _git(self, *args, timeout=60):
        try:
            return subprocess.run(["git", *args], cwd=self.root, capture_output=True,
                                  text=True, timeout=timeout)
        except Exception:
            return None

    def resolves(self) -> bool:
        if not self.ref or set(self.ref) == {"0"}:
            return False
        r = self._git("rev-parse", "--verify", "--quiet", f"{self.ref}^{{commit}}")
        return bool(r and r.returncode == 0)

    def text(self, path: str) -> str | None:
        if path not in self._cache:      # a burst reads the same few files once per entry
            r = self._git("show", f"{self.ref}:{path}")
            self._cache[path] = r.stdout if r and r.returncode == 0 else None
        return self._cache[path]

    def json(self, path: str):
        t = self.text(path)
        if t is None:
            return None
        try:
            return json.loads(t)
        except ValueError:
            return None


def _any_field(entries) -> bool:
    return isinstance(entries, list) and any(isinstance(e, dict) and FIELD in e for e in entries)


def open_published(root: Path, current_meds, warnings: list[str]) -> Published | None:
    in_ci = os.environ.get("GITHUB_ACTIONS") == "true"
    ref = (os.environ.get("PMG_PUBLISHED_REF") or "").strip()
    if ref:
        pub = Published(root, ref)
        if not pub.resolves() and set(ref) != {"0"}:
            # CI checks out one commit; fetch the commit before the push as well.
            pub._git("fetch", "--quiet", "--no-tags", "--depth=1", "origin", ref, timeout=120)
        return pub if pub.resolves() else None

    pub = Published(root, "origin/main")
    if not in_ci:
        # Only reach the network when a date is in play here or in the last fetch.
        stale = pub.json(f"v1/{MEDS}") if pub.resolves() else None
        if _any_field(current_meds) or _any_field(stale):
            r = pub._git("fetch", "--quiet", "--no-tags", "origin", "main", timeout=60)
            pub._cache.clear()
            if not r or r.returncode != 0:
                warnings.append(f"{FIELD} guard: could not fetch origin/main; comparing against "
                                f"the last fetched copy, which may be behind what is published.")
    return pub if pub.resolves() else None


# --------------------------------------------------------------------------- held fingerprints

def held_fingerprints(page: str, pub: Published, registry_lines: list[dict],
                      before_day: str) -> list[tuple[str, tuple[str, str]]]:
    """The last fingerprint each source held for this page BEFORE this push.

    Read from the published version on purpose: the content chat updates source-dates.json or
    takes the PDF watcher's new sha in the same push as the wording fix, and the new value in
    the working tree would otherwise match the registry line and fail a real change.
    """
    held = []
    if page.startswith(PDF_BASE):
        fname = page[len(PDF_BASE):]
        for line in (pub.text(PDF_SHAS) or "").splitlines():
            cols = line.split()
            if len(cols) >= 2 and cols[1] == fname and fingerprint(cols[0]):
                held.append((PDF_SHAS, fingerprint(cols[0])))
        # source-dates.json holds no date for most FAA PDFs, so without this a PDF's OLD printed
        # date (read off the PDF or our link title) would pass as its "new" one and skip the
        # sha check. The printed date we already show for the PDF is the one we hold.
        for d in sorted(cited_printed_dates(page, pub.json(f"v1/{MEDS}"))):
            held.append((CITED_DATES, ("date", d)))
    sd = pub.json(SOURCE_DATES)
    if isinstance(sd, dict):
        src = (sd.get("sources") or {}).get(page)
        if isinstance(src, dict) and fingerprint(src.get("faaLastUpdated")):
            held.append((SOURCE_DATES, fingerprint(src["faaLastUpdated"])))
    pin = pub.json(MEDGUIDE_PIN)
    if isinstance(pin, dict) and pin.get("source") == page and fingerprint(pin.get("pageLastUpdated")):
        held.append((MEDGUIDE_PIN, fingerprint(pin["pageLastUpdated"])))
    earlier = [ln for ln in registry_lines
               if ln.get("page") == page and isinstance(ln.get("date"), str)
               and ln["date"] < before_day and fingerprint(ln.get("fingerprint"))]
    if earlier:
        last = max(earlier, key=lambda ln: ln["date"])
        held.append((f"{REGISTRY} line of {last['date']}", fingerprint(last["fingerprint"])))
    return held


# --------------------------------------------------------------------------- shape checks

def field_shape_errors(name: str, code: str, value) -> list[str]:
    where = f"{name}:{code} {FIELD}"
    if not isinstance(value, dict):
        return [f"{where} must be an object {{\"added\": \"YYYY-MM-DD\", \"page\": \"<FAA url>\"}}"]
    errs = []
    extra, missing = set(value) - FIELD_KEYS, FIELD_KEYS - set(value)
    if missing:
        errs.append(f"{where} is missing {sorted(missing)}")
    if extra:
        errs.append(f"{where} has keys the app does not read: {sorted(extra)}")
    if "added" in value and _day(value["added"]) is None:
        errs.append(f"{where}.added '{value['added']}' is not a plain YYYY-MM-DD date")
    if "page" in value and not (isinstance(value["page"], str) and value["page"].startswith("https://")):
        errs.append(f"{where}.page must be the https URL of the FAA page that changed")
    return errs


def registry_shape_errors(lines) -> list[str]:
    errs = []
    if not isinstance(lines, list):
        return [f"{REGISTRY}: \"lines\" must be an array"]
    for i, ln in enumerate(lines):
        where = f"{REGISTRY} lines[{i}]"
        if not isinstance(ln, dict):
            errs.append(f"{where} must be an object"); continue
        missing, extra = REG_REQUIRED - set(ln), set(ln) - REG_REQUIRED - REG_OPTIONAL
        if missing:
            errs.append(f"{where} is missing {sorted(missing)}")
        if extra:
            errs.append(f"{where} has unknown keys {sorted(extra)}")
        if "date" in ln and _day(ln["date"]) is None:
            errs.append(f"{where}.date must be a plain YYYY-MM-DD date")
        if "page" in ln and not (isinstance(ln["page"], str) and ln["page"].startswith("https://")):
            errs.append(f"{where}.page must be an https URL")
        if "codes" in ln and not (isinstance(ln["codes"], list) and ln["codes"]
                                  and all(isinstance(c, str) and c for c in ln["codes"])):
            errs.append(f"{where}.codes must be a non-empty array of entry codes")
        if "fingerprint" in ln and fingerprint(ln["fingerprint"]) is None:
            errs.append(f"{where}.fingerprint must be the page's sha256 (64 hex) or its new "
                        f"printed date (YYYY-MM-DD or MM/DD/YYYY)")
        if "changeLog" in ln and not (isinstance(ln["changeLog"], str) and ln["changeLog"].strip()):
            errs.append(f"{where}.changeLog must name the FAA_CHANGE_LOG_2026.md section")
        if "bulk" in ln and not (isinstance(ln["bulk"], str) and ln["bulk"].strip()):
            errs.append(f"{where}.bulk must be a note naming Ryan's OK")
    return errs


def _load_registry(root: Path, errors: list[str]) -> list[dict]:
    p = root / REGISTRY
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text())
    except ValueError as ex:
        errors.append(f"{REGISTRY}: invalid JSON ({ex})")
        return []
    lines = data.get("lines") if isinstance(data, dict) else None
    shape = registry_shape_errors(lines)
    errors.extend(shape)
    return [ln for ln in lines if isinstance(ln, dict)] if isinstance(lines, list) else []


# --------------------------------------------------------------------------- the guard

def check(root: Path, loaded: dict) -> tuple[list[str], list[str]]:
    """Returns (errors, warnings). Content with no faaWordingChange anywhere, here or in the
    published version, produces neither."""
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Only medication entries carry the field (the app reads it there and nowhere else).
    for name, data in loaded.items():
        if name == MEDS or not isinstance(data, list):
            continue
        for e in data:
            if isinstance(e, dict) and FIELD in e:
                errors.append(f"{name}:{_code(e)} has {FIELD}; only {MEDS} entries may carry it")

    meds = loaded.get(MEDS)
    if not isinstance(meds, list):
        return errors, warnings
    current = {_code(e): e for e in meds if _code(e)}

    # 2. Shape, every run.
    for code, e in current.items():
        if FIELD in e:
            errors.extend(field_shape_errors(MEDS, code, e[FIELD]))
    registry = _load_registry(root, errors)

    # 3. Compare against the published version.
    pub = open_published(root, meds, warnings)
    if pub is None:
        if _any_field(meds):
            errors.append(f"{FIELD} guard: cannot read the published version "
                          f"({os.environ.get('PMG_PUBLISHED_REF') or 'origin/main'}), so the "
                          f"dates here cannot be checked. Run `git fetch origin` and try again.")
        else:
            warnings.append(f"{FIELD} guard SKIPPED: no published version to compare against.")
        return errors, warnings
    pub_meds = pub.json(f"v1/{MEDS}")
    if not isinstance(pub_meds, list):
        pub_meds = []
    published = {_code(e): e for e in pub_meds if _code(e)}
    pub_reg = pub.json(REGISTRY)
    pub_lines = [ln for ln in (pub_reg or {}).get("lines") or [] if isinstance(ln, dict)] \
        if isinstance(pub_reg, dict) else []
    all_lines = registry + [ln for ln in pub_lines if ln not in registry]

    # 4. Published dates never move backward or disappear.
    for code, was in published.items():
        if FIELD not in was or not isinstance(was[FIELD], dict):
            continue
        now = current.get(code)
        if now is None or FIELD not in now:
            errors.append(f"{MEDS}:{code} {FIELD} was published ({was[FIELD].get('added')}) and is "
                          f"gone. A published date never disappears (if another chat published it, "
                          f"pull first).")
        elif isinstance(now[FIELD], dict) and _day(now[FIELD].get("added")) and \
                _day(was[FIELD].get("added")) and now[FIELD]["added"] < was[FIELD]["added"]:
            errors.append(f"{MEDS}:{code} {FIELD}.added moved backward "
                          f"({was[FIELD]['added']} -> {now[FIELD]['added']}). Dates only move forward.")

    # 5. Every new or changed date in this push.
    today = None                          # read only when a date is in play
    changed: dict[str, list[dict]] = {}   # code -> its matching registry lines
    for code, e in current.items():
        v = e.get(FIELD)
        if not isinstance(v, dict) or v == (published.get(code) or {}).get(FIELD):
            continue
        if field_shape_errors(MEDS, code, v):
            continue                      # already reported above
        was = published.get(code)
        if was and isinstance(was.get(FIELD), dict) and _day(was[FIELD].get("added")) and \
                v["added"] < was[FIELD]["added"]:
            continue                      # reported as backward above
        where = f"{MEDS}:{code} {FIELD}"
        today = today or push_day(errors)
        if v["added"] != today.isoformat():
            errors.append(f"{where}.added is {v['added']}, not the push day {today.isoformat()} "
                          f"(UTC). Set it to the day you publish.")
        if v["page"] not in cited_pages(e):
            errors.append(f"{where}.page is not a page this entry cites (sourceURL, sourceCitation "
                          f"or links): {v['page']}. If the entry names this page by title only, "
                          f"add it to the entry's links (title and url); never paste a URL into "
                          f"sourceCitation.")
        if was is None:
            errors.append(f"{where}: a new entry never gets the field; it is only for FAA words "
                          f"that changed on an entry pilots could already link to.")
        elif faa_text(e) == faa_text(was):
            errors.append(f"{where}: the entry's quoted FAA text (faaStatusDescription) did not "
                          f"change against the published version (dates, spacing, capitals and quote "
                          f"marks ignored; our faaStatus, isCACI, preFlightWaitHours and "
                          f"treatedConditionNote do not count). Set it only when the FAA changed its "
                          f"own words about this drug.")
        matches = [ln for ln in registry if ln.get("date") == v["added"]
                   and ln.get("page") == v["page"] and code in (ln.get("codes") or [])]
        if not matches:
            errors.append(f"{where}: no line in {REGISTRY} with date {v['added']}, this page and "
                          f"this code.")
        for ln in matches:
            fp = fingerprint(ln.get("fingerprint"))
            if fp is None:
                continue                  # shape error already reported
            for source, value in held_fingerprints(v["page"], pub, all_lines, v["added"]):
                if value == fp:
                    hint = (" If the PDF changed but its printed date did not, use its new sha256; "
                            "if that sha is already published, do not set the field and tell the "
                            "Hub." if source == CITED_DATES else "")
                    errors.append(f"{where}: the registry fingerprint {ln['fingerprint']} equals the "
                                  f"last one we held in {source}, so the FAA page did not change."
                                  f"{hint}")
        changed[code] = matches

    # 6. A burst needs Ryan's OK on the registry line.
    if len(changed) > BULK_LIMIT:
        flagged = []
        for matches in changed.values():
            for ln in matches:
                bulk = ln.get("bulk")
                if not (isinstance(bulk, str) and "ryan" in bulk.lower()) and ln not in flagged:
                    flagged.append(ln)
        for ln in flagged:
            errors.append(f"{REGISTRY}: {len(changed)} entries get a {FIELD} date in this push "
                          f"(more than {BULK_LIMIT}); the line for {ln.get('page')} on "
                          f"{ln.get('date')} needs a \"bulk\" note naming Ryan's OK.")
    return errors, warnings
