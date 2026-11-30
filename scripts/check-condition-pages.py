#!/usr/bin/env python3
"""Re-check the FAA text on the public condition pages against the FAA's live documents.

WHY (2026-11-29, Ryan: "Do it now and publish now", the ADHD page). /faa-conditions/<slug>.html shows whole FAA
documents word for word (condition-pages/<slug>.json, built by gen_faa_pages.py). Hosting the FAA's text is an
exception to "link, don't host" (docs repo CONTENT_PIPELINE2.md, "Public condition pages"), so the copy has to stay
the FAA's copy. The FAA rewrote four of these ADHD documents on 2026-11-18; a page that kept the old wording would
be putting old words in the FAA's mouth. check-content-fidelity.py reads only v1/ and never sees these pages.

For every block of every page, with every FAA document downloaded fresh (a new, empty cache):
  1. ON ITS SOURCE. Every line the page shows (headings, paragraphs, list items, link titles, the FAA's own date
     line) is on the ONE FAA document the block links to. Matching folds case, curly quotes, dashes and whitespace
     (check-content-fidelity.py's norm()), plus one rule: a hyphen that ends a PDF line ("personal/self-" then
     "statement") is rejoined, on both sides of the comparison.
  2. IN THE FAA'S ORDER. The lines appear in the order the FAA document has them.
  3. NOTHING LEFT OFF. Remove every line the page shows from the FAA document's text; only bullet marks, punctuation
     and the FAA's "(PDF)" labels may remain. PDFs are read with pdfplumber extract_text() ONLY: the fidelity check's
     fetch() also appends extract_tables() text, which repeats any boxed passage (GOTCHAS_CONTENT §26). A line that is
     only a bullet mark is dropped first (drop_bullet_lines: a hollow bullet prints between a two-line item's lines). A web page is
     read from the end of its <h1> to its "Last updated" line, and coverFrom/coverTo must be the first and last text
     of that stretch.
  4. LIST STRUCTURE. Numbered and lettered siblings run 1, 2, 3 / a, b, c / A, B, C from the start, so an item moved
     under the wrong parent is caught.
  5. THE FAA'S BOLD AND LINKS. A {b}...{/b} span must be bold in the PDF; a {a:URL}...{/a} span must be one of the
     PDF's own link targets. On a web page block, every link title equals the FAA's link text for that URL, every
     FAA PDF link is listed, and a link's "on" block copies that same URL.
     Web page blocks with links inside the FAA's sentences (2026-11-29, the sleep apnea page): a {a:URL} span must
     be one of the page's own links and its words the FAA's link text for that URL; a {b} span must be inside the
     page's <strong>; every link on the page (PDF or not) is shown, as a link title or an inline span; and every
     <strong> run on the page is shown bold (a {b} span or a heading). Web page markup is written by hand
     (condition_page_markup.py reads PDFs only), so this is what proves it.
  6. LINKS ANSWER. Every FAA URL the page shows answers 200 (a PDF link answers a PDF). mailto links are skipped.
     Links to other sites that the FAA's own text carries (aasm.org answers automated requests with 403; YouTube)
     are not fetched; they are named in the details.
  7. OUR OWN WORDS. No em dash anywhere in the file; no en dash or "--" in the title, description, h1, lead or
     citations (a block label may carry the FAA's en dash only when it is the FAA's own link title); none of the
     comparison or advice words in OWN_BANNED in any of our wording.

usage:
  check-condition-pages.py [--cache NEW_DIR] [--file condition-pages/<slug>.json ...]
  check-condition-pages.py --selftest

Exit 0: every page is clean.
Exit 1: a FINDING, written to condition-pages-report.md (findings first, then "## Details") for file-finding.sh.
Exit 2: the INSTRUMENT could not run: a source unreachable or unreadable, a data file malformed, the cache not new,
        or the script itself failed. Never a finding.
"""
import argparse
import html
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import traceback
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "condition-pages"
REPORT = ROOT / "condition-pages-report.md"

