#!/usr/bin/env python3
"""Ask the one question every other check here skips: what does the FAA NAME that we do not?

WHY (Ryan 2026-10-05). Every safeguard in this repo iterates OUR data and asks whether each
row is still right. None iterates the FAA's lists and asks what is missing. On 09/30/2026 the
FAA added "orforglipron (Foundayo)" to its Weight Loss Management CACI worksheet; fidelity
passed (we quote none of that drug list), the date checker cannot read PDFs, and nothing
compared the list against ours. A pilot searching "Foundayo" got nothing until a hand sweep
found it. GOTCHAS_VERIFY.md §57 recorded the same blind spot a month earlier (the OTC chart's
AVOID column named nine drugs and we carried four).

WHAT IT READS. A FIXED list, never a search of faa.gov:
  - the FAA's Do Not Issue / Do Not Fly tables (DNI_DNF_tables.pdf)
  - every CACI worksheet PDF our content cites: caci_worksheets.json's sourceURL and
    worksheetURL, plus every FAA PDF a medication entry cites (widened from *CACI* PDFs on
    2026-10-06, when the OTC chart and five FAA drug pages turned out to name 57 drugs we lacked). (Until 2026-10-06 only the
    sourceURL was read, and the arthritis entry's sourceURL is the disposition TABLE, so the
    arthritis WORKSHEET and its 22 drugs were never read; 11 of them were missing.)
  - the AME Guide's own medication pages, and no other page of it (2026-12-28, GUIDE_PAGE below)
  - the detailed drug lists those worksheets send the AME to (DRUG_LISTS below). Added
    2026-10-06: Headache_Migraine.pdf says "Detailed list of migraine medications can be found
    Pharmaceuticals - Migraine Medications", and 8 drugs on that page were absent from our file
    with this check green (rimegepant, zolmitriptan, lasmiditan...).
It pulls drug names the way the FAA writes them: "generic (Brand)" or "generic [Brand]"
anywhere, plus the lowercase bullets on the FAA's drug-list pages (LIST_PAGE below; `bullet_names`
says what it takes from a line). Until 2026-12-23 only the DNI/DNF bullets were read, one word each, and
PAIR stops at a digit, so "guanfacine/Tenex" and "methyldopa" (antihypertensive page), the second name in
"guanabenz, methyldopa" (DNI) and "interferon gamma-1b (Actimmune)" (osteoporosis page) were never seen.
The generic may be capitalised
("Rimegepant (Nurtec)") or tall-man ("ZOLMitriptan (Zomig)"); until 2026-10-06 only lowercase
generics were read, which is how rimegepant was skipped on the migraine worksheet.

WHAT COUNTS AS OURS (changed 2026-10-13, Ryan: "Ok", then "sort out the rest"). A drug the FAA
names must have an entry of its OWN: its genericName, one of its brandNames, or a search_synonyms.json
alias. A mention inside another entry's prose no longer counts. It used to (any of the fields
ReferenceSearchIndex.swift indexes), on the reasoning that search finds it; but the FAA's Do Not Fly
table names carisoprodol (Soma), three of our muscle-relaxant entries quote that line, and a pilot who
added Soma to his medications got no FAA entry at all. The same rule found atropine, benztropine,
triazolam, Fioricet, Fiorinal and Midrin. Switching it surfaced 60 names; the rest were class
headings, worksheet wording, FAA misspellings and salt names, each now in the ignore file with why.

NOT A DRUG. The extraction is deliberately crude ("angiography (CTA)", "blockers (Inderal)"),
so non-drug words live in scripts/faa-additions-ignore.json with a reason. Add a term there
only when it is not a medication, or when we deliberately do not carry it AND say why. An
ignore entry is a decision, not a mute button.

INSTRUMENT DISCIPLINE (GOTCHAS_VERIFY §1, §13): before any result is believed, the DNI text
must contain a known drug, the weight-loss CACI must yield orforglipron, the migraine
worksheet must yield the capitalised "Rimegepant", the migraine drug list must yield the
tall-man "ZOLMitriptan", and the bullet reader must read BULLET_SAMPLE exactly (fixed lines, not a live
page, so an ordinary FAA edit or one failed download never stops the whole check). A self-test then
removes orforglipron from our side and requires the check to flag it. Any control failing
exits 2 (broken instrument), never 0 or 1.

EXIT CODES: 0 nothing missing · 1 names missing (report written) · 2 could not verify
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORE = ROOT / "scripts" / "faa-additions-ignore.json"
DNI_URL = "https://www.faa.gov/ame_guide/media/DNI_DNF_tables.pdf"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
DNI_CONTROL = "diphenhydramine"
PROSE_CONTROL = "carisoprodol"
CACI_CONTROL = ("CACI_weight_loss_management.pdf", "orforglipron")
CASE_CONTROLS = (("Headache_Migraine.pdf", "rimegepant"), ("Migraine_Medication.pdf", "zolmitriptan"))
DRUG_LISTS = ["https://www.faa.gov/ame_guide/media/Migraine_Medication.pdf",
              # The FAA's list for the biologic/targeted drugs on the arthritis, colitis and EoE
              # worksheets; it also names 11 drugs no worksheet does (added 2026-10-06).
              "https://www.faa.gov/ame_guide/media/Biologics_Biosimilars_Non-Biologics.pdf",
              # The whole AME Guide, but ONLY its medication pages (GUIDE_PAGE). On 2026-12-23 two entries
              # began citing this 958-page file, so the 12/28 run read all of it as a drug list and mailed 340
              # "drugs" ("birth", "arrest report"). Its medication pages also cover the FAA pages that are
              # web pages, not PDFs, and the eye, glaucoma and COVID pages nothing here had ever read.
              "https://www.faa.gov/ame_guide/media/ame_guide.pdf"]
GUIDE = "ame_guide.pdf"
GUIDE_PAGE = re.compile(r"PHARMACEUTICAL\s+CONSIDERATIONS")
GUIDE_CONTROL = "bimatoprost"   # Glaucoma and Ocular Hypertension Medications, bulleted there only

PAIR = re.compile(r"\b([A-Za-z][A-Za-z\-]{3,}(?: [A-Za-z][A-Za-z\-]{3,})?)\s*\*?\s*[\(\[]\s*([A-Z][A-Za-z0-9\- ]{1,30})")
# Bullets on the FAA's own drug lists (2026-12-23). Worksheets and disposition tables are left out: their
# lowercase bullets are sentences ("history in Block 60"), and their drugs are read by PAIR.
LIST_PAGE = re.compile(r"Medication|Pharm|diabetesmeds|DNI_DNF|Biologics|Vaccines")
BULLET_LINE = re.compile(r"(?m)^\s*(?:•|▪|ᴓ|\uf0fc|o|-)\s+([a-z].*)$")
# The route or form after a name ("azelastine nasal spray"), or a table cell: not the name.
FORM_WORDS = re.compile(r"(?: (?:ophthalmic|nasal|spray|oral|topical|none|er|sr|xr|xl|ir|la|tablets?|capsules?|injections?|"
                        r"patch(?:es)?|drops|solution|cream|gel|(?:extended|immediate|sustained)[- ]release))+$")
# How the FAA writes them on the pages read 2026-12-23, and what must come out.
BULLET_SAMPLE = ("""• guanfacine/Tenex
     • interferon gamma-1b (Actimmune)
