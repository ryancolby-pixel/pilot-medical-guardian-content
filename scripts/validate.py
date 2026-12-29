#!/usr/bin/env python3
"""Content validation for Pilot Medical Guardian's reference data.

Runs in CI on every PR before merge. Catches the cheap, mechanical mistakes
(invalid JSON, missing envelope fields, duplicate codes, unresolved SI
requirement cross-refs) so the AME advisor's review only spends time on the
medical/aeromedical content, not on bookkeeping. This is the §0 gate enforced
in code (CONTENT_PIPELINE.md).
"""
import json, re, sys, hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_time import is_day_only  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
V1 = ROOT / "v1"

REQUIRED_ENVELOPE = {"code", "contentVersion", "lastVerified", "sourceCitation"}

# ISO-8601, UTC, second precision, trailing Z. See scripts/content_time.py.
STAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

# Entries that already carried a day-only stamp on 2026-08-17. Grandfathered on purpose:
# nobody recorded a time for them, and inventing one would fabricate precision we never had.
# A day-only stamp on any code NOT in here is NEW, and fails.
_BASELINE = json.loads((Path(__file__).resolve().parent / "day-only-stamp-baseline.json").read_text())
DAY_ONLY_OK = {f: set(c) for f, c in _BASELINE["codes_by_file"].items()}

errors: list[str] = []

def load(name: str):
    try:
        return json.loads((V1 / name).read_text())
    except Exception as ex:
        errors.append(f"{name}: invalid JSON — {ex}")
        return None

# Load every JSON file in v1/ (each must be a list of entries with envelopes,
# except manifest.json which has its own shape).
content_files = [p.name for p in V1.glob("*.json") if p.name != "manifest.json"]
loaded = {name: load(name) for name in content_files}
manifest = load("manifest.json") or {}

# Envelope + uniqueness checks per content file
all_codes_by_file: dict[str, set[str]] = {}
# 🔤 search_synonyms.json IS AN OBJECT, NOT AN ARRAY, AND MUST STAY ONE (2026-09-13).
#
# The app decodes it as `SearchSynonyms { schemaVersion: Int, entries: [Entry] }`
# (Reference/Search/SearchSynonyms.swift), so "fixing" it into an array to satisfy the loop
# below would break search on every installed build. It only became a CDN file on 2026-09-13
# (first publish, for the SODA and color vision aliases); before that it lived in the app
# bundle alone and this validator never saw it.
#
# ⚖️ WHY THIS IS CHECKED RATHER THAN SKIPPED. The loader reads it with
# `decodeCache(...) ?? searchSynonyms`, so a file that fails to decode does not crash - it is
# SILENTLY IGNORED and every device keeps its bundled synonyms. A malformed publish would look
# live and do nothing. So the shape the decoder requires is asserted here, field by field.
SYNONYMS_FILE = "search_synonyms.json"


def synonym_shape_errors(data) -> list[str]:
    """Everything that would stop SearchSynonyms from decoding, or make an entry inert."""
    errs: list[str] = []
    if not isinstance(data, dict):
        return [f"{SYNONYMS_FILE}: top-level must be an object (the app decodes SearchSynonyms)"]
    if not isinstance(data.get("schemaVersion"), int) or isinstance(data.get("schemaVersion"), bool):
        errs.append(f"{SYNONYMS_FILE}: schemaVersion must be an integer")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        return errs + [f"{SYNONYMS_FILE}: entries must be a non-empty array"]
    for i, e in enumerate(entries):
        where = f"{SYNONYMS_FILE}: entries[{i}]"
        if not isinstance(e, dict):
            errs.append(f"{where} must be an object"); continue
        aliases, expands = e.get("aliases"), e.get("expandsTo")
        if not isinstance(aliases, list) or not aliases or not all(isinstance(x, str) and x.strip() for x in aliases):
            errs.append(f"{where}.aliases must be a non-empty array of non-empty strings")
        # expandsTo may be EMPTY: a navigation-only alias ("flight surgeon" -> AME Directory)
        # legitimately expands to nothing. First draft of this check demanded non-empty and
        # failed the real, live file on exactly that entry. What is actually wrong is an entry
        # that does NOTHING: no expansion and no navigationTarget.
        if not isinstance(expands, list) or not all(isinstance(x, str) and x.strip() for x in expands):
            errs.append(f"{where}.expandsTo must be an array of non-empty strings")
        elif not expands and not e.get("navigationTarget"):
            errs.append(f"{where} is inert: empty expandsTo and no navigationTarget")
        for key in ("why", "confidence", "navigationTarget"):
            if key in e and e[key] is not None and not isinstance(e[key], str):
                errs.append(f"{where}.{key} must be a string when present")
        if "weight" in e and e["weight"] is not None and (
                isinstance(e["weight"], bool) or not isinstance(e["weight"], (int, float))):
            errs.append(f"{where}.weight must be a number when present")
    return errs