_argv, sys.argv = sys.argv, [sys.argv[0]]
_spec = importlib.util.spec_from_file_location("cf", ROOT / "scripts" / "check-content-fidelity.py")
cf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cf)
sys.argv = _argv

OWN_BANNED = ["instead", "stricter", "easier", "harder", "better", "worse", "faster", "slower", "than the",
              "should", "recommend", "you need", "you must", "qualify", "eligible", "disqualif", "pass", "fail"]
FURNITURE = {"pdf", "o"}   # "(PDF)" link labels; "o" is how pdfplumber reads a hollow-circle bullet
MARK = re.compile(r"\{b\}|\{/b\}|\{a:[^}]*\}|\{/a\}")
MARKER = re.compile(r"^(\d{1,2}|[a-z]|[A-Z])\.\s")


class Malformed(Exception):
    pass


def plain(s: str) -> str:
    return MARK.sub("", s)


def fold(s: str) -> str:
    """check-content-fidelity's norm(), plus: rejoin a hyphen that ended a line ("self- statement")."""
    return re.sub(r"(?<=[a-z0-9])- (?=[a-z0-9])", "-", cf.norm(s))


def locate(unit: str, hay: str, start: int = 0):
    """(folded form found, position) of `unit` in `hay` at or after start, else (None, -1)."""
    n = fold(plain(unit))
    for v in (n, n.rstrip(" .,;:")):
        if v:
            k = hay.find(v, start)
            if k >= 0:
                return v, k
    return None, -1


def units_of(nodes):
    for nd in nodes:
        if "h" in nd:
            yield nd["h"]
        elif "p" in nd:
            yield nd["p"]
        elif "links" in nd:
            for ln in nd["links"]:
                yield ln["t"]
        elif "list" in nd:
            for it in nd["items"]:
                if isinstance(it, str):
                    yield it
                else:
                    yield it["text"]
                    yield from units_of(it.get("sub", []))
        elif "table" in nd:   # a small table inside a copied document: every cell, row by row
            for row in nd["table"]:
                yield from row
        else:
            raise Malformed(f"unknown node {sorted(nd)}")


def links_of(nodes):
    for nd in nodes:
        if "links" in nd:
            yield from nd["links"]
        elif "list" in nd:
            for it in nd["items"]:
                if not isinstance(it, str):
                    yield from links_of(it.get("sub", []))


def lists_of(nodes):
    for nd in nodes:
        if "list" in nd:
            yield nd
            for it in nd["items"]:
                if not isinstance(it, str):
                    yield from lists_of(it.get("sub", []))


def spans(s: str):
    """[(kind, value, text)] for every {b} and {a:URL} span in one string."""
    out = []
    for m in re.finditer(r"\{b\}(.*?)\{/b\}", s, re.S):
        out.append(("b", None, plain(m.group(1))))
    for m in re.finditer(r"\{a:([^}]*)\}(.*?)\{/a\}", s, re.S):
        out.append(("a", m.group(1), plain(m.group(2))))
    return out


def structure(block):
    """Sibling markers must run 1,2,3 / a,b,c / A,B,C from the start."""
    f = []
    for lst in lists_of(block["content"]):
        marks = []
        for it in lst["items"]:
            t = plain(it if isinstance(it, str) else it["text"])
            m = MARKER.match(t)
            marks.append(m.group(1) if m else None)
        if not any(marks):
            continue
        if not all(marks):
            f.append(f"a list mixes numbered and unnumbered items: {marks}")
            continue
        first = marks[0]
        seq = ([str(i) for i in range(1, 100)] if first.isdigit() else
               [chr(c) for c in range(ord("a"), ord("z") + 1)] if first.islower() else
               [chr(c) for c in range(ord("A"), ord("Z") + 1)])
        if marks != seq[:len(marks)]:
            f.append(f"list markers out of sequence (an item under the wrong parent?): {marks}")
    return f