o guanabenz, methyldopa
• nitrates (nitroglycerin, isosorbide dinitrate [Imdur])
• ergotamine + caffeine (Wigraine)
• azelastine nasal spray (Astepro)
- gliclazide (Diamicron) - International
• nicotine 48 hours""",
                 {"guanfacine", "tenex", "interferon gamma-1b", "guanabenz", "methyldopa", "nitrates", "ergotamine",
                  "azelastine", "gliclazide", "nicotine"})
ACRONYM = re.compile(r"^[A-Z0-9]{2,6}\b")
# Brands (added 2026-11-28, Hub 11/23 finding): PAIR keys on the generic before the parenthesis, so a brand
# we lacked (Sarafem for fluoxetine, Qbrelis, Isoptin SR, Covera HS) never surfaced. Read the WHOLE
# parenthetical, split it into names, and require each capitalised brand to be one of our names too.
PAREN = re.compile(r"\b([A-Za-z][A-Za-z\-]{3,})\s*\*?\s*[\(\[]([^\)\]\n]{1,90})[\)\]]")
BRAND_SPLIT = re.compile(r",|;|/|\band\b|\bor\b")
BRAND_OK = re.compile(r"^[A-Z][A-Za-z\-]+(?: [A-Z][A-Za-z\-]*)?$")
SEARCHED = ("genericName",)


def fetch_text(url: str, tmp: Path) -> str | None:
    dest = tmp / re.sub(r"[^A-Za-z0-9.]+", "_", url.rsplit("/", 1)[-1])
    r = subprocess.run(["curl", "-sSL", "--fail", "--max-time", "60", "-A", UA, "-o", str(dest), url],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        from pypdf import PdfReader
    except ImportError:
        print("❌ pypdf is required: pip install pypdf")
        sys.exit(2)
    try:
        pages = [(p.extract_text() or "") for p in PdfReader(str(dest)).pages]
        if url.rsplit("/", 1)[-1] == GUIDE:
            pages = [p for p in pages if GUIDE_PAGE.search(p)]
        return "\n".join(pages)
    except Exception as ex:  # noqa: BLE001
        print(f"  could not read {url}: {ex}")
        return None


def bullet_names(text: str) -> set[str]:
    """The names on lowercase bullets: "guanfacine/Tenex" and "guanabenz, methyldopa" are two each, "interferon
    gamma-1b (Actimmune)" is one, digits included. Of a combination ("a + b") the first drug, of a sentence its
    first word: enough to put a new one in front of a person."""
    out = set()
    for m in BULLET_LINE.finditer(text):
        line = m.group(1)
        while (cut := re.sub(r"[\(\[][^\(\)\[\]]*(?:[\)\]]|$)", " ", line)) != line:   # brands, brackets inside brackets too
            line = cut
        line = re.split(r" [-–—] |:| \d|\+", line)[0]   # "gliclazide - International", "nicotine 48 hours"
        for part in re.split(r"[,;/]", line):
            name = FORM_WORDS.sub("", " ".join(part.split()).strip(" .*-").lower())
            if len(name.split()) > 3:
                name = name.split()[0]
            if len(name) >= 5:
                out.add(name)
    return out


def candidates(text: str, bullets: bool) -> set[str]:
    out = set()
    for m in PAIR.finditer(text):
        if not ACRONYM.match(m.group(2)):
            out.add(m.group(1).strip().lower())
    if bullets:
        out |= bullet_names(text)
    return out


def brand_candidates(text: str, generics: set[str]) -> set[str]:
    """Brands the FAA writes in parentheses right after a generic we carry, e.g. "fluoxetine (Prozac, Sarafem)".
    Gated on the generic so condition words in parentheses ("Headache (Cluster)") are never read as brands."""
    out = set()
    for m in PAREN.finditer(text):
        if m.group(1).lower() not in generics:
            continue
        for part in BRAND_SPLIT.split(m.group(2)):
            b = " ".join(part.split()).strip(" .*")
            if BRAND_OK.match(b) and not ACRONYM.match(b) and b.lower() not in BRAND_STOP:
                out.add(b.lower())
    return out


BRAND_STOP = {"updated", "see", "note", "oral", "tablet", "tablets", "injection", "injectable", "generic", "brand"}


def squash(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def our_text(meds: list[dict] | None = None) -> str:
    parts = []
    for e in meds if meds is not None else json.loads((ROOT / "v1" / "medications.json").read_text()):
        parts += [str(e.get(f) or "") for f in SEARCHED]
        parts += e.get("brandNames") or []
    syn = json.loads((ROOT / "v1" / "search_synonyms.json").read_text())
    for s in syn.get("entries", []):
        # Aliases only (2026-10-13). `expandsTo` is where an alias POINTS, not an entry: the medication
        # class lists name every drug in the class, so counting them read carisoprodol as carried even
        # with its own entry removed (the self-test below caught it the day the lists were added).
        parts += s.get("aliases", [])
    return " \n ".join(parts).lower()


def names_only(meds: list[dict]) -> str:
    """Every entry's own names: genericName and brands. What a medication-list match keys on."""
    return " \n ".join(" | ".join([m["genericName"]] + (m.get("brandNames") or [])) for m in meds).lower()