for name, data in loaded.items():
    if data is None: continue
    if name == SYNONYMS_FILE:
        errors.extend(synonym_shape_errors(data))
        continue
    if not isinstance(data, list):
        errors.append(f"{name}: top-level must be a JSON array")
        continue
    codes = set()
    for i, entry in enumerate(data):
        env = entry.get("envelope", {}) if isinstance(entry, dict) else {}
        missing = REQUIRED_ENVELOPE - set(env.keys())
        if missing:
            errors.append(f"{name}[{i}]: envelope missing {sorted(missing)}")
        code = env.get("code")
        if not code:
            continue
        if code in codes:
            errors.append(f"{name}: duplicate code '{code}'")
        codes.add(code)

        # 🚨 lastVerified MUST CARRY A TIME OF DAY.
        #
        # Two tools decide "does this copy hold work nobody published?" by comparing the
        # newest stamp on each side, and both comparisons are strict — so two copies at the
        # SAME stamp are indistinguishable. Measured 2026-08-17, that tie was the common
        # case: 406 of 655 entries sat at a bare T00:00:00Z and all 11 files were at equality
        # with the app bundle. Proven by harness, 81 rewritten SI requirement texts with the
        # stamp untouched made check-cdn-drift exit 0 while printing the instruction that
        # destroys them, and made sync-bundle-from-cdn overwrite them outright.
        #
        # A day-only stamp also RENDERS a day early everywhere west of UTC, which is every
        # pilot this app has. (The app now formats provenance dates in UTC, so that half is
        # fixed at the display layer too.)
        #
        # 🚫 The 406 are grandfathered, NOT rewritten. Nobody recorded a time for them;
        # inventing one would fabricate precision we never had, which is the same error as
        # bumping lastVerified without redoing the comparison. They clear naturally: the next
        # genuine re-verification writes content_time.now_stamp().
        stamp = env.get("lastVerified")
        if isinstance(stamp, str) and not STAMP_RE.match(stamp):
            errors.append(
                f"{name}:{code} lastVerified '{stamp}' is not the canonical stamp format. "
                f"Expected ISO-8601 UTC to the second, e.g. '2026-08-17T14:23:11Z' "
                f"(scripts/content_time.now_stamp())"
            )
        elif is_day_only(stamp) and code not in DAY_ONLY_OK.get(name, set()):
            errors.append(
                f"{name}:{code} lastVerified '{stamp}' has no time of day. Stamp the moment "
                f"you actually checked it — use scripts/content_time.now_stamp(). "
                f"(Grandfathered entries are listed in scripts/day-only-stamp-baseline.json; "
                f"this code is not one of them.)"
            )
    all_codes_by_file[name] = codes

# Cross-ref: SI condition.requirementCodes must resolve to existing requirement entries.
if "si_conditions.json" in loaded and "si_requirements.json" in loaded:
    req_codes = all_codes_by_file.get("si_requirements.json", set())
    for c in loaded["si_conditions.json"] or []:
        cc = c.get("envelope", {}).get("code", "?")
        for rc in c.get("requirementCodes", []):
            if rc not in req_codes:
                errors.append(f"si_conditions.json:{cc} references missing requirement '{rc}'")

# `links` is a list, or left out. A link is a title and a url, plus `audience` below, and nothing else: the app cannot
# decode the whole file, and falls back to the copy it shipped with, if `links` is anything else or one link has no
# title or url. A misspelled key is ignored without a word, and an address with a space in it opens nothing.
for req in [r for r in loaded.get("si_requirements.json") or [] if isinstance(r, dict)]:
    code = f"si_requirements.json:{req.get('envelope', {}).get('code', '?')}"
    links = req.get("links")
    if links is not None and not (isinstance(links, list) and all(isinstance(link, dict) for link in links)):
        errors.append(f"{code}: links must be a list of links, not {links!r}")
        req["links"] = None   # the checks below read a list
        continue
    for link in links or []:
        where = f"{code} link {link!r}"
        for key in ("title", "url"):
            if not (isinstance(link.get(key), str) and link[key].strip()):
                errors.append(f"{where}: no {key}")
            elif link[key] != link[key].strip() or (key == "url" and len(link[key].split()) > 1):
                errors.append(f"{where}: a stray space in the {key}")
        for key in set(link) - {"title", "url", "audience"}:
            errors.append(f"{where}: unknown key '{key}'")