def check_block(block: dict, hay: str, pdf=None):
    """(findings, details) for one block against its source text `hay` (already folded and cut to the region).
    pdf: {"bold": folded text of the PDF's bold words in order, "uris": set of link targets} for PDF blocks."""
    findings, details = [], []
    units = list(units_of(block["content"]))
    if block.get("coverFrom"):
        a, b = fold(block["coverFrom"]), fold(block["coverTo"])
        if not hay.startswith(a) or not hay.endswith(b):
            findings.append(f"the FAA page's content no longer runs from \"{block['coverFrom']}\" to \"{block['coverTo']}\"")
            return findings, details
    missing, found, order = [], [], []
    pos = 0
    for u in units:
        v, k = locate(u, hay, pos)
        if v is not None:
            found.append(v); pos = k + len(v); continue
        v, k = locate(u, hay, 0)
        if v is None:
            missing.append(plain(u))
        else:
            found.append(v); order.append(plain(u))
    if block["kind"] == "page":   # the web page's date line is page furniture, after the content
        v, k = locate(block["dateText"], hay, 0)
        if v is None:
            missing.append(block["dateText"])
        else:
            found.append(v)
    for u in missing:
        findings.append(f"NOT ON ITS SOURCE: \"{u[:160]}\"")
    for u in order:
        findings.append(f"OUT OF THE FAA'S ORDER: \"{u[:160]}\"")
    rest = hay
    for v in sorted(found, key=len, reverse=True):
        rest = rest.replace(v, " | ", 1)
    words = [w for w in re.findall(r"[a-z0-9]+", rest) if w not in FURNITURE]
    if words:
        left = re.sub(r"\s+", " ", rest).strip()
        findings.append(f"THE FAA DOCUMENT SAYS MORE THAN THE PAGE SHOWS ({len(words)} words left over): \"{left[:300]}\"")
    findings += structure(block)
    nb = na = 0
    for u in units:
        for kind, val, txt in spans(u):
            if kind == "b":
                nb += 1
                if pdf is None or fold(txt).rstrip(" .,;:") not in pdf["bold"]:
                    findings.append(f"marked bold but not bold in the FAA document: \"{txt[:120]}\"")
            else:
                na += 1
                if pdf is None or val not in pdf["uris"]:
                    findings.append(f"linked to {val}, which is not one of the FAA document's own links: \"{txt[:120]}\"")
    details.append(f"{len(units)} lines checked, {len(missing)} not on the source, {len(order)} out of order, "
                   f"{len(words)} FAA words left over, {nb} bold spans, {na} links")
    return findings, details


def download(url: str, work: Path, name: str):
    out = work / name
    r = subprocess.run(["curl", "-sL", "-A", cf.UA, "--max-time", "60", "-o", str(out),
                        "-w", "%{http_code} %{content_type}", url], capture_output=True, text=True)
    if r.returncode != 0:
        return None, None, None
    code, _, ctype = r.stdout.partition(" ")
    return code, ctype, out


BULLET_ONLY = re.compile(r"^\s*[o\u2022\u25aa\u25e6\uf0a7\uf0b7]\s*$")   # o, bullet, squares, Wingdings bullets


def drop_bullet_lines(text: str) -> str:
    """Drop lines that are only a bullet mark. pdfplumber prints a hollow "o" bullet a few points below its text, so
    in a two-line item it lands BETWEEN the item's lines (sleep apnea Spec Sheet A, 2026-11-29: "...treating
    physician o indicating that..."). A bullet-only line carries no FAA word, so nothing the FAA says is hidden."""
    return "\n".join(ln for ln in text.split("\n") if not BULLET_ONLY.match(ln))


def read_pdf(path: Path):
    import pdfplumber
    text, bold, uris = [], [], set()
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text.append(drop_bullet_lines(page.extract_text() or ""))
            for w in page.extract_words(extra_attrs=["fontname"], use_text_flow=True):
                if "bold" in w["fontname"].lower():
                    bold.append(w["text"])
            for h in page.hyperlinks or []:
                if h.get("uri"):
                    uris.add(h["uri"])
    return fold(" ".join(text)), {"bold": fold(" ".join(bold)), "uris": uris}


