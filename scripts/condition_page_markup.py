#!/usr/bin/env python3
"""Carry an FAA PDF's own BOLD and its own LINKS into a condition page's JSON, without changing one word.

WHY (2026-11-29 ADHD page review): the first build dropped the FAA's bold ("STOP", "DEFERRED", "WITHIN 14 DAYS",
"must have discontinued ADHD medication at least 90 days") and the links inside the PDFs (Form FAA 8065-2, the
AME locator, the other ADHD documents). The words were right; the emphasis and the links were not the FAA's.

Markup in condition-pages/<slug>.json text (FAA text never contains braces):
  {b}...{/b}          the FAA set these words in bold
  {a:URL}...{/a}      the FAA linked these words to URL (the PDF's own link target; the generator points it at the
                      copy on our page when that document is one of the page's blocks)
Headings ("h" nodes) are bold anyway and get no markup. Web-page blocks are left alone: their {b} and {a:URL} markup
is written by hand from the page's <strong> and <a>, and check-condition-pages.py rule 5 proves it against the page.
Table cells ("table" nodes) are aligned like paragraphs.

How: pdfplumber words (with font names) in reading order are aligned, token by token, with the JSON's text; a token
is bold when its letters are set in a Bold font; it is linked when it sits inside a link annotation's rectangle.
The JSON's words are compared with the PDF's before anything is written: if a block's text does not align, nothing
is written and the script exits 1.

usage: condition_page_markup.py condition-pages/<slug>.json [--write]   (default: print what would change)
Downloads each PDF fresh (curl, browser UA) into a new temp folder.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pdfplumber

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
MARK = re.compile(r"\{b\}|\{/b\}|\{a:[^}]*\}|\{/a\}")


def plain(s: str) -> str:
    return MARK.sub("", s)


def tnorm(t: str) -> str:
    return (t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
             .replace("–", "-").lower())


def pdf_tokens(path: Path):
    """[(text, bold, uri)] for every word in reading order."""
    out = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            links = [(h["x0"], h["top"], h["x1"], h["bottom"], h.get("uri")) for h in (page.hyperlinks or []) if h.get("uri")]
            for w in page.extract_words(extra_attrs=["fontname"], keep_blank_chars=False, use_text_flow=True):
                txt = w["text"]
                letters = [c for c in txt if c.isalnum()]
                bold = bool(letters) and "bold" in w["fontname"].lower()
                cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
                uri = next((u for x0, t, x1, b, u in links if x0 - 1 <= cx <= x1 + 1 and t - 1 <= cy <= b + 1), None)
                out.append((txt, bold, uri))
    return out


def units(nodes):
    """(node, key, index) handles for every non-heading string, in order, so they can be rewritten in place."""
    for nd in nodes:
        if "p" in nd:
            yield nd, "p"
        elif "list" in nd:
            for i, it in enumerate(nd["items"]):
                if isinstance(it, str):
                    yield nd["items"], i
                else:
                    yield it, "text"
                    yield from units(it.get("sub", []))
        elif "table" in nd:
            for row in nd["table"]:
                for i in range(len(row)):
                    yield row, i


def align(text: str, toks, pos: int, ahead: int = 120):
    """Align `text` with toks at the first start within `ahead` tokens of pos (headings and bullet glyphs we do
    not mark sit in between). Returns (flags per word, new pos) or (None, pos)."""
    for start in range(pos, min(len(toks), pos + ahead)):
        flags, p = _align_at(text, toks, start)
        if flags is not None:
            return flags, p
    return None, pos


def _align_at(text: str, toks, pos: int):
    words = plain(text).split()
    flags, p = [], pos
    for w in words:
        target = tnorm(w)
        start = p
        # skip bullet glyphs and other letterless PDF tokens the JSON does not show
        while p < len(toks) and not any(c.isalnum() for c in toks[p][0]) and tnorm(toks[p][0]) != target:
            p += 1
        acc, q, parts = "", p, []
        while q < len(toks) and len(acc) < len(target) and q - p < 6:
            acc += tnorm(toks[q][0]); parts.append(toks[q]); q += 1
            if acc == target:
                break
        if acc != target:
            return None, start
        lettered = [x for x in parts if any(c.isalnum() for c in x[0])] or parts
        bold = all(x[1] for x in lettered)
        uris = {x[2] for x in parts}
        uri = uris.pop() if len(uris) == 1 else None
        flags.append((bold, uri))
        p = q
    return flags, p


def rebuild(text: str, flags) -> str:
    """Re-emit text with {b} and {a:...} runs; runs never cross a line break."""
    lines, k, out_lines = plain(text).split("\n"), 0, []
    for line in lines:
        ws = line.split(" ")
        out, cur_b, cur_a = [], False, None
        for wi, w in enumerate(ws):
            if w == "":
                out.append(""); continue
            b, a = flags[k]; k += 1
            pre = ""
            if cur_b and not b:
                out[-1] += "{/b}"; cur_b = False
            if cur_a and a != cur_a:
                if cur_b:
                    out[-1] += "{/b}"; cur_b = False
                out[-1] += "{/a}"; cur_a = None
            if a and a != cur_a:
                pre += "{a:" + a + "}"; cur_a = a
            if b and not cur_b:
                pre += "{b}"; cur_b = True
            out.append(pre + w)
        if out:
            if cur_b:
                out[-1] += "{/b}"
            if cur_a:
                out[-1] += "{/a}"
        out_lines.append(" ".join(out))
    return "\n".join(out_lines)


def main() -> int:
    path = Path(sys.argv[1]); write = "--write" in sys.argv
    page = json.loads(path.read_text(encoding="utf-8"))
    tmp = Path(tempfile.mkdtemp())
    bad = 0
    for b in page["blocks"]:
        if b["kind"] != "pdf":
            continue
        f = tmp / (b["id"] + ".pdf")
        subprocess.run(["curl", "-sSL", "-A", UA, "--max-time", "60", "-o", str(f), b["url"]], check=True)
        toks = pdf_tokens(f)
        pos = 0
        for holder, key in units(b["content"]):
            old = holder[key]
            flags, pos2 = align(old, toks, pos)
            if flags is None:
                print(f"{b['id']}: could not align: {plain(old)[:90]!r} (PDF near: {' '.join(t[0] for t in toks[pos:pos+12])!r})")
                bad += 1
                continue
            pos = pos2
            new = rebuild(old, flags)
            assert plain(new) == plain(old), "markup changed the words"
            if new != old:
                print(f"{b['id']}: {new[:220]}")
                holder[key] = new
    if bad:
        print(f"\n{bad} line(s) did not align; nothing written")
        return 1
    if write:
        path.write_text(json.dumps(page, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nwrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