def covered(name: str, ours: str) -> bool:
    return re.search(r"(?<![a-z])" + re.escape(name) + r"(?![a-z])", ours) is not None


MEDGUIDE = ROOT / ".fidelity-pinned" / "faa-medguide-v1.json"
MEDGUIDE_CONTROL = "ibuprofen"
BRAND_CONTROL = "sarafem"


def medguide_rows() -> list[tuple[str, list[str]]]:
    """The pinned MedGuide table (a Tableau page, so no PDF to read): each Pilot row's generic and brand names.

    Added 2026-10-07: 206 of its 301 rows were missing and no list here could see them, because the
    10/5 rewrite only touched entries we already had. Stricter than the PDF lists: a row counts only if one
    of its names is an entry's genericName or brand, or the row's own spelling sits in a "MedGuide lists it
    as:" line (the FAA misspells two: amlexonox, lapase). A drug merely mentioned in some other entry's
    prose does not count.
    """
    out = []
    for r in json.loads(MEDGUIDE.read_text())["rows"]:
        d = r["drugs"]
        g = d.split("Generic:")[1].split("Brand Name:")[0].strip()
        b = d.split("Brand Name:")[1].strip() if "Brand Name:" in d else ""
        names = []
        # synonyms split on ";" only: a combination counts as a whole name or by its brand, never because
        # one ingredient has an entry (that rule read Excedrin as covered by acetaminophen)
        for x in re.split(r";|:", g) + b.split(";"):
            x = re.sub(r"\s+", " ", re.sub(r"\[.*?\]|\(.*?\)", "", x)).strip().lower()
            if len(x) > 2 and x not in ("any combination of", "no brand"):
                names.append(x)
        out.append((g, names))
    return out