def read_page(path: Path):
    """(folded text from after the <h1> to the end of the "Last updated" line, the page's links and bold):
    {"texts": {href: {folded link texts, "(pdf)" dropped}}, "uris": every href, "bold": folded <strong> text,
     "bold_runs": each <strong> run, folded}."""
    t = path.read_text(encoding="utf-8", errors="replace")
    art = re.search(r"<article\b", t)          # the site banner has an <h1> of its own; start at the article's
    h1 = re.search(r"</h1>", t[art.end():]) if art else None
    start = art.end() + h1.end() if h1 else 0
    lu = re.search(r"Last updated:[^<]*", t[start:]) if h1 else None
    if not h1 or not lu:
        raise Malformed("FAA page has no <article> <h1> or no \"Last updated\" line")
    region = t[start:start + lu.end()]
    return fold(region), page_markup(region)


def page_markup(region: str):
    """The links and bold of an FAA web page's content (see read_page)."""
    texts = {}
    for href, inner in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', region, re.S | re.I):
        href = html.unescape(href)
        if href.startswith(("mailto:", "#")):
            continue
        u = href if href.startswith("http") else "https://www.faa.gov" + href
        texts.setdefault(u, set()).add(fold(html.unescape(re.sub(r"<[^>]+>", "", inner))).replace("(pdf)", "").strip())
    runs = [fold(html.unescape(re.sub(r"<[^>]+>", "", x)))
            for _, x in re.findall(r"<(strong|b)\b[^>]*>(.*?)</\1>", region, re.S | re.I)]
    runs = [r for r in runs if re.search(r"[a-z0-9]", r)]
    return {"texts": texts, "uris": set(texts), "bold": " ".join(runs), "bold_runs": runs}


def page_links_and_bold(block: dict, pg: dict):
    """Findings for a web page block's links and bold against the FAA page's own (rule 5)."""
    f = []
    units = list(units_of(block["content"]))
    inline = [(val, txt) for u in units for kind, val, txt in spans(u) if kind == "a"]
    for ln in links_of(block["content"]):
        want = pg["texts"].get(ln["u"])
        if want is None:
            f.append(f"the FAA page does not link {ln['u']} (\"{ln['t']}\")")
        elif fold(ln["t"]) not in want:
            f.append(f"link title \"{ln['t']}\" is not the FAA's text for {ln['u']} (\"{' / '.join(sorted(want))}\")")
    for val, txt in inline:   # a URL the page does not link at all is already a finding in check_block
        want = pg["texts"].get(val)
        if want and fold(txt) not in want:
            f.append(f"the linked words \"{txt}\" are not the FAA's link text for {val} (\"{' / '.join(sorted(want))}\")")
    listed = {ln["u"] for ln in links_of(block["content"])} | {val for val, _ in inline}
    for u in sorted(set(pg["texts"]) - listed):
        f.append(f"the FAA page links {u}, which our page does not list")
    shown_bold = " | ".join([fold(t) for u in units for kind, _, t in spans(u) if kind == "b"]
                            + [fold(plain(nd["h"])) for nd in block["content"] if "h" in nd])
    for r in pg["bold_runs"]:
        if r.strip(" .,;:") not in shown_bold:
            f.append(f"the FAA sets \"{r}\" in bold and the page does not")
    return f


DATE_FORMS = [(re.compile(r"(\d{2})/(\d{2})/(\d{4})"), lambda m: f"{m[3]}-{m[1]}-{m[2]}"),
              (re.compile(r"([A-Z][a-z]+ \d{1,2}, \d{4})"),
               lambda m: datetime.strptime(m[1], "%B %d, %Y").date().isoformat())]


def date_of(text: str):
    for rx, f in DATE_FORMS:
        m = rx.search(text)
        if m:
            return f(m)
    return None