# A link's optional `audience` key (2026-12-29): "doctor" puts the link in the app's always-visible row "FAA sheet
# for your doctor". Any other value would quietly show as an ordinary link, so a typo fails here. Only an FAA
# document whose own words send it to the treating doctor or provider gets it, never an AME-only sheet.
# The row is always in view and cannot tell cases apart. So a form the FAA wants only from some of an item's pilots
# (the neurologic specifications: a first application after a stroke, not a renewal; a severe brain injury, not a mild
# one) or from someone other than the treating doctor (the Mental Health History Checklist, unless the prescriber is a
# psychiatrist) stays an ordinary link. The one exception is a form whose own title names its stage and that every
# pilot on the item comes to ("Recertification Status Summary"). A title that names a group is not enough: the insulin
# form is "NON CGM - Third Class Option", and first class, second class and CGM pilots never use it at any stage.
# Looked at and kept (12/29): the neurologic specifications on seizure and brain aneurysm (every deferred row of the
# FAA's tables asks for it) and the AFib/A-Flutter summary (the item itself asks for that form; typical flutter, which
# search also sends to the AFib checklist, has a list of its own at the FAA. Its two documents are ordinary links on
# that item: the form is only for typical flutter ablated 2 or more years ago).
# Its address is a file the weekly PDF check watches: a mistyped or dead address fails here, and a new edition is noticed.
_media = "https://www.faa.gov/ame_guide/media/"
_watched = {line.split()[1] for line in (ROOT / ".faa-caci-pdf-shas").read_text().splitlines() if len(line.split()) > 1}
for req in loaded.get("si_requirements.json") or []:
    for link in (req.get("links") or []) if isinstance(req, dict) else []:
        if "audience" not in link:
            continue
        where = f"si_requirements.json:{req.get('envelope', {}).get('code', '?')} link '{link.get('title', '?')}'"
        if link["audience"] != "doctor":
            errors.append(f"{where}: audience {link['audience']!r} is not a value the app knows (only \"doctor\")")
        elif not (str(link.get("url", "")).startswith(_media) and link["url"][len(_media):] in _watched):
            errors.append(f"{where}: a doctor sheet must be {_media} plus a file name in .faa-caci-pdf-shas, "
                          f"not {link.get('url')!r}")

# One form, one title: a form in the doctor row carries the same title everywhere a checklist links it. On 12/29 two
# items gave the diabetes forms titles the FAA does not use, beside items that had them right.
_sheet_titles = {}
_req_links = [(req, link) for req in loaded.get("si_requirements.json") or [] if isinstance(req, dict)
              for link in req.get("links") or []]
_sheet_urls = {link.get("url") for _, link in _req_links if link.get("audience") == "doctor"}
for req, link in _req_links:
    if link.get("url") in _sheet_urls:
        _sheet_titles.setdefault(link["url"], {}).setdefault(link.get("title"), []).append(
            req.get("envelope", {}).get("code", "?"))
for url, titles in _sheet_titles.items():
    if len(titles) > 1:
        errors.append(f"si_requirements.json: {url} has {len(titles)} titles, use the FAA's own on all: "
                      + "; ".join(f"'{t}' ({', '.join(c)})" for t, c in titles.items()))

# One row per form in a condition: the same doctor sheet on two items of one checklist is a repeat.
_marked = {}
for req, link in _req_links:
    if link.get("audience") == "doctor":
        _marked.setdefault(req.get("envelope", {}).get("code"), []).append(link.get("url"))
for cond in loaded.get("si_conditions.json") or []:
    urls = [u for rc in cond.get("requirementCodes") or [] for u in _marked.get(rc, [])]
    for url in sorted({u for u in urls if urls.count(u) > 1}):
        errors.append(f"si_conditions.json:{cond.get('envelope', {}).get('code', '?')} shows the doctor sheet {url} more than once")

# Manifest sanity: listed files exist and (if checksum/size present) match.
if manifest:
    listed = {e.get("filename"): e for e in manifest.get("files", [])}
    for name in content_files:
        if name not in listed:
            errors.append(f"manifest.json: missing entry for '{name}'")
    for name, entry in listed.items():
        p = V1 / name
        if not p.exists():
            errors.append(f"manifest.json: lists '{name}' but file is missing")
            continue
        size = p.stat().st_size
        checksum = hashlib.sha256(p.read_bytes()).hexdigest()
        if "size" in entry and entry["size"] != size:
            errors.append(f"manifest.json: size mismatch for {name} (manifest={entry['size']}, actual={size}) — run scripts/gen_manifest.py")
        if "checksum" in entry and entry["checksum"] not in ("sample", checksum):
            errors.append(f"manifest.json: checksum mismatch for {name} — run scripts/gen_manifest.py")