def medguide_missing(meds: list[dict]) -> list[str]:
    names = " \n ".join(" | ".join([m["genericName"]] + (m.get("brandNames") or [])) for m in meds).lower()
    listed = " \n ".join(l for m in meds for l in m.get("faaStatusDescription", "").split("\n")
                         if l.startswith("MedGuide lists it as:")).lower()
    miss = []
    for g, ns in medguide_rows():
        hit = any(covered(n, names) for n in ns) or g.lower() in listed
        if not hit:
            miss.append(g)
    return miss


def main() -> int:
    if bullet_names(BULLET_SAMPLE[0]) != BULLET_SAMPLE[1]:
        print(f"❌ CONTROL FAILED: the bullet reader reads {sorted(bullet_names(BULLET_SAMPLE[0]) ^ BULLET_SAMPLE[1])} wrong.")
        return 2
    ignore = json.loads(IGNORE.read_text()).get("terms", {})
    caci = json.loads((ROOT / "v1" / "caci_worksheets.json").read_text())
    cited = set()
    for e in caci:
        cited |= {e["envelope"]["sourceURL"], e.get("worksheetURL") or ""}
    for e in json.loads((ROOT / "v1" / "medications.json").read_text()):
        # Every FAA PDF a medication entry cites, not only *CACI* ones (widened 2026-10-06, Ryan: "do
        # all"): the OTC chart, allergy, diabetes, cholesterol, osteoporosis and smoking pages each named
        # drugs we lacked. Still a FIXED list built from our own citations, never a search of faa.gov.
        for u in [e["envelope"].get("sourceURL") or ""] + [l.get("url", "") for l in e.get("links") or []]:
            if "faa.gov/" in u:
                cited.add(u)
    caci_urls = sorted({u for u in cited if u.lower().endswith(".pdf")} | set(DRUG_LISTS))
    found: dict[str, set[str]] = {}
    brands: dict[str, set[str]] = {}
    generics = {m["genericName"].lower() for m in json.loads((ROOT / "v1" / "medications.json").read_text())}
    unreadable = []
    with tempfile.TemporaryDirectory() as tmp:
        for url in [DNI_URL] + caci_urls:
            text = fetch_text(url, Path(tmp))
            if text is None:
                unreadable.append(url)
                continue
            name = url.rsplit("/", 1)[-1]
            if url == DNI_URL and DNI_CONTROL not in text.lower():
                print(f"❌ CONTROL FAILED: '{DNI_CONTROL}' not read from {url}. Extraction is broken.")
                return 2
            got = candidates(text, bullets=name == GUIDE or bool(LIST_PAGE.search(name)))
            if name == GUIDE and GUIDE_CONTROL not in got:
                print(f"❌ CONTROL FAILED: '{GUIDE_CONTROL}' not read from the guide's medication pages.")
                return 2
            if name == CACI_CONTROL[0] and CACI_CONTROL[1] not in got:
                print(f"❌ CONTROL FAILED: '{CACI_CONTROL[1]}' not extracted from {name}.")
                return 2
            for doc, drug in CASE_CONTROLS:
                if name == doc and drug not in got:
                    print(f"❌ CONTROL FAILED: '{drug}' not extracted from {name} (capitalised name).")
                    return 2
            for c in got:
                found.setdefault(c, set()).add(name)
            for b in brand_candidates(text, generics):
                brands.setdefault(b, set()).add(name)
    if DNI_URL in unreadable or len(unreadable) == len(caci_urls) + 1:
        print(f"Could not read the FAA lists ({len(unreadable)} unreadable). Not a finding.")
        return 2

    ours = our_text()
    # NEGATIVE CONTROL: with orforglipron removed from our side, it must be reported.
    if "orforglipron" not in found or covered("orforglipron", ours.replace("orforglipron", "x")):
        print("❌ SELF-TEST FAILED: removing orforglipron from our names did not uncover it.")
        return 2

    missing = {n: srcs for n, srcs in found.items() if n not in ignore and not covered(n, ours)}
    # NEGATIVE CONTROL (brands): Sarafem must be READ from the FAA lists, and with it removed from our
    # names it must come back as missing.
    if BRAND_CONTROL not in brands or covered(BRAND_CONTROL, ours.replace(BRAND_CONTROL, "x")):
        print(f"❌ SELF-TEST FAILED: brand '{BRAND_CONTROL}' not read, or not uncovered when removed.")
        return 2
    squashed = {squash(x) for x in re.split(r"\s*\n\s*|\s*\|\s*", ours) if x}
    for b, srcs in brands.items():
        # Spelling variants count (FAA "ChlorTrimeton" / "Chlor- Trimeton" vs our "Chlor-Trimeton").
        if b not in ignore and b not in found and not covered(b, ours) and squash(b) not in squashed:
            missing[f"{b} (brand)"] = srcs
    meds = json.loads((ROOT / "v1" / "medications.json").read_text())
    # NEGATIVE CONTROL (2026-10-13): a drug that survives only as a mention in ANOTHER entry's prose must
    # be reported. carisoprodol is quoted in three muscle-relaxant entries; with its own entry gone it
    # has to come back as missing, or the rule has slipped back to counting prose.
    without = [m for m in meds if m["genericName"] != PROSE_CONTROL]
    still_in_prose = any(PROSE_CONTROL in (m.get("faaStatusDescription") or "") for m in without)
    if not still_in_prose or covered(PROSE_CONTROL, our_text(without)) or not covered(PROSE_CONTROL, our_text(meds)):
        print(f"❌ SELF-TEST FAILED: removing the {PROSE_CONTROL} entry did not uncover it.")
        return 2
    # NEGATIVE CONTROL (bullets, 2026-12-23): both must come back as missing once their own entries are gone.
    for drug in ("guanfacine", "interferon gamma-1b"):
        if covered(drug, our_text([m for m in meds if m["genericName"] != drug])):
            print(f"❌ SELF-TEST FAILED: removing the {drug} entry did not uncover it.")
            return 2
    if not any(MEDGUIDE_CONTROL in ns for _, ns in medguide_rows()):
        print(f"❌ CONTROL FAILED: '{MEDGUIDE_CONTROL}' not read from the pinned MedGuide table.")
        return 2
    # NEGATIVE CONTROL: with ibuprofen's entry gone, its MedGuide row must be reported.
    if "ibuprofen" not in medguide_missing([m for m in meds if m["genericName"] != "ibuprofen"]):
        print("❌ SELF-TEST FAILED: removing the ibuprofen entry did not uncover its MedGuide row.")
        return 2
    for g in medguide_missing(meds):
        if g.lower() not in ignore:
            missing.setdefault(g.lower(), set()).add("FAA MedGuide (pinned table)")
    stale = sorted(t for t in ignore if t not in found and t not in brands)
    print(f"read {2 + len(caci_urls) - len(unreadable)} FAA lists (incl. the pinned MedGuide table), {len(found)} names, "
          f"{len(missing)} not in our medication file")
    for n in sorted(missing):
        print(f"   {n:30s} {', '.join(sorted(missing[n]))}")
    if stale:
        print(f"note: {len(stale)} ignore term(s) no longer appear in any FAA list: {', '.join(stale)}")
    if unreadable:
        print(f"note: {len(unreadable)} list(s) unreadable this run: {', '.join(unreadable)}")
    if not missing:
        print("✅ every drug the FAA names in these lists has an entry of its own in our medication file.")
        return 0
    lines = [f"- `{n}` (named in {', '.join(sorted(missing[n]))})" for n in sorted(missing)]
    Path("faa-additions-report.md").write_text(
        f"# Drugs the FAA names that our medication file does not\n\n"
        f"{len(missing)} name(s) appear on the FAA's Do Not Issue / Do Not Fly tables or a CACI "
        f"worksheet and have no entry of their own in `v1/medications.json` (a mention inside another entry does not count).\n\n"
        + "\n".join(lines)
        + "\n\n## What to do\n\nFor each: add an entry quoting the FAA document that names it, or, if it "
          "is not a medication or we deliberately do not carry it, add it to "
          "`scripts/faa-additions-ignore.json` with the reason.\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