def validate(page: dict):
    """Raise Malformed for data the check cannot judge. Returns {url: block id}."""
    for k in ("slug", "name", "title", "description", "h1", "lead", "checked", "blocks"):
        if not page.get(k):
            raise Malformed(f"missing {k}")
    date.fromisoformat(page["checked"][:10])
    ids = [b.get("id") for b in page["blocks"]]
    if len(set(ids)) != len(ids) or not all(ids):
        raise Malformed("block ids missing or repeated")
    urls = {b["url"]: b["id"] for b in page["blocks"]}
    for b in page["blocks"]:
        for k in ("label", "cite", "url", "kind", "date", "dateText", "content"):
            if not b.get(k):
                raise Malformed(f"block {b['id']}: missing {k}")
        if b["kind"] not in ("pdf", "page"):
            raise Malformed(f"block {b['id']}: kind must be pdf or page")
        if not b["url"].startswith("https://www.faa.gov/"):
            raise Malformed(f"block {b['id']}: url is not an https://www.faa.gov/ address")
        has_cover = "coverFrom" in b or "coverTo" in b
        if b["kind"] == "page" and not (b.get("coverFrom") and b.get("coverTo")):
            raise Malformed(f"block {b['id']}: a web page block needs coverFrom and coverTo")
        if b["kind"] == "pdf" and has_cover:
            raise Malformed(f"block {b['id']}: coverFrom/coverTo apply only to web page blocks")
        date.fromisoformat(b["date"])
        if date_of(b["dateText"]) is None:
            raise Malformed(f"block {b['id']}: cannot read a date in \"{b['dateText']}\"")
        for u in units_of(b["content"]):
            if u.count("{b}") != u.count("{/b}") or u.count("{a:") != u.count("{/a}"):
                raise Malformed(f"block {b['id']}: unbalanced markup in \"{u[:80]}\"")
        for ln in links_of(b["content"]):
            if ln.get("on") and ln["on"] not in urls.values():
                raise Malformed(f"block {b['id']}: link \"on\" names no block: {ln['on']}")
    return urls


def own_words(page: dict, faa_titles=()):
    f = []
    if "—" in json.dumps(page, ensure_ascii=False):
        f.append("an em dash is in the page data")
    about = page.get("about") or {}
    strict = ([("title", page["title"]), ("description", page["description"]), ("h1", page["h1"]),
               ("lead", page["lead"]), ("name", page["name"]), ("about", about.get("name", ""))]
              + [(f"cite {b['id']}", b["cite"]) for b in page["blocks"]])
    for where, s in strict:
        if "–" in s or "--" in s:
            f.append(f"our own wording ({where}) uses a dash: \"{s}\"")
    for b in page["blocks"]:
        if ("–" in b["label"] or "--" in b["label"]) and b["label"] not in faa_titles:
            f.append(f"block label uses a dash and is not the FAA's own link title: \"{b['label']}\"")
    for where, s in strict + [(f"label {b['id']}", b["label"]) for b in page["blocks"]]:
        low = s.lower()
        for w in OWN_BANNED:
            if re.search(r"\b" + re.escape(w), low):
                f.append(f"our own wording ({where}) uses \"{w}\": \"{s}\"")
    return f


