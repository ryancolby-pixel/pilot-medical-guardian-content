#!/usr/bin/env python3
"""Tests for the faaWordingChange guard (scripts/faa_wording_guard.py, run by validate.py).

Run:  python3 scripts/test_faa_wording_guard.py

Every test works on a TEMP COPY of this repo's real content: a throwaway git repo whose
"origin" is a local bare repo, so "published" means pushed to that bare repo. Nothing here
touches the real v1/ files, the network or the real origin. The field is set only on the
temp copies.

Known-bad cases first (each must FAIL), then the known-good ones (each must PASS), per
GOTCHAS_VERIFY "a control is only valid if tested against known-bad input".
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TODAY = "2026-12-10"            # the pinned push day for these tests (PMG_PUSH_TIME)
LATER = "2026-12-14"
PRE_GUARD = "2b2e4efc"          # content main just before the guard (validate.py without it)
MIGRAINE_MEDS = "https://www.faa.gov/ame_guide/media/Migraine_Medication.pdf"

ANTIDEP = "https://www.faa.gov/ame_guide/media/Antidepressant_Medications.pdf"
SLEEP = "https://www.faa.gov/ame_guide/pharm/sleepaids"
MEDGUIDE = "https://www.faa.gov/ame_guide/medguide"

COPY = ["v1", "source-dates.json", ".faa-caci-pdf-shas", ".fidelity-pinned",
        ".faa-wording-registry.json",
        "scripts/validate.py", "scripts/content_time.py", "scripts/faa_wording_guard.py",
        "scripts/day-only-stamp-baseline.json"]


def git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


class Work:
    """One clone of the published temp repo: edit, run validate.py, commit, publish."""

    def __init__(self, base: Path, origin: Path, name: str):
        self.dir = base / name
        git(base, "clone", "-q", str(origin), name)
        git(self.dir, "config", "user.email", "test@example.invalid")
        git(self.dir, "config", "user.name", "guard test")

    # ---- content
    def meds(self):
        return json.loads((self.dir / "v1/medications.json").read_text())

    def save_meds(self, data):
        p = self.dir / "v1/medications.json"
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        man_p = self.dir / "v1/manifest.json"
        man = json.loads(man_p.read_text())
        raw = p.read_bytes()
        for f in man["files"]:
            if f["filename"] == "medications.json":
                f["size"], f["checksum"] = len(raw), hashlib.sha256(raw).hexdigest()
        man_p.write_text(json.dumps(man, indent=2) + "\n")

    def edit(self, code, fn):
        data = self.meds()
        for e in data:
            if e["envelope"]["code"] == code:
                fn(e)
                break
        else:
            raise KeyError(code)
        self.save_meds(data)

    def registry(self):
        return json.loads((self.dir / ".faa-wording-registry.json").read_text())

    def add_line(self, **line):
        reg = self.registry()
        reg["lines"].append(line)
        (self.dir / ".faa-wording-registry.json").write_text(json.dumps(reg, indent=1) + "\n")

    def held_sha(self, fname):
        for ln in (self.dir / ".faa-caci-pdf-shas").read_text().splitlines():
            cols = ln.split()
            if len(cols) >= 2 and cols[1] == fname:
                return cols[0]
        raise KeyError(fname)

    # ---- the realistic FAA change: words change, stamp moves, date and page set
    def reword(self, code, page, added=TODAY, extra=" The FAA now adds a new sentence here."):
        def fn(e):
            e["faaStatusDescription"] = e["faaStatusDescription"] + extra
            e["envelope"]["lastVerified"] = f"{added}T12:00:00Z"
            e["faaWordingChange"] = {"added": added, "page": page}
        self.edit(code, fn)

    # ---- git
    def commit(self, msg="change"):
        git(self.dir, "add", "v1", ".faa-wording-registry.json")
        git(self.dir, "commit", "-q", "-m", msg)
        return git(self.dir, "rev-parse", "HEAD")

    def publish(self, msg="publish"):
        sha = self.commit(msg)
        git(self.dir, "push", "-q", "origin", "HEAD:main")
        return sha

    # ---- run
    def validate(self, push_day=TODAY, **env):
        e = {k: v for k, v in os.environ.items()
             if k not in ("GITHUB_ACTIONS", "PMG_PUBLISHED_REF", "PMG_PUSH_TIME")}
        e["PMG_PUSH_TIME"] = push_day
        e.update(env)
        r = subprocess.run([sys.executable, "scripts/validate.py"], cwd=self.dir,
                           capture_output=True, text=True, env=e)
        return r.returncode, r.stdout + r.stderr


class GuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="faa-wording-guard-"))
        tpl = cls.tmp / "template"
        for rel in COPY:
            src, dst = REPO / rel, tpl / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        # The validate.py that shipped before this guard, to prove "passes exactly as before".
        # Pinned to the last main commit before the guard, so this still tests something after
        # the branch merges (origin/main would then hold the guarded validate.py itself).
        old = git(REPO, "show", f"{PRE_GUARD}:scripts/validate.py")
        (tpl / "scripts/validate_before_guard.py").write_text(old + "\n")
        git(tpl, "init", "-q", "-b", "main")
        git(tpl, "config", "user.email", "test@example.invalid")
        git(tpl, "config", "user.name", "guard test")
        git(tpl, "add", ".")
        git(tpl, "commit", "-q", "-m", "published content")
        cls.origin = cls.tmp / "origin.git"
        git(cls.tmp, "clone", "-q", "--bare", str(tpl), str(cls.origin))
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def work(self):
        # A fresh bare origin per test, so one test's publish never leaks into another.
        type(self).n += 1
        origin = self.tmp / f"origin-{self.n}.git"
        shutil.copytree(self.origin, origin)
        return Work(self.tmp, origin, f"work-{self.n}")

    def assertFails(self, w, needle, **kw):
        code, out = w.validate(**kw)
        self.assertEqual(code, 1, out)
        self.assertIn(needle, out)
        return out

    def assertPasses(self, w, **kw):
        code, out = w.validate(**kw)
        self.assertEqual(code, 0, out)
        return out

    def line(self, w, code, page, fingerprint, added=TODAY, **extra):
        w.add_line(date=added, page=page, codes=[code] if isinstance(code, str) else code,
                   fingerprint=fingerprint, changeLog="§99 (test)", **extra)

    # ======================================================== known-bad: each must FAIL

    def test_unchanged_pdf_fails(self):
        """The FAA PDF's sha is the one we already hold: the page did not change."""
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, w.held_sha("Antidepressant_Medications.pdf"))
        self.assertFails(w, "equals the last one we held in .faa-caci-pdf-shas")

    def test_unchanged_printed_date_fails(self):
        """source-dates.json already holds 2026-12-03 for the Sleep Aids page."""
        w = self.work()
        w.reword("med-eszopiclone", SLEEP)
        self.line(w, "med-eszopiclone", SLEEP, "12/03/2026")
        self.assertFails(w, "equals the last one we held in source-dates.json")

    def test_unchanged_medguide_pin_fails(self):
        """The MedGuide pinned copy holds its printed date 2026-10-01."""
        w = self.work()
        w.reword("med-acetaminophen", MEDGUIDE)
        self.line(w, "med-acetaminophen", MEDGUIDE, "2026-10-01")
        self.assertFails(w, "equals the last one we held in .fidelity-pinned/faa-medguide-v1.json")

    def test_same_fingerprint_as_earlier_registry_line_fails(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "a" * 64)
        w.publish()
        w.reword("med-escitalopram", ANTIDEP, added=LATER)
        self.line(w, "med-escitalopram", ANTIDEP, "a" * 64, added=LATER)
        self.assertFails(w, f"equals the last one we held in .faa-wording-registry.json line of {TODAY}",
                         push_day=LATER)

    def test_our_own_edit_fails(self):
        """Only the stamp and citation date moved (the 11/2 kind of edit)."""
        w = self.work()
        def fn(e):
            e["envelope"]["lastVerified"] = f"{TODAY}T12:00:00Z"
            e["envelope"]["sourceCitation"] = e["envelope"]["sourceCitation"].replace("11/18/2026", "12/10/2026")
            e["faaWordingChange"] = {"added": TODAY, "page": ANTIDEP}
        w.edit("med-sertraline", fn)
        self.line(w, "med-sertraline", ANTIDEP, "b" * 64)
        self.assertFails(w, "did not change against the published version")

    def test_capitals_spacing_quotes_dates_only_fails(self):
        """Decision 8: FAA capitals, spacing, quote marks and dates do not count."""
        w = self.work()
        # Published first: the text carries a printed FAA date.
        def setup(e):
            e["faaStatusDescription"] += " (updated 11/18/2026)"
            e["envelope"]["lastVerified"] = "2026-12-01T12:00:00Z"
        w.edit("med-sertraline", setup)
        w.publish("setup")
        def fn(e):
            t = e["faaStatusDescription"]
            t = t.replace("sertraline (Zoloft)", "SERTRALINE (Zoloft)")
            t = t.replace('"CONDITIONALLY', "“CONDITIONALLY").replace(" ", "  ", 3)
            t = t.replace("(updated 11/18/2026)", "(updated Dec 10, 2026)")
            e["faaStatusDescription"] = t
            e["envelope"]["lastVerified"] = f"{TODAY}T12:00:00Z"
            e["faaWordingChange"] = {"added": TODAY, "page": ANTIDEP}
        w.edit("med-sertraline", fn)
        self.line(w, "med-sertraline", ANTIDEP, "b" * 64)
        self.assertFails(w, "did not change against the published version")

    def test_status_field_only_fails(self):
        """Our grouping flipped (the 12/8 eszopiclone 'grouping field only' shape), FAA words unchanged."""
        w = self.work()
        def fn(e):
            e["faaStatus"] = "conditional"
            e["envelope"]["lastVerified"] = f"{TODAY}T12:00:00Z"
            e["faaWordingChange"] = {"added": TODAY, "page": ANTIDEP}
        w.edit("med-sertraline", fn)
        self.line(w, "med-sertraline", ANTIDEP, "b" * 64)
        self.assertFails(w, "did not change against the published version")

    def test_condition_note_only_fails(self):
        """treatedConditionNote is our own sentence, not the FAA's words."""
        w = self.work()
        def fn(e):
            e["treatedConditionNote"] = "The FAA's main interest is the migraine condition itself."
            e["envelope"]["lastVerified"] = f"{TODAY}T12:00:00Z"
            e["faaWordingChange"] = {"added": TODAY, "page": MIGRAINE_MEDS}
        w.edit("med-acetaminophen-butalbital", fn)
        self.line(w, "med-acetaminophen-butalbital", MIGRAINE_MEDS, "b" * 64)
        self.assertFails(w, "did not change against the published version")

    def test_wait_hours_field_only_fails(self):
        """preFlightWaitHours is our machine copy of a number; the quoted FAA words still say 36."""
        w = self.work()
        def fn(e):
            e["preFlightWaitHours"] = 48
            e["envelope"]["lastVerified"] = f"{TODAY}T12:00:00Z"
            e["faaWordingChange"] = {"added": TODAY, "page": SLEEP}
        w.edit("med-eszopiclone", fn)
        self.line(w, "med-eszopiclone", SLEEP, "12/10/2026")
        self.assertFails(w, "did not change against the published version")

    def test_pdf_old_printed_date_fails(self):
        """source-dates.json holds no date for this PDF; our link title already shows
        '(updated 11/18/2026)', so that date is not a new one and must not stand in for the sha."""
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "11/18/2026")
        out = self.assertFails(w, "the printed dates our published citations and link titles show")
        self.assertIn("use its new sha256", out)

    def test_watcher_sha_published_first_fails_with_that_sha(self):
        """The merge-order trap: the watcher's new sha went out before the wording fix."""
        w = self.work()
        new_sha = "9" * 64
        p = w.dir / ".faa-caci-pdf-shas"
        p.write_text(p.read_text().replace(w.held_sha("Antidepressant_Medications.pdf"), new_sha))
        git(w.dir, "add", ".faa-caci-pdf-shas")
        w.publish("watcher sha first")
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, new_sha)
        self.assertFails(w, "equals the last one we held in .faa-caci-pdf-shas")

    def test_bulk_without_note_fails(self):
        w = self.work()
        codes = self._medguide_codes(w, 16)
        for c in codes:
            w.reword(c, MEDGUIDE)
        self.line(w, codes, MEDGUIDE, TODAY)
        self.assertFails(w, "16 entries get a faaWordingChange date in this push (more than 15)")

    def test_bulk_note_without_ryan_fails(self):
        w = self.work()
        codes = self._medguide_codes(w, 16)
        for c in codes:
            w.reword(c, MEDGUIDE)
        self.line(w, codes, MEDGUIDE, TODAY, bulk="looks fine")
        self.assertFails(w, "needs a \"bulk\" note naming Ryan's OK")

    def test_committed_but_unpublished_date_is_still_checked(self):
        """Committed yesterday, pushed today: HEAD has the date, origin/main does not."""
        w = self.work()
        w.reword("med-sertraline", ANTIDEP, added="2026-12-09")
        self.line(w, "med-sertraline", ANTIDEP, "c" * 64, added="2026-12-09")
        w.commit("staged yesterday")
        self.assertFails(w, "not the push day 2026-12-10")

    def test_committed_unchanged_page_is_still_checked(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, w.held_sha("Antidepressant_Medications.pdf"))
        w.commit("committed, not pushed")
        self.assertFails(w, "equals the last one we held in .faa-caci-pdf-shas")

    def test_published_date_disappears_fails(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "d" * 64)
        w.publish()
        w.edit("med-sertraline", lambda e: e.pop("faaWordingChange"))
        self.assertFails(w, "was published (2026-12-10) and is gone", push_day=LATER)

    def test_published_date_moves_backward_fails(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "d" * 64)
        w.publish()
        w.edit("med-sertraline", lambda e: e["faaWordingChange"].update(added="2026-12-01"))
        self.assertFails(w, "moved backward (2026-12-10 -> 2026-12-01)", push_day=LATER)

    def test_page_not_cited_fails(self):
        w = self.work()
        w.reword("med-sertraline", SLEEP)
        self.line(w, "med-sertraline", SLEEP, "e" * 64)
        self.assertFails(w, "is not a page this entry cites")

    def test_no_registry_line_fails(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.assertFails(w, "no line in .faa-wording-registry.json")

    def test_new_entry_fails(self):
        w = self.work()
        data = w.meds()
        new = json.loads(json.dumps(next(e for e in data if e["envelope"]["code"] == "med-sertraline")))
        new["envelope"]["code"] = "med-test-new"
        new["faaWordingChange"] = {"added": TODAY, "page": ANTIDEP}
        data.append(new)
        w.save_meds(data)
        self.line(w, "med-test-new", ANTIDEP, "f" * 64)
        self.assertFails(w, "a new entry never gets the field")

    def test_bad_shapes_fail(self):
        w = self.work()
        w.edit("med-sertraline", lambda e: e.update(faaWordingChange={"added": "Dec 1, 2026", "page": ANTIDEP}))
        w.edit("med-escitalopram", lambda e: e.update(faaWordingChange={"added": TODAY, "page": ANTIDEP, "faaDate": "x"}))
        out = self.assertFails(w, "is not a plain YYYY-MM-DD date")
        self.assertIn("has keys the app does not read", out)

    def test_bad_registry_line_fails(self):
        w = self.work()
        w.add_line(date="12/10/2026", page=ANTIDEP, codes=[], fingerprint="new", changeLog="")
        out = self.assertFails(w, ".faa-wording-registry.json lines[0].date must be a plain YYYY-MM-DD date")
        self.assertIn("codes must be a non-empty array", out)
        self.assertIn("fingerprint must be the page's sha256", out)

    def test_field_on_another_file_fails(self):
        w = self.work()
        p = w.dir / "v1/thresholds.json"
        data = json.loads(p.read_text())
        data[0]["faaWordingChange"] = {"added": TODAY, "page": ANTIDEP}
        p.write_text(json.dumps(data, indent=2))
        self.assertFails(w, "only medications.json entries may carry it")

    def test_ci_mode_compares_against_commit_before_push(self):
        """CI: HEAD is the pushed commit; PMG_PUBLISHED_REF is the commit before the push."""
        w = self.work()
        before = git(w.dir, "rev-parse", "HEAD")
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, w.held_sha("Antidepressant_Medications.pdf"))
        w.publish()
        self.assertFails(w, "equals the last one we held in .faa-caci-pdf-shas",
                         GITHUB_ACTIONS="true", PMG_PUBLISHED_REF=before)

    def test_ci_mode_unreadable_ref_with_a_date_fails(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "a" * 64)
        w.publish()
        self.assertFails(w, "cannot read the published version",
                         GITHUB_ACTIONS="true", PMG_PUBLISHED_REF="0" * 40)

    # ======================================================== known-good: each must PASS

    def test_no_field_passes_exactly_as_before(self):
        w = self.work()
        new = w.validate()
        e = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "PMG_PUBLISHED_REF")}
        r = subprocess.run([sys.executable, "scripts/validate_before_guard.py"], cwd=w.dir,
                           capture_output=True, text=True, env=e)
        self.assertEqual(new, (r.returncode, r.stdout + r.stderr))
        self.assertEqual(new[0], 0, new[1])

    def test_no_field_ci_mode_passes_exactly_as_before(self):
        w = self.work()
        before = git(w.dir, "rev-parse", "HEAD")
        out = self.assertPasses(w, GITHUB_ACTIONS="true", PMG_PUBLISHED_REF=before)
        self.assertEqual(len(out.strip().splitlines()), 1, out)

    def test_valid_change_passes(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "a" * 64)
        self.assertPasses(w)
        w.commit("committed, not pushed")          # still checked, still valid
        self.assertPasses(w)

    def test_one_real_word_among_cosmetic_edits_passes(self):
        """Control for the decision-8 test: the normaliser must not swallow a real word."""
        w = self.work()
        def fn(e):
            t = e["faaStatusDescription"].replace("sertraline (Zoloft)", "SERTRALINE (Zoloft)")
            t = t.replace("single agent, if otherwise", "single agent, only if otherwise")
            e["faaStatusDescription"] = t
            e["envelope"]["lastVerified"] = f"{TODAY}T12:00:00Z"
            e["faaWordingChange"] = {"added": TODAY, "page": ANTIDEP}
        w.edit("med-sertraline", fn)
        self.line(w, "med-sertraline", ANTIDEP, "b" * 64)
        self.assertPasses(w)

    def test_valid_wait_time_change_passes(self):
        """The 12/3 Lunesta shape: an unquoted number and preFlightWaitHours changed."""
        w = self.work()
        def fn(e):
            e["faaStatusDescription"] = e["faaStatusDescription"].replace("36 hours", "48 hours")
            e["preFlightWaitHours"] = 48
            e["envelope"]["lastVerified"] = f"{TODAY}T12:00:00Z"
            e["faaWordingChange"] = {"added": TODAY, "page": SLEEP}
        w.edit("med-eszopiclone", fn)
        self.line(w, "med-eszopiclone", SLEEP, "12/10/2026")
        self.assertPasses(w)

    def test_valid_change_in_ci_mode_passes(self):
        w = self.work()
        before = git(w.dir, "rev-parse", "HEAD")
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "a" * 64)
        w.publish()
        # pushed_at arrives as epoch seconds: 2026-12-10T23:59:00Z
        self.assertPasses(w, push_day="1796947140", GITHUB_ACTIONS="true", PMG_PUBLISHED_REF=before)

    def test_published_date_is_not_rechecked_later(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "a" * 64)
        w.publish()
        self.assertPasses(w, push_day=LATER)
        # A later, ordinary edit to the same entry does not disturb the published date.
        w.edit("med-sertraline", lambda e: e.update(category="SSRI antidepressant (test)"))
        self.assertPasses(w, push_day=LATER)

    def test_newer_date_on_published_field_passes(self):
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "a" * 64)
        w.publish()
        w.reword("med-sertraline", ANTIDEP, added=LATER, extra=" And a second FAA change.")
        self.line(w, "med-sertraline", ANTIDEP, "b" * 64, added=LATER)
        self.assertPasses(w, push_day=LATER)

    def test_fifteen_without_note_passes(self):
        w = self.work()
        codes = self._medguide_codes(w, 15)
        for c in codes:
            w.reword(c, MEDGUIDE)
        self.line(w, codes, MEDGUIDE, TODAY)
        self.assertPasses(w)

    def test_bulk_with_ryans_ok_passes(self):
        w = self.work()
        codes = self._medguide_codes(w, 16)
        for c in codes:
            w.reword(c, MEDGUIDE)
        self.line(w, codes, MEDGUIDE, TODAY, bulk="Ryan OK 12/10: 'Yes, all 16' (test)")
        self.assertPasses(w)

    def test_sha_list_updated_in_same_push_passes(self):
        """The content chat takes the watcher's new sha in the SAME push: still passes,
        because the held value is read from the published version."""
        w = self.work()
        w.reword("med-sertraline", ANTIDEP)
        new_sha = "9" * 64
        p = w.dir / ".faa-caci-pdf-shas"
        old = w.held_sha("Antidepressant_Medications.pdf")
        p.write_text(p.read_text().replace(old, new_sha))
        self.line(w, "med-sertraline", ANTIDEP, new_sha)
        self.assertPasses(w)

    def test_watcher_sha_published_first_new_printed_date_passes(self):
        """The way through the trap: the PDF's NEW printed date, when it moved, still passes."""
        w = self.work()
        p = w.dir / ".faa-caci-pdf-shas"
        p.write_text(p.read_text().replace(w.held_sha("Antidepressant_Medications.pdf"), "9" * 64))
        git(w.dir, "add", ".faa-caci-pdf-shas")
        w.publish("watcher sha first")
        w.reword("med-sertraline", ANTIDEP)
        self.line(w, "med-sertraline", ANTIDEP, "12/09/2026")
        self.assertPasses(w)

    # ---- helpers
    def _medguide_codes(self, w, n):
        out = [e["envelope"]["code"] for e in w.meds()
               if e["envelope"].get("sourceURL") == MEDGUIDE and e.get("faaStatusDescription")]
        self.assertGreaterEqual(len(out), n)
        return out[:n]


if __name__ == "__main__":
    unittest.main(verbosity=2)