# ---------------------------------------------------------------------------
# Stamp-drift guard: prose changed, lastVerified did not.
#
# WHY THIS EXISTS. On 2026-08-20, 85 medication entries carried a lastVerified
# that predated their own text by up to three months. The largest group traced
# to a June pass that removed authored claims ("generally addressed as
# acceptable when well tolerated") and replaced them with the honest "not
# individually listed in an FAA medication list". That IS a verification, and
# the stamp never moved to say so. Nothing caught it for three months because
# nothing was looking at the relationship between the two.
#
# lastVerified means one thing: the date someone compared the entry against its
# source. If the words a pilot reads changed, that comparison happened, and the
# stamp has to move with it. See CONTENT_PIPELINE.md and CLAUDE.md.
#
# WHITESPACE IS NORMALISED BEFORE COMPARING, DELIBERATELY. A pure formatting
# pass is not a re-verification. Commit 179c0a4 added paragraph breaks to 54
# entries without changing a word, and those stamps were correctly left alone.
# Normalising is what separates that from a real edit -- and it is also what
# nearly hid the seven antidepressants, whose genuine re-source sat UNDER a
# later cosmetic commit.
#
# Compares the working tree against git HEAD, so it fires at the moment of the
# edit rather than months later. Works at clone depth 1.
# ---------------------------------------------------------------------------
import subprocess

def _prose(entry: dict) -> dict:
    """Long-form string fields outside the envelope, whitespace-normalised.

    Length-based rather than a hardcoded field list so a new content file is
    covered on the day it is added, not whenever someone remembers to update
    a constant here. Short fields (codes, names, cadence chips) are excluded:
    changing one is a mapping fix, not a re-reading of an FAA page.
    """
    out = {}
    for k, v in entry.items():
        if k == "envelope" or not isinstance(v, str):
            continue
        if len(v) >= 80:
            out[k] = re.sub(r"\s+", " ", v).strip()
    return out

def _head_version(name: str):
    try:
        r = subprocess.run(["git", "show", f"HEAD:v1/{name}"],
                           cwd=ROOT, capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return None
        return json.loads(r.stdout)
    except Exception:
        return None

_guard_ran = False
for name, data in loaded.items():
    if not isinstance(data, list):
        continue
    old = _head_version(name)
    if old is None or not isinstance(old, list):
        continue          # new file, or no git history for it
    _guard_ran = True
    old_by_code = {
        (e.get("envelope") or {}).get("code"): e
        for e in old if isinstance(e, dict)
    }
    for entry in data:
        if not isinstance(entry, dict):
            continue
        env = entry.get("envelope") or {}
        code = env.get("code")
        was = old_by_code.get(code)
        if not was:
            continue      # newly added entry: nothing to drift from
        now_prose, was_prose = _prose(entry), _prose(was)
        changed = sorted(
            k for k in set(now_prose) | set(was_prose)
            if now_prose.get(k) != was_prose.get(k)
        )
        if changed and env.get("lastVerified") == (was.get("envelope") or {}).get("lastVerified"):
            errors.append(
                f"{name}:{code} — {', '.join(changed)} changed but lastVerified did not "
                f"(still {env.get('lastVerified')}). If you re-read the source, stamp it with "
                f"content_time.now_stamp(). If this was formatting only, the whitespace "
                f"normaliser would not have flagged it, so check what really changed."
            )

if not _guard_ran:
    print("⚠️  stamp-drift guard SKIPPED — no git history for any v1/ file. "
          "It is not protecting this run.")


# ---------------------------------------------------------------------------
# faaWordingChange: the one field that makes a pilot's device say "New FAA wording"
# (spec approved by Ryan 2026-12-08, docs repo FAA_MED_CHANGE_ALERT_SPEC.md).
#
# Its shape is checked on every run. Any date that is new or changed against the
# PUBLISHED version (origin/main after a fetch; in CI, PMG_PUBLISHED_REF, the commit
# before the push) must be the push day, sit on a page the entry cites, come with a
# real change to the entry's FAA text, and have a registry line in
# .faa-wording-registry.json whose page fingerprint differs from the last one we
# held. Content with no such field anywhere passes exactly as before.
# All of it lives in scripts/faa_wording_guard.py.
# ---------------------------------------------------------------------------
from faa_wording_guard import check as _faa_wording_check  # noqa: E402

_fw_errors, _fw_warnings = _faa_wording_check(ROOT, loaded)
errors.extend(_fw_errors)
for _w in _fw_warnings:
    print(f"⚠️  {_w}")


if errors:
    print("CONTENT VALIDATION FAILED:")
    for e in errors:
        print(f"  • {e}")
    sys.exit(1)

print(f"✅ content valid — {len(content_files)} files; "
      f"manifest version: {manifest.get('contentVersion', '?')}")