def run(files, cache: Path) -> int:
    findings, details, broken = [], [], []
    for path in files:
        try:
            page = json.loads(Path(path).read_text(encoding="utf-8"))
            urls = validate(page)
        except Exception as ex:
            broken.append(f"{path}: malformed ({ex})")
            continue
        slug = page["slug"]
        work = Path(tempfile.mkdtemp(dir=cache))
        shown, faa_titles = set(), set()
        for b in page["blocks"]:
            shown.add(b["url"])
            for u in units_of(b["content"]):
                shown.update(val for kind, val, _ in spans(u) if kind == "a")
            for ln in links_of(b["content"]):
                shown.add(ln["u"]); faa_titles.add(ln["t"])
                if ln.get("on") and urls.get(ln["u"]) != ln["on"]:
                    findings.append(f"{slug}/{b['id']}: \"{ln['t']}\" says it is copied on this page as #{ln['on']}, "
                                    f"but that block copies a different document")
            if date_of(b["dateText"]) != b["date"]:
                findings.append(f"{slug}/{b['id']}: date {b['date']} does not match the FAA's \"{b['dateText']}\"")
            code, ctype, f = download(b["url"], work, b["id"] + (".pdf" if b["kind"] == "pdf" else ".html"))
            if code != "200" or f is None or not f.exists() or f.stat().st_size == 0:
                broken.append(f"{slug}/{b['id']}: could not fetch {b['url']} ({code})")
                continue
            try:
                if b["kind"] == "pdf":
                    if f.read_bytes()[:5] != b"%PDF-":
                        findings.append(f"{slug}/{b['id']}: {b['url']} no longer serves a PDF ({ctype})")
                        continue
                    hay, pdf = read_pdf(f)
                    fl, d = check_block(b, hay, pdf)
                else:
                    hay, pg = read_page(f)
                    fl, d = check_block(b, hay, pg)
                    fl += page_links_and_bold(b, pg)
            except Malformed as ex:
                broken.append(f"{slug}/{b['id']}: could not fetch a readable copy ({ex})")
                continue
            if len(hay) < 200:
                broken.append(f"{slug}/{b['id']}: could not fetch readable text from {b['url']} ({len(hay)} characters)")
                continue
            findings += [f"{slug}/{b['id']}: {x}" for x in fl]
            details += [f"{slug}/{b['id']} ({b['url']}): {x}" for x in d]
        findings += [f"{slug}: {x}" for x in own_words(page, faa_titles)]
        n, others = 0, []
        for u in sorted(shown):
            if u.startswith("mailto:"):
                continue
            if not re.match(r"https?://([a-z0-9-]+\.)*faa\.gov/", u, re.I):   # any FAA host (avssp.faa.gov too)
                others.append(u)
                continue
            n += 1
            code, ctype, _ = download(u, work, f"link{n}")
            if code is None:
                broken.append(f"{slug}: could not fetch {u}")
            elif code != "200":
                findings.append(f"{slug}: FAA link answers {code}: {u}")
            elif u.lower().endswith(".pdf") and "pdf" not in (ctype or "").lower():
                findings.append(f"{slug}: FAA link no longer serves a PDF ({ctype}): {u}")
        details.append(f"{slug}: {n} FAA links answered"
                       + (f"; links to other sites, not fetched: {', '.join(others)}" if others else ""))
    # file-finding.sh fingerprints everything before the first "## " heading, minus lines that say "could not
    # fetch": instrument trouble goes after the heading so a network flake never reads as a new finding.
    body = [f"- {x}" for x in findings] + ["", "## Details", ""] + [f"- {x}" for x in details]
    body += [f"- could not fetch: {x}" for x in broken]
    REPORT.write_text("\n".join(body) + "\n", encoding="utf-8")
    print("\n".join(body))
    if findings:
        print(f"\nFINDING: {len(findings)} problem(s) on the condition pages")
        return 1
    if broken:
        print("\nINSTRUMENT: could not check everything (see above)")
        return 2
    print(f"\nclean: {len(files)} page(s), every line on its FAA source, in order, and nothing on the FAA documents left off")
    return 0


def selftest() -> int:
    blk = {"id": "t", "kind": "pdf", "dateText": "(Updated 11/18/2026)", "date": "2026-11-18", "content": [
        {"h": "FAA ADHD DOCUMENT CHECKLIST"},
        {"p": "(Updated 11/18/2026)"},
        {"p": "The personal/self-statement {b}must be typed, signed, and dated.{/b}"},
        {"list": "plain", "items": ["1. Pharmacy records within the last four (4) years",
                                    {"text": "2. Records on the {a:https://x/y.pdf}checklist{/a}:", "sub": [
                                        {"list": "plain", "items": ["a. Psychiatrist;", "b. Therapist;"]}]}]}]}
    src = ("FAA ADHD DOCUMENT CHECKLIST (Updated 11/18/2026) The personal/self- statement must be typed, signed, "
           "and dated.  1. Pharmacy records within the last four (4) years 2. Records on the checklist: "
           "a. Psychiatrist; b. Therapist;")
    pdf = {"bold": fold("must be typed, signed, and dated."), "uris": {"https://x/y.pdf"}}
    ok = True

    def expect(name, cond):
        nonlocal ok
        print(("ok   " if cond else "FAIL ") + name)
        ok = ok and cond
    f, _ = check_block(blk, fold(src), pdf)
    expect("exact copy with a line-end hyphen, bold and a link passes", f == [])
    f, _ = check_block(blk, fold(src.replace("four (4)", "three (3)")), pdf)
    expect("a changed word is caught", any("NOT ON ITS SOURCE" in x for x in f))
    swapped = dict(blk, content=[blk["content"][0], blk["content"][1], blk["content"][3], blk["content"][2]])
    f, _ = check_block(swapped, fold(src), pdf)
    expect("lines out of the FAA's order are caught", any("OUT OF THE FAA'S ORDER" in x for x in f))
    f, _ = check_block(blk, fold(src + " 3. Driver records."), pdf)
    expect("an FAA sentence the page lacks is caught", any("SAYS MORE" in x for x in f))
    f, _ = check_block(blk, fold(src + " the personal/self-statement must be typed, signed"), pdf)
    expect("a repeat of shown text in the source is still caught", any("SAYS MORE" in x for x in f))
    dropped = dict(blk, content=blk["content"][1:])
    f, _ = check_block(dropped, fold(src), pdf)
    expect("a dropped heading is caught", any("SAYS MORE" in x for x in f))
    f, _ = check_block(blk, fold(src.replace("11/18/2026", "12/01/2026")), pdf)
    expect("a new FAA date is caught", any("Updated 11/18/2026" in x for x in f))
    f, _ = check_block(blk, fold(src), {"bold": "", "uris": set()})
    expect("bold the FAA did not set, and a link the FAA does not have, are caught",
           any("not bold" in x for x in f) and any("not one of the FAA document's own links" in x for x in f))
    moved = json.loads(json.dumps(blk))
    moved["content"][3]["items"] = ["1. Pharmacy records within the last four (4) years",
                                    "2. Records on the {a:https://x/y.pdf}checklist{/a}:", "a. Psychiatrist;", "b. Therapist;"]
    f, _ = check_block(moved, fold(src), pdf)
    expect("a sub-item moved to the wrong level is caught", any("out of sequence" in x or "mixes" in x for x in f))
    web = dict(blk, kind="page", coverFrom="FAA ADHD DOCUMENT CHECKLIST", coverTo="Therapist;",
               content=[c for c in blk["content"] if "p" not in c or "Updated" not in c["p"]])
    f, _ = check_block(web, fold(src), pdf)
    expect("a web page whose content runs from coverFrom to coverTo passes", f == [])
    f, _ = check_block(web, fold("menu " + src), pdf)
    expect("text before coverFrom is caught", any("no longer runs from" in x for x in f))
    bad = {"slug": "s", "name": "n", "title": "t", "description": "d", "h1": "h", "lead": "l", "checked": "2026-11-29",
           "blocks": [dict(blk, label="L", cite="C", url="https://www.faa.gov/x.pdf", coverFrom="a", coverTo="b")]}
    try:
        validate(bad)
        expect("coverFrom on a PDF block is malformed", False)
    except Malformed:
        expect("coverFrom on a PDF block is malformed", True)
    pg = {"title": "FAA ADHD Evaluation", "description": "x", "h1": "a", "lead": "Fast – slow -- here — x",
          "name": "ADHD", "blocks": [{"id": "t", "label": "Fast – mine", "cite": "start here, it is easier"}]}
    f = own_words(pg, ())
    expect("an em dash, a dash in our lead, a dashed label of ours and a comparison word in a cite are caught",
           any("em dash" in x for x in f) and any("(lead) uses a dash" in x for x in f)
           and any("block label" in x for x in f) and any("(cite t) uses \"easier\"" in x for x in f))
    expect("date forms read", date_of("(Updated 08/30/2023)") == "2023-08-30"
           and date_of("Last updated: Wednesday, October 30, 2024") == "2024-10-30")
    two_line = drop_bullet_lines("include:\no\nA signed sheet;\no\nA current Note from your physician\no\nindicating "
                                 "that it is effective.\n\uf0a7 For persons with an o-ring")
    expect("bullet-only lines are dropped, words and inline bullets kept",
           two_line == "include:\nA signed sheet;\nA current Note from your physician\nindicating that it is effective."
                       "\n\uf0a7 For persons with an o-ring")
    tbl = dict(blk, content=blk["content"] + [{"table": [["Average usage (days used)", "6 hours"]]}])
    f, _ = check_block(tbl, fold(src + " Average usage (days used) 6 hours"), pdf)
    expect("a table's cells, row by row, pass", f == [])
    f, _ = check_block(tbl, fold(src + " Average usage (days used) 4 hours"), pdf)
    expect("a changed table cell is caught", any("NOT ON ITS SOURCE" in x for x in f))
    region = ('<p><strong>AME</strong><strong> Actions</strong> - see the <a href="/x/chart.pdf">flow chart</a> '
              '<small>(PDF)</small> and <a href="/x/ref">Reference Materials</a>.</p>'
              '<p><a href="/x/chart.pdf">OSA Flow Chart</a> (PDF)</p><p><strong>THE AME MUST DEFER</strong></p>')
    pg = page_markup(region)
    good = {"content": [
        {"p": "{b}AME Actions{/b} - see the {a:https://www.faa.gov/x/chart.pdf}flow chart{/a} (PDF) and "
              "{a:https://www.faa.gov/x/ref}Reference Materials{/a}."},
        {"links": [{"t": "OSA Flow Chart", "u": "https://www.faa.gov/x/chart.pdf"}]},
        {"p": "{b}THE AME MUST DEFER{/b}"}]}
    expect("a web page's own inline links, link titles and bold pass", page_links_and_bold(good, pg) == [])
    f, _ = check_block(dict(good, kind="page", dateText="x"), fold(region), pg)
    expect("bold and links inside a web page's <strong> and <a> pass check_block",
           not any("bold" in x or "own links" in x for x in f))
    nob = {"content": [dict(good["content"][0], p=good["content"][0]["p"].replace("{b}", "").replace("{/b}", ""))]
           + good["content"][1:]}
    expect("FAA bold the page drops is caught", any("in bold and the page does not" in x for x in page_links_and_bold(nob, pg)))
    nolink = {"content": [{"p": "AME Actions - see the flow chart (PDF) and Reference Materials."}] + good["content"][1:]}
    expect("an FAA link the page drops is caught (PDF or not)",
           any("/x/ref, which our page does not list" in x for x in page_links_and_bold(nolink, pg)))
    wrong = {"content": [{"p": good["content"][0]["p"].replace("}flow chart{", "}the flow chart{")}] + good["content"][1:]}
    expect("linked words that are not the FAA's link text are caught",
           any("not the FAA's link text" in x for x in page_links_and_bold(wrong, pg)))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    ap.add_argument("--file", action="append")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.cache:
        cache = Path(a.cache)
        if cache.exists() and any(cache.iterdir()):
            print(f"--cache {cache} is not empty: every FAA document must be fetched fresh")
            return 2
        cache.mkdir(parents=True, exist_ok=True)
    else:
        cache = Path(tempfile.mkdtemp())
    files = a.file or sorted(str(p) for p in PAGES.glob("*.json"))
    if not files:
        print("no condition pages found")
        return 2
    return run(files, cache)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        print("INSTRUMENT: the check itself failed")
        sys.exit(2)
