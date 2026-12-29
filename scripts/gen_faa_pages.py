#!/usr/bin/env python3
"""Generate the free FAA reference pages on pilotmedicalguardian.com (live 2026-11-15).

Reads this repo's validated v1/ JSON and writes static pages into the repo root
(faa-medications/, faa-conditions/, aviation-medical-examiners/, sitemap block, homepage section), plus /faa-lookup-index.json and /faa-lookup.js,
and the medication row (scripts/data/crawl_seeds.json) into six pages' MED SEEDS blocks, plus /what-changed.html from
faa_pages/what-changed.json.
FAA text is rendered VERBATIM from the JSON (html-escaped only). No verdict
chips: any status stays inside the cited prose, in body color.

Usage:
  python3 gen_faa_pages.py [--src CONTENT_REPO] [--out SITE_DIR]   build everything
  python3 gen_faa_pages.py --check [--src ...] [--out ...]          exit 1 if any built
      medication page's FAA text differs from the JSON, or any condition page's FAA text
      differs from condition-pages/<slug>.json, or the MedGuide table differs from the pinned
      MedGuide rows (for CI)

Condition pages (/faa-conditions/<slug>.html, from 2026-11-29): whole FAA documents copied word for word from
condition-pages/<slug>.json (outside v1/, never in the app). scripts/check-condition-pages.py re-checks them against
fresh FAA fetches; --check here only proves the built page shows exactly the JSON's text.

MedGuide table (/faa-medications/medguide.html, from 2026-11-30): every FAA MedGuide row for pilots at the last re-read,
word for word, from the pinned capture .fidelity-pinned/faa-medguide-v1.json. The build FAILS CLOSED on any row that
is not User = Pilot, Use = ALLOW, on a re-read that does not record what the FAA showed about Use that day
(MG_USE_SEEN), and on dates that no longer describe the pinned rows (see the MedGuide section). One narrow exception:
when the records show the FAA itself changed after the re-read (MG_USE_SEEN: a Use choice other than ALLOW, or a NOTE
other than MG_USE_NOTE; source-dates.json: a newer FAA MedGuide date than the rows were checked against), the page
is still built, with a "Re-check pending" line in place of its "All N rows" claim, and the build and --check print a
warning instead of failing, so the Pages deploy (app content v1/ included) goes on. This script never fetches the
FAA: a change reaches it only when someone records it in MG_USE_SEEN, the pinned file or source-dates.json.

Layout of this file: helpers -> page shell -> medications -> conditions -> MedGuide table ->
examiners -> lookup index -> homepage -> sitemap -> check -> main.
Output is deterministic: stable sort orders, dates taken from the data.
"""
import argparse, collections, datetime, html, json, os, re, shutil, sys, unicodedata

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "faa_pages")  # CSS/JS sources
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--src", default=REPO)
ap.add_argument("--out", default=REPO)
ap.add_argument("--check", action="store_true", help="verify built pages against the JSON, build nothing")
args = ap.parse_args()
SRC, OUT = args.src, args.out
SITE = "https://pilotmedicalguardian.com"
V = "20261213a"   # cache-buster for site-v2.css, faa-lookup.js, index JSON
SITE_CSS_V = "20261130s"   # cache-buster for /site.css on every page (static pages via patch_shell)
HOME_CSS_V = "20261201a"   # cache-buster for /site-home.css (home, features, lookups, guides, pricing)

def own_note(s):
    """informationalNote is OUR wording, not the FAA's; spell out the app name publicly."""
    return (s or "").replace("PMG ", "Pilot Medical Guardian ")

# A page whose last check is older than this shows a plain re-check line (check-verification-age.py uses 120).
STALE_DAYS = 120
TODAY = datetime.date.fromisoformat(os.environ.get("BUILD_DATE") or datetime.date.today().isoformat())

def load(name):
    with open(os.path.join(SRC, "v1", name), encoding="utf-8") as f:
        return json.load(f)

MEDS = load("medications.json")
DISPO = load("disposition_tables.json")
SI = load("si_conditions.json")
AMES = load("ame_directory_full.json")

e = lambda s: html.escape(s or "", quote=True)

def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("+", " ").replace("/", " ")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
def nice_date(y, m, d): return f"{MONTHS[int(m) - 1]} {int(d)}, {int(y)}"
def short_date(y, m, d): return f"{MONTHS[int(m) - 1][:3]} {int(d)}, {int(y)}"
def iso_nice(iso):
    y, m, d = iso[:10].split("-"); return nice_date(y, m, d)
def iso_short(iso):
    y, m, d = iso[:10].split("-"); return short_date(y, m, d)
def checked_stamp(items, what):
    # Index-page stamp, worded by Ryan 11/21 ("FAA sources checked [date range]. Dates on individual
    # entries when the FAA provides one."), shown as its own line under the H1 so it reads at a glance.
    # The "How I check them" link to /about.html (11/30, SEO panel plan week 2) is a DRAFT link label for Ryan's read.
    ds = sorted(x["envelope"]["lastVerified"][:10] for x in items)
    lo, hi = ds[0], ds[-1]
    if lo == hi:
        rng = iso_nice(lo)
    elif lo[:4] == hi[:4]:
        y, m, d = lo.split("-"); rng = f"{MONTHS[int(m) - 1]} {int(d)} to {iso_nice(hi)}"
    else:
        rng = f"{iso_nice(lo)} to {iso_nice(hi)}"
    return (f'<p class="stamp"><svg class="stamp-i" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7"/></svg>'
            f'<span><strong>FAA sources checked {rng}.</strong> Dates on individual entries when the FAA provides one. '
            f'<a href="/about.html">How I check them</a></span></p>')
def cap1(s): return s[:1].upper() + s[1:]
def sort_key(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"^[^a-z0-9]+", "", s)
def letter_of(s):
    k = sort_key(s); return k[0].upper() if k and k[0].isalpha() else "#"

def prose(text):
    """Verbatim prose -> HTML paragraphs. Blank line = new paragraph, newline = <br>."""
    paras = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    return "\n".join("<p>" + "<br>".join(e(l) for l in p.split("\n")) + "</p>" for p in paras)

DATE_RE = re.compile(r"(?:updated|Updated)\s+(\d{2})[/-](\d{2})[/-](\d{4})")
def no_dash(s):
    """Our citation text uses an em dash in places (v1 sourceCitation); public pages never show one (CLAUDE.md)."""
    return re.sub(r"\s*\u2014\s*", ", ", s)

def citation_parts(cit):
    """Split a multi-source citation on '; FAA' boundaries -> [(text, (y,m,d)|None)]."""
    out = []
    for p in re.split(r";\s+(?=FAA )", cit):
        m = DATE_RE.search(p)
        out.append((p, (m.group(3), m.group(1), m.group(2)) if m else None))
    return out

# ---------------------------------------------------------------- shell
GTAG = """  <script async src="https://www.googletagmanager.com/gtag/js?id=AW-18408761824"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){dataLayer.push(arguments);}
    gtag('js', new Date());
    gtag('config', 'AW-18408761824');
  </script>
  <script defer src="/ads-conversion.js"></script>"""
# The Google tag is opt-in (page(..., gtag=True)) and no generated page opts in. The AME pages dropped it 11/30 with
# the near-me finder (it reads location); the medication and condition pages dropped it 11/30 too (Ryan, approvals
# list item 6.4), because their addresses name a health topic. App Store link tagging (ct from a Google ad,
# utm_source, Aero Crew News, AI assistants, search; the Mac listing) lives in /retag.js: no network calls, no
# cookies. It loads on every generated page, and patch_shell() adds it to every static page with an App Store link.
NO_GTAG = "  <!-- No Google tag on this page. App Store links are tagged by /retag.js, which makes no network calls and sets no cookies. /app-taps.js counts a tap on one: the page and which store, no cookies. -->"
# These addresses name a drug, a condition or a town. Without this line the next page on this site gets the full
# address as its referrer, and the pages that load the Google tag pass their referrer on. "strict-origin" sends the
# site name only, so /retag.js (it reads the host) works as before.
NO_PATH_REFERRER = '  <meta name="referrer" content="strict-origin">\n'
ADS_TAG = '  <script defer src="/ads-conversion.js"></script>'
RETAG_TAG = '  <script defer src="/retag.js"></script>'
# The App Store tap counter (Ryan 12/28): the page and which store, no cookies (app-taps.js says what it sends). Its own file,
# so /retag.js keeps its promise of no network calls. On every page with an App Store link; footer_check() warns when one lacks it.
TAPS_TAG = '  <script defer src="/app-taps.js"></script>'
CF = """  <script defer src='https://static.cloudflareinsights.com/beacon.min.js' data-cf-beacon='{"token": "35d3d8be8292443fa9f3a2235ccc7aea"}'></script>"""

def appstore(ct):
    return f"https://apps.apple.com/app/apple-store/id6772534988?pt=128922811&amp;ct={ct}&amp;mt=8"

# ---------------------------------------------------------------- shared header + footer
# Static headers and footers are written by patch_shell(); edit them here only. The same nav() and
# footer() go on every generated page and every static page, so all pages share one header and footer.
LOOKUP_LINKS = [("/faa-medications/", "FAA medication lookup"),
                ("/faa-conditions/", "FAA conditions and disposition tables"),
                ("/aviation-medical-examiners/", "Find an aviation medical examiner")]
GUIDE_LINKS = [("/medxpress-guide.html", "FAA MedXPress guide"),
               ("/medxpress-checklist.html", "MedXPress prep checklist"),
               ("/basicmed-guide.html", "FAA BasicMed guide"),
               ("/faa-form-8700-2.html", "FAA Form 8700-2 (CMEC)"),
               ("/faa-medical-duration.html", "FAA medical certificate duration"),
               ("/faa-medical-calculator.html", "FAA medical expiration calculator"),   # Ryan 12/1 "Lets do the calculator"
               ("/special-issuance.html", "FAA Special Issuance")]
APP_LINKS = [("/autofill.html", "MedXPress autofill steps"),
             ("/windows.html", "Autofill on a Windows PC"),
             ("/faa-medxpress-app.html", "MedXPress autofill app")]
SITE_LINKS = [("/features.html", "Features"), ("/pricing.html", "Pricing"),
              ("/whats-new.html", "What's New"), ("/what-changed.html", "What changed"), ("/faq.html", "FAQ"),
              ("/about.html", "About these pages and sources")]   # 11/30 SEO panel plan: footer link label (DRAFT)

# Phone menu helper, written once into every header by nav(). Without it the checkbox still opens and
# closes the menu; with it a tap on any menu link, a tap outside the menu, or Escape closes it.
NAV_JS = ('<script>(function(){var t=document.getElementById("navtoggle"),m=t&&t.parentNode.querySelector(".nav-links");'
          'if(!m)return;function x(){t.checked=false}'
          'm.addEventListener("click",function(e){if(e.target.closest("a"))x()});'
          'document.addEventListener("pointerdown",function(e){if(t.checked&&!e.target.closest(".nav-links,.nav-toggle,#navtoggle"))x()});'
          'document.addEventListener("keydown",function(e){if(e.key==="Escape"&&t.checked){x();t.focus()}});'
          'addEventListener("pageshow",x)})();'
          # Windows (Ryan 12/11 "Should we do the windows download button?"): a PC cannot install from the App Store,
          # so on a Windows computer the header Download (bar and menu) opens the PC page instead (setup steps, the
          # App Store link and the QR for the phone). Runs as the header is parsed, before retag.js, which then leaves
          # these two links alone (it only rewrites apps.apple.com links). Reads the browser's platform only; nothing
          # is stored or sent. Same Windows test as OS_HINT and the duration page.
          '(function(){try{var d=navigator.userAgentData,p=(d&&d.platform)||"",u=navigator.userAgent||"";'
          'if((p==="Windows"||/Windows NT/.test(u))&&!/^\\/windows(\\.html)?$/.test(location.pathname))'
          '[].forEach.call(document.querySelectorAll(".site-nav .nav-cta,.site-nav .nav-cta-sm"),function(a){'
          'a.href="/windows.html";a.setAttribute("aria-label","Download: how it works on a Windows PC")})}catch(e){}})();'
          '</script>')

def nav(ct, current=None, exact=False):
    # Site header (reorg 11/25, Ryan's spec): Features, Free Lookups, Guides, Pricing, FAQ, Download.
    # Free Lookups and Guides open a panel of their pages on desktop (hover or keyboard focus only);
    # on phones the Menu button lists the hubs with those same links indented under each (site.css).
    # aria-current: "page" on the hub itself (exact), "true" on a page inside that section.
    # Every lookup page marks "Free Lookups" as current.
    cur_key = "lookups" if current in ("med", "cond", "ame") else current
    cur_val = "page" if exact else "true"
    def a(href, label, key):
        cur = f' aria-current="{cur_val}"' if key == cur_key else ""
        return f'<a class="nav-hide-sm" href="{href}"{cur}>{label}</a>'
    def sub(links):
        return "".join(f'<a href="{h}">{l}</a>' for h, l in links)
    return f"""  <header class="site-nav">
    <div class="container">
      <a class="nav-brand" href="/"><img src="/logo-96.png" alt="Pilot Medical Guardian logo" width="30" height="30"><span>Pilot Medical Guardian</span></a>
      <a class="nav-cta-sm" href="{appstore(ct)}" aria-label="Download on the App Store">Download</a>
      <input type="checkbox" id="navtoggle" class="nav-toggle-cb">
      <label for="navtoggle" class="nav-toggle"><svg class="nav-toggle-i" viewBox="0 0 20 20" aria-hidden="true"><path d="M3 5.5h14M3 10h14M3 14.5h14"/></svg><span>Menu</span></label>
      <nav class="nav-links" aria-label="Main">
        {a('/features.html', 'Features', 'features')}
        <div class="nav-item">{a('/lookups.html', 'Free Lookups', 'lookups')}
          <div class="nav-sub">{sub(LOOKUP_LINKS)}</div></div>
        <div class="nav-item">{a('/guides.html', 'Guides', 'guides')}
          <div class="nav-sub nav-sub-wide"><div><p class="nav-sub-h">The FAA's medical paperwork</p>{sub(GUIDE_LINKS)}</div><div><p class="nav-sub-h">Using the app</p>{sub(APP_LINKS)}</div></div></div>
        {a('/pricing.html', 'Pricing', 'pricing')}
        {a('/faq.html', 'FAQ', 'faq')}
        <a class="nav-cta" href="{appstore(ct)}" aria-label="Download on the App Store">Download</a>
      </nav>
    </div>
    {NAV_JS}
  </header>"""

def no_footer(doc):
    """A built page without its site footer (link counts that must ignore the shared footer)."""
    return re.sub(r"<footer class=\"site-footer\">[\s\S]*?</footer>", "", doc)

def footer(extra=""):
    def ul(links):
        return "<ul>" + "".join(f'<li><a href="{h}">{l}</a></li>' for h, l in links) + "</ul>"
    return f"""  <footer class="site-footer">
    <div class="foot-grid">
      <div class="foot-brand"><a class="foot-logo" href="/"><img src="/logo-96.png" alt="" width="28" height="28" loading="lazy"><span>Pilot Medical Guardian</span></a>
        {ul(SITE_LINKS)}</div>
      <div><h2 class="foot-h"><a href="/lookups.html">Free lookups</a></h2>{ul(LOOKUP_LINKS[:1] + [(MG_PATH, MG_LINK)] + LOOKUP_LINKS[1:])}</div>
      <div><h2 class="foot-h"><a href="/guides.html">Guides</a></h2>{ul(GUIDE_LINKS)}</div>
      <div><h2 class="foot-h">Using the app</h2>{ul(APP_LINKS)}</div>
    </div>
    <div class="foot-bottom"><p>&copy; 2026 YellowArc LLC &middot; Pilot Medical Guardian</p><p>Not affiliated with or endorsed by the FAA.</p><p class="foot-legal"><a href="/privacy.html">Privacy</a><a href="/terms.html">Terms</a></p>{extra}</div>
  </footer>"""

# Platform hint (Ryan 12/11 "Just do the changes now"): the browser's own platform, read here and never stored or
# sent. Sets html[data-os] before first paint so nothing jumps: "win" shows the approved Windows line in the
# medication app block, "mac" puts the Mac App Store badge first, "android" hides the App Store buttons (there is
# no Android app). Same test as the duration page's hint (11/29), plus Android. iPads report "Macintosh" but have
# touch points, so they are left out of "mac".
OS_HINT = ('<script>(function(){try{var d=navigator.userAgentData,p=(d&&d.platform)||"",u=navigator.userAgent||"",'
           'e=document.documentElement;if(p==="Windows"||/Windows NT/.test(u))e.setAttribute("data-os","win");'
           'else if(p==="Android"||/Android/.test(u))e.setAttribute("data-os","android");'
           'else if(/Macintosh/.test(u)&&(navigator.maxTouchPoints||0)<2)e.setAttribute("data-os","mac")}catch(x){}})();</script>')

def page(path, title, desc, body, ld, ct, current=None, lastmod=None, gtag=False):
    canonical = SITE + path.replace("index.html", "")
    doc = f"""<!doctype html>
<html lang="en">
<head>
{GTAG if gtag else NO_GTAG}
{RETAG_TAG}
{TAPS_TAG}
  <meta charset="utf-8">
{"" if gtag else NO_PATH_REFERRER}  <meta name="viewport" content="width=device-width, initial-scale=1">
  {OS_HINT}
  <title>{e(title)}</title>
  <meta name="description" content="{e(desc)}">
  <meta name="theme-color" content="#1c66d9">
  <link rel="canonical" href="{canonical}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Pilot Medical Guardian">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(desc)}">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="{SITE}/og-card.png">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <link rel="stylesheet" href="/site.css?v={SITE_CSS_V}">
  <link rel="stylesheet" href="/site-v2.css?v={V}">
  <script defer src="/faa-lookup.js?v={V}"></script>
  <script type="application/ld+json">{json.dumps(ld, ensure_ascii=False, separators=(',', ':'))}</script>
{CF}
  <meta name="apple-itunes-app" content="app-id=6772534988, affiliate-data=pt=128922811&amp;ct={ct}&amp;mt=8">
</head>
<body class="v2">
  <a class="skip" href="#main">Skip to content</a>
{nav(ct, current)}
{body}
{footer()}
</body>
</html>
"""
    full = os.path.join(OUT, path.lstrip("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(doc)
    return canonical, lastmod

def crumbs(items):
    lis, ld = [], []
    for i, (name, p) in enumerate(items, 1):
        if p:
            lis.append(f'<li><a href="{p}">{e(name)}</a></li>')
            ld.append({"@type": "ListItem", "position": i, "name": name, "item": SITE + p})
        else:
            lis.append(f'<li aria-current="page">{e(name)}</li>')
    return (f'<nav class="crumbs" aria-label="Breadcrumb"><ol>{"".join(lis)}</ol></nav>',
            {"@type": "BreadcrumbList", "itemListElement": ld})

I_SEARCH = '<svg class="lk-i" viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.75" cy="8.75" r="5.75"/><path d="M13 13l4.25 4.25"/></svg>'
I_EXT = '<svg class="i-ext" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5H3.5v9h9V10M9 3h4v4M13 3L7.5 8.5"/></svg>'

def lookup_bar(placeholder="Medication, condition, or town"):
    """Global lookup. Popup is an overlay, so loading the index never shifts layout.
    Privacy (11/30): the input has NO name and faa-lookup.js cancels every submit, so what a pilot types never
    lands in a URL (or in analytics), even with JavaScript off. Do not add name="q" back."""
    return f"""<form class="lk" action="/faa-medications/" method="get" role="search" data-lookup="/faa-lookup-index.json?v={V}">
        <label class="sr" for="lk-q">Look up a medication, an FAA condition, or examiners by town</label>
        <div class="lk-field">{I_SEARCH}<input id="lk-q" type="text" inputmode="search" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="lk-pop" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go" placeholder="{e(placeholder)}"><kbd class="lk-kbd" aria-hidden="true">/</kbd></div>
        <div class="lk-pop" id="lk-pop" role="listbox" aria-label="Lookup results" hidden></div>
        <p class="sr lk-status" role="status" aria-live="polite"></p>
      </form>"""

def filter_bar(target, empty_id, label, placeholder, total, unit, stay=False):
    """stay=True (MedGuide table): Enter only closes the keyboard. Its rows have no link or several, so "open the first
    link" (the lists' Enter) would open another drug's page ("zinc" opened the AREDS2 page, reviewer 11/30)."""
    st, hint = (' data-enter="stay"', "done") if stay else ("", "go")
    return f"""<div class="lk lk-filter" data-filter="{target}" data-empty="{empty_id}"{st}>
        <label class="sr" for="lk-f">{e(label)}</label>
        <div class="lk-field">{I_SEARCH}<input id="lk-f" name="q" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="{hint}" placeholder="{e(placeholder)}" aria-describedby="lk-count"></div>
        <p class="lk-count" id="lk-count" aria-live="polite" data-unit="{e(unit)}">{total:,} {e(unit)}</p>
      </div>"""

def tool_band(inner, hidden=False):
    return f'  <div class="tool-band"{" hidden" if hidden else ""}><div class="wrap wide">{inner}</div></div>'

def head_block(crumb_html, h1, sub=None, extra="", tail=""):
    """Opens <main id="main"> so the skip link lands on the breadcrumb and H1; the page body closes it.
    tail: a second short paragraph after the sub (the medication hub's FAA MedGuide line)."""
    s = f'<p class="v2-sub">{sub}</p>' if sub else ""
    t = f'<p class="v2-sub">{tail}</p>' if tail else ""
    return f"""  <main id="main">
  <header class="v2-head">
    <div class="wrap wide">
      {crumb_html}
      <h1>{h1}</h1>
      {extra if 'class="stamp"' in extra else ""}{s}{"" if 'class="stamp"' in extra else extra}{t}
    </div>
  </header>"""

APP_LINES = {
    "med": "Pilot Medical Guardian keeps this same FAA medication reference in the app, next to your own medication list.",
    # 4E (Ryan 11/30, approvals wave 2): the MedGuide table page only. "This same reference" could read as the whole
    # table there, and one row (gatifloxacin, Litfulo) was in no app entry. (12/13: the FAA relabeled that row ritlecitinib,
    # and it has an entry now; the approved line is unchanged, a claim change needs Ryan's read.)
    "medguide": "Pilot Medical Guardian keeps FAA medication references in the app, next to your own medication list.",
    "cond": "Pilot Medical Guardian keeps your records and your medical certificate dates organized, so you walk into every exam ready. Special Issuance tracking is part of Guardian Pro.",
    "ame": "Pilot Medical Guardian keeps your records, your medications, and your Item 18 answers organized before you sit down with your AME.",
}
def app_line(kind, ct):
    return (f'<p class="app-line"><img src="/logo-96.png" alt="" width="24" height="24" loading="lazy">'
            f'<span>{APP_LINES[kind]} Your health data stays on your device and your own iCloud. '
            f'<a href="{appstore(ct)}">Free to download on the App Store</a></span></p>')

# "How the app helps" blocks on the lookup pages. Wording approved by Ryan 2026-11-29 ("Ok go ahead"), drafted by the
# lookup-pages-app-copy workflow against the LIVE app (iOS 2.5.1 main a2f10765, Mac 1.4.1 mac-companion c368db0b):
# every claim is free in the app unless the same sentence names Guardian Pro. Never claim an unreleased build here.
# Claim changes need Ryan's read. Placed after the FAA answer so the FAA text stays first on a phone.
PRO = '<a href="/pricing.html">Guardian Pro</a>'
_FILL = ("You review every field and submit it yourself. Your first MedXPress autofill is free for 7 days from your "
         f"first Fill. After that, autofill every renewal is part of {PRO}.")
_DEFER = ("If the FAA defers your medical, you can track the letter in the app too: the date, the response time it "
          "states and what it asks for. Free.")
_NOT_ADVICE = ("The app tracks the cited FAA requirements and your progress against them. It does not decide your "
               "eligibility or tell you what to do.")
APP_BLOCKS = {
    "med": ("Getting MedXPress ready?", [
        "Pilot Medical Guardian keeps this same FAA medication reference in the app, next to your own medication list. "
        "Your list is still there at your next renewal. Free.",
        "The app can also fill your medications into MedXPress Item 17. " + _FILL]),
    "cond": ("Tracking a Special Issuance?", [
        "Open any of these {n_si} conditions in Pilot Medical Guardian to read what the FAA asks for, with the source. Free.",
        f"With {PRO}, you track your own. See what's coming up for your condition, from the FAA's published requirements. "
        "Store physician letters and test results. Track what you've sent to the FAA, and get alerted when those "
        "requirements change.",
        _DEFER, _NOT_ADVICE]),
    "adhd": ("Gathering your ADHD paperwork?", [
        "ADHD is one of the Special Issuance conditions in Pilot Medical Guardian. Open it to read what the FAA asks for, "
        "with each item cited to its FAA source and a link to the FAA's own ADHD page. Free.",
        f"With {PRO}, you track your ADHD Special Issuance: mark each item done, keep your specialist's report and test "
        "results with the item they belong to, and add your Authorization dates from your FAA letter.",
        _DEFER, _NOT_ADVICE]),
    # DRAFT 2026-11-29, NOT yet approved by Ryan (osa-page branch): the ADHD block's claims with the app's own OSA
    # condition. Checked against the live app's SI preview (iOS main a2f10765, SILockedPreviewView: "What the FAA
    # asks for", each requirement's sourceCitation, the condition's FAA page) and content v1 si-osa
    # ("Obstructive Sleep Apnea on CPAP": si-osa-compliance-report testResult, si-osa-physician-letter physicianLetter).
    "sleep-apnea": ("Gathering your sleep apnea paperwork?", [
        "Obstructive Sleep Apnea on CPAP is one of the Special Issuance conditions in Pilot Medical Guardian. Open it "
        "to read what the FAA asks for, with each item cited to its FAA source and a link to the FAA's own sleep apnea "
        "page. Free.",
        f"With {PRO}, you track your sleep apnea Special Issuance: mark each item done, keep your PAP device report and "
        "your physician's report with the item they belong to, and add your Authorization dates from your FAA letter.",
        _DEFER, _NOT_ADVICE]),
    "ame": ("Booking your exam?", [
        "You submit Form 8500-8 through FAA MedXPress before your AME exam. Pilot Medical Guardian keeps your records, "
        "your medications, and your Item 18 answers organized before you sit down with your AME. Free.",
        "The app can also autofill MedXPress Items 1 to 19 from your own records. " + _FILL]),
    "ame-index": ("Looking for an AME near you?", [
        "This same list of {total} FAA examiner listings is in Pilot Medical Guardian, and I refresh it about once a "
        "month. Tap Use Current Location to sort it by distance from you, on your device. You can show only "
        "HIMS-trained AMEs and save your own AME. Free."]),
}
def store_badge(ct, platform):
    """Apple's official badge, the same link form as the duration page (platform=iphone mt=8, platform=mac mt=12)."""
    mt, img, alt, w = (("12", "mac-app-store.svg", "Download on the Mac App Store", 156) if platform == "mac"
                       else ("8", "app-store.svg", "Download on the App Store", 120))
    cls = "store-badge mac-desk" if platform == "mac" else "store-badge"
    return (f'<a class="{cls}" href="https://apps.apple.com/us/app/pilot-medical-guardian/id6772534988?platform={platform}'
            f'&amp;pt=128922811&amp;ct={ct}&amp;mt={mt}"><img src="/assets/badges/{img}" alt="{alt}" width="{w}" '
            f'height="40" loading="lazy"></a>')

# Medication app blocks (Ryan 12/11 "Just do the changes now", growth/2026-12-11-med-page-conversion.md): Apple's
# badges in place of the small "Free to download on the App Store" text link (the Mac badge from 700px up, first on
# a Mac), then the Windows line Ryan approved for the duration page on 11/29, word for word, shown only on a
# Windows computer. Android hides the badges and the header Download, on these pages only (site-v2.src.css).
# "Free to download." stays as plain text before the privacy line (the duration page's approved fineprint words).
BADGE_KINDS = {"med"}   # the medication list page; detail pages take med_card()
WIN_LINE = ('<p class="win-only">Doing MedXPress on this PC? Keep your records in the app on your iPhone, iPad, or Mac. '
            'A Chrome or Edge extension then fills in MedXPress here for you to review and submit. '
            '<strong>Needs Guardian Pro.</strong> <a href="/windows.html">How it works on a PC</a></p>')

# Medication page card (Ryan 12/22, med-add-from-web spec; it replaced the 12/13 download card in the same place): one
# card on every medication detail page, right after the FAA reference box (or My note, on a page with no FAA text) and
# before the Source section. The same on every page except the drug's name and slug.
# - The button opens pmg://medication/<slug> in the app (iPhone, iPad, Mac), where the pilot confirms before anything is
#   saved. The page never knows what is on anyone's list, and nothing is sent: the link carries the slug to the app only.
# - The address is NOT in the HTML. The link has data-med="<slug>" and no href, inside a hidden block; MED_ADD_JS gives
#   it the pmg:// address and shows it on an Apple browser only, so a PC, an Android phone or a crawler never meets a
#   scheme it cannot open. It reads html[data-os] (OS_HINT) first, so there is one Windows and Android test, not two.
# - Windows gets WIN_LINE's place in words: where to add it, and what the PC extension does. Android and everything else
#   keep the 12/13 behavior (no button; Android hides the App Store buttons). Android also reads which devices the app is for.
# - Apple's badges and the card's own App Store tag, seo-med-card, are unchanged from 12/13.
# - site-v2.css changed with this card WITHOUT a V bump: V sits in every page's <head>, and the spec wants the page above
#   the card byte for byte as it was. A returning visitor can hold the old file for 10 minutes (GitHub Pages max-age 600);
#   the button is the shared .links a.primary from site.css, so it already looks right without the new rules.
# HELD until an app build that answers the link is live on both App Stores: before that the button only opens the app.
# On the day it goes live set PAGES_CHANGED (sitemap dates, near the end of this file) AND "changed" in
# faa_pages/what-changed.json to that day and rebuild.
# iPhone and iPad went live first (2.5.5, 2026-12-27). While the newest release in what-changed.json has "macDate": null,
# a Mac does not get the button (1.4.4 would only open), it gets one line instead, and the What changed page says the
# Mac version is coming. The day the Mac store shows it: set macDate, PAGES_CHANGED and "changed", and rebuild.
with open(os.path.join(HERE, "what-changed.json"), encoding="utf-8") as _f:
    _WC0 = json.load(_f)["releases"][0]
MAC_SOON = _WC0["mac"] if _WC0["macDate"] is None else None
MED_CARD_CT = "seo-med-card"
MED_ADD_URL = "pmg://medication/"
WHAT_CHANGED = "/what-changed.html"
MED_ADD_JS = ('<script>(function(){try{var o=document.documentElement.getAttribute("data-os"),b=document.querySelector("#app .add-go"),'
              'a=b.querySelector("[data-med]");if(o!=="win"&&o!=="android"' + ('&&o!=="mac"' if MAC_SOON else "") +
              '&&/iPhone|iPad|iPod|Macintosh/.test(navigator.userAgent||"")){'
              f'a.href="{MED_ADD_URL}"+a.getAttribute("data-med");b.hidden=false}}'
              + ('else if(o==="mac")document.querySelector("#app .add-mac").hidden=false' if MAC_SOON else "") + '}catch(x){}})();</script>')
MED_CARD_MAC = f'<p class="add-s add-mac" hidden>On a Mac, the Add button comes with version {MAC_SOON}.</p>' if MAC_SOON else ""
MED_CARD_WIN = ('<p class="win-only">Add it on your iPhone, iPad, or Mac. On this PC, the Chrome or Edge extension fills MedXPress from that '
                'list. It does not add medications. <strong>Needs Guardian Pro.</strong> <a href="/windows.html">How it works on a PC</a></p>')
MED_CARD_ANDROID = '<p class="android-only">The app is for iPhone, iPad, and Mac.</p>'
def card_name(s):
    """A drug's name in the card. A phone may break the line after a slash, so amphetamine/dextroamphetamine and the like
    never split inside a word."""
    return e(s).replace("/", "/<wbr>")

def med_card(m):
    g, slug = m["genericName"], slugs[m["genericName"]]
    return (f'<section class="app-block app-card" id="app" aria-labelledby="app-h"><h2 class="app-h" id="app-h">Add {card_name(cap1(g))} in the app</h2>'
            f'<p>Medication tracking is free. The list stays on your devices and in your own iCloud. You confirm before it is saved. '
            f'If {card_name(g)} is already on your list, the app opens it or asks before adding another. '
            f'When I add new FAA wording for a saved drug, the app can mark it "New FAA wording."</p>'
            f'<div class="add-go" hidden><div class="links"><a class="primary" data-med="{slug}">Add {card_name(cap1(g))}</a></div>'
            f'<p class="add-s">Opens Pilot Medical Guardian. You confirm before it is saved. Needs the latest version of the app.</p></div>{MED_CARD_MAC}{MED_ADD_JS}{MED_CARD_WIN}{MED_CARD_ANDROID}'
            f'<p class="add-more"><a href="{WHAT_CHANGED}">What changed</a></p><p class="app-dl">Download free</p>'
            f'<div class="links app-badges">{store_badge(MED_CARD_CT, "iphone")}{store_badge(MED_CARD_CT, "mac")}</div></section>')

_DATA_MED = re.compile(r'data-med="([^"]*)"')
def add_problems(doc, slug, known):
    """What is wrong with one medication page's Add button ([] = nothing). slug: the page's own; known: every slug that has
    a v1/medications.json entry. Pure, so --check can also prove it catches a bad page (add_controls)."""
    out, found = [], _DATA_MED.findall(doc)
    if len(found) != 1:
        out.append(f"{len(found)} Add buttons, not one")
    out += [f"the Add button's slug has no v1/medications.json entry: {x}" for x in found if x not in known]
    out += [f"the Add button is for {x}, not this page's drug" for x in found if x in known and x != slug]
    if doc.count(f'<div class="add-go" hidden><div class="links"><a class="primary" data-med="{slug}">') != 1 or doc.count(MED_ADD_JS) != 1:
        out.append("the Add button is not hidden until the Apple-only script shows it")
    if doc.lower().count("pmg:") != doc.count(MED_ADD_JS):
        out.append("a pmg: address outside the Apple-only script")
    if doc.count(f'<p class="add-more"><a href="{WHAT_CHANGED}">') != 1:
        out.append("no What changed link in the card")
    return out

def add_controls(m):
    """Negative controls, run on every --check: add_problems passes the real card and catches each bad one."""
    slug, good, known = slugs[m["genericName"]], med_card(m), set(slugs.values())
    other = next(x for x in known if x != slug)
    btn = f'data-med="{slug}"'
    bad = {"an unknown slug": good.replace(btn, 'data-med="not-a-drug"'), "another drug's slug": good.replace(btn, f'data-med="{other}"'),
           "a second button": good + f'<a {btn}>Add</a>', "no button": good.replace(btn, ""),
           "a button every browser sees": good.replace(' hidden>', '>'), "an address in the HTML": good.replace(btn, f'{btn} href="{MED_ADD_URL}{slug}"'),
           "no script": good.replace(MED_ADD_JS, "")}
    fails = [k for k, doc in bad.items() if doc == good or not add_problems(doc, slug, known)]
    # The entry is gone from v1/ but its page is still there.
    if not add_problems(good, slug, known - {slug}):
        fails.append("a page whose entry is gone")
    if add_problems(good, slug, known):
        fails.append("(the real card does not pass)")
    return fails

def app_block(kind, ct, **fill):
    """The approved "how the app helps" block: heading, paragraphs, then the privacy line and the store link
    (medication blocks: the store badges and the Windows line, then the privacy line)."""
    h, paras = APP_BLOCKS[kind]
    body = "".join(f"<p>{x.format(**fill) if fill else x}</p>" for x in paras)
    if kind in BADGE_KINDS:
        return (f'<section class="app-block" id="app" aria-labelledby="app-h"><h2 class="app-h" id="app-h">{e(h)}</h2>{body}'
                f'<div class="links app-badges">{store_badge(ct, "iphone")}{store_badge(ct, "mac")}</div>{WIN_LINE}'
                f'<p class="app-line"><img src="/logo-96.png" alt="" width="24" height="24" loading="lazy">'
                f'<span>Free to download. Your health data stays on your device and your own iCloud.</span></p></section>')
    return (f'<section class="app-block" id="app" aria-labelledby="app-h"><h2 class="app-h" id="app-h">{e(h)}</h2>{body}'
            f'<p class="app-line"><img src="/logo-96.png" alt="" width="24" height="24" loading="lazy">'
            f'<span>Your health data stays on your device and your own iCloud. '
            f'<a href="{appstore(ct)}">Free to download on the App Store</a></span></p></section>')

def related_links(guides, lookups):
    """Related-links card (site.css .related-links): existing guide and lookup labels only."""
    def col(eyebrow, hrefs, links):
        label = dict(links)
        return (f'<div><p class="eyebrow">{eyebrow}</p><ul>' +
                "".join(f'<li><a href="{h}">{label[h]}</a></li>' for h in hrefs) + "</ul></div>")
    return (f'<nav class="related-links" aria-label="Related pages">{col("Guides", guides, GUIDE_LINKS)}'
            f'{col("Free lookups", lookups, LOOKUP_LINKS)}</nav>')

NEUTRAL = "This is what the FAA publishes, not a determination about you. Your AME decides."

# "Preflight your medical" (Ryan 12/13): one short line after the answer and its FAA source on every medication and
# condition page, pointing to the free checklist. Wording is Ryan's, word for word. Reuses .related, so no CSS change.
PREP_LINK = '<p class="related prep-link">Getting ready for your medical? <a href="/medxpress-checklist.html">Use the free checklist</a>.</p>'

# ---------------------------------------------------------------- medications
slugs, seen = {}, collections.Counter()
for m in MEDS:
    s = slugify(m["genericName"]); seen[s] += 1
    slugs[m["genericName"]] = s if seen[s] == 1 else f"{s}-{seen[s]}"
by_cat = collections.defaultdict(list)
for m in MEDS:
    by_cat[m["category"]].append(m)

def brand_str(brands, limit=3):
    if not brands: return ""
    return ", ".join(brands) if len(brands) <= limit else ", ".join(brands[:limit]) + f" and {len(brands) - limit} more"

# Google titles and descriptions (Ryan 11/29 "Yes, publish them"; drafted from Search Console queries by 2 agents,
# rules from the checker): people search "can pilots take X" and "X faa". Never "approved" or any verdict; the
# title does not change with a drug's status. Titles <= 60 chars, descriptions <= 155.
ROUTES = {"topical", "ophthalmic", "nasal", "oral", "inhalation", "inhaled", "implant", "intranasal swab"}
def med_name_parts(m):
    g = m["genericName"]
    brands = [b for b in (m.get("brandNames") or []) if not b.startswith("(")]
    purpose = None
    pm = re.match(r"^(.*?)\s*\((for [^)]*)\)$", g)
    if pm:
        g, purpose = pm.group(1), pm.group(2)
    own = None
    rm = re.match(r"^(.*?)\s*\(([^)]*)\)$", g)
    if rm:
        if rm.group(2) in ROUTES:
            g = f"{rm.group(1)} {rm.group(2)}"
        else:
            g, own = rm.group(1), rm.group(2)
    return g, own, brands, purpose

def med_names(g, own, brands, cap):
    """Name variants, longest first: own parenthetical (no brands) or up to N brands, then bare."""
    G = cap1(g) if cap else g
    if own:
        out = [f"{G} ({own})"] + ([f"{G} ({brands[0]})"] if brands else []) + [G]
    else:
        out = [f"{G} ({', '.join(brands[:k])})" for k in (3, 2, 1) if len(brands) >= k] + [G]
    return out, brands

# Entries whose faaStatusDescription holds no FAA words (SEO panel plan week 1, Ryan 11/30 "Yes go"): that sentence is
# OURS, and informationalNote is always ours (own_note). Both render under "My note" with the checked date, and such a
# page has no box labeled "FAA reference text". 13 on 11/30:
# - is_unlisted: amiodarone, buspirone, ciprofloxacin, colchicine, digoxin, dofetilide, febuxostat, flecainide,
#   levofloxacin, methimazole, propylthiouracil, sotalol ("Not individually listed in an FAA medication list...");
# - bupropion: no faaStatus and nothing quoted, only our pointer to the four products the FAA lists separately.
# NOT covered: the framing sentences we write beside quoted FAA words on other pages ("That is what the FAA publishes,
# not a determination about you." and the like) still sit in their FAA box, and --check does not test them.
# Web pages only: v1/ is unchanged (the app reads it). DRAFT wording for Ryan: "My note" and its "Checked <date>" line.
_QUOTE = re.compile(r'["“”]')
def is_unlisted(m):
    """The 12 "not individually listed" entries. Either signal counts, so a data change that drops one still keeps our
    words out of the FAA box. Titles and meta descriptions use only this test (bupropion's stay as they are)."""
    return bool(m.get("informationalOnly")) or "Not individually listed" in (m.get("faaStatusDescription") or "")

def ours_only(m):
    """True when faaStatusDescription holds no FAA words: an unlisted entry, or one with no faaStatus and no quoted text
    (bupropion on 11/30). The four weight-loss drugs with no faaStatus quote the FAA, so their FAA box stays."""
    return is_unlisted(m) or (m.get("faaStatus") is None and not _QUOTE.search(m.get("faaStatusDescription") or ""))

def faa_part(m):
    """What the FAA box shows: the JSON's FAA part ("" when the entry has none)."""
    return "" if ours_only(m) else m["faaStatusDescription"]

_SENT_DASH = re.compile(r"\s*\u2014\s*([a-z])")
def note_part(m):
    """Our sentences for "My note": an ours_only description, then informationalNote. No em dash on a public page
    (CLAUDE.md): the unlisted line's em dash becomes a full stop ("list. Informational only"), as v1 dofetilide reads."""
    parts = ([m["faaStatusDescription"]] if ours_only(m) else []) + ([own_note(m["informationalNote"])] if m.get("informationalNote") else [])
    return no_dash(_SENT_DASH.sub(lambda g: ". " + g.group(1).upper(), "\n\n".join(parts)))

# 2C (Ryan 11/30, approvals wave 2): bupropion's note names the four products the FAA lists separately; each name
# links to that product's own entry. Website only: v1/ is unchanged (the app reads it). No new words: a link wraps
# the note's own text, found exactly once. If v1/ rewords the sentence or drops an entry, that link is left out with a
# ::warning:: (a v1/ change never stops the build); --check proves the note's text, tags stripped, still equals the
# JSON text, and that every link in My note opens a medication page that exists.
NOTE_LINKS = {
    "bupropion": (("Wellbutrin SR/ER for depression", "bupropion SR/ER (as an antidepressant)"),
                  ("Wellbutrin IR", "bupropion IR (immediate release)"),
                  ("Zyban for smoking cessation", "bupropion SR (for smoking cessation)"),
                  ("Contrave for weight loss", "bupropion + naltrexone (for weight loss)")),
}
note_link_warnings = []

def note_links(m, h):
    """Wrap each NOTE_LINKS phrase of this entry's My note HTML in a link to its entry's page."""
    for phrase, target in NOTE_LINKS.get(m["genericName"], ()):
        ph = e(phrase)
        if h.count(ph) != 1 or target not in slugs:
            note_link_warnings.append(f"{m['genericName']}: no link for {phrase!r} "
                                      f"({'the phrase is not in the note exactly once' if h.count(ph) != 1 else 'no entry ' + repr(target)})")
            continue
        h = h.replace(ph, f'<a href="/faa-medications/{slugs[target]}.html">{ph}</a>', 1)
    return h

def note_inner(m):
    """The inside of the "My note" section ("" when the entry has no note of ours); --check compares it too."""
    t = note_part(m)
    if not t:
        return ""
    lv = m["envelope"]["lastVerified"]
    return ('          <h2 class="my-note-h" id="my-note-h">My note</h2>\n'
            f'          <p class="my-note-d">Checked <time datetime="{lv[:10]}">{iso_nice(lv)}</time></p>\n{note_links(m, prose(t))}')

def med_title_desc(m):
    g, own, brands, purpose = med_name_parts(m)
    unlisted = is_unlisted(m)
    has_date = any(d for _, d in citation_parts(m["envelope"]["sourceCitation"]))
    names, br = med_names(g, own, brands, cap=True)
    tsuf = f" {purpose}: What the FAA Says" if purpose else (" for Pilots: FAA AME Guide Reference" if unlisted else " for Pilots: What the FAA Says")
    cands = [n for n in names if not (own is None and n.count(",") >= 2)]          # titles carry at most 2 brands
    title = next((n + tsuf for n in cands if len(n + tsuf) <= 60), None)
    if title is None and brands and len(brands[0] + tsuf) <= 60:
        title = brands[0] + tsuf
    title = title or cands[-1] + tsuf
    dnames, _ = med_names(g, own, brands, cap=False)
    def d_for(n):
        who = f"{purpose} in pilots" if purpose else "for pilots"
        if unlisted:
            return f"Whether FAA medication lists name {n}, and the AME Guide section cited instead, with the FAA source. For pilots. Information, not advice."
        if has_date:
            return f"What the FAA publishes on {n} {who}, with any wait time it lists, the FAA source and its date. Information, not advice."
        return f"What the FAA publishes on {n} {who}, with any wait time it lists and the FAA source. Information, not advice."
    desc = next((d_for(n) for n in dnames if len(d_for(n)) <= 155), None)
    if desc is None and brands:
        desc = d_for(brands[0]) if len(d_for(brands[0])) <= 155 else None
    return title, desc or d_for(dnames[-1])

# Search template 2 (Ryan's SEO brief 12/28): brand first, "FAA Guidance", for the <title>, description and og tags of the
# pages listed in MED_META_PAGES only. The H1, the page text and the MedicalWebPage data keep med_title_desc()'s wording.
# To extend it, add slugs to MED_META_PAGES (or set it to "all"); every rule below still applies. No wait time and no
# allowed / not allowed wording may enter here: FAA sources quoted on one page can list different waits.
MED_META_PAGES = {"guaifenesin", "pseudoephedrine", "tadalafil", "cyclobenzaprine", "dextromethorphan", "atorvastatin",
                  "naproxen", "cetirizine", "ibuprofen"}
MED_META_NEVER = {"oseltamivir"}   # the comparison page: keeps the first template even under "all"
MED_META_OWN = {   # written for one page; these win over the template
    "guaifenesin": ("Can Pilots Take Mucinex (Guaifenesin)? FAA Guidance",
                    "Looking up Mucinex (guaifenesin) before a flight? See the FAA MedGuide listing, the FAA's notes on "
                    "combination products, and links to the sources."),
    "pseudoephedrine": ("Sudafed (Pseudoephedrine) for Pilots: FAA Guidance",
                        "What does the FAA say about pilots taking Sudafed (pseudoephedrine)? Read the FAA MedGuide and "
                        "allergy guidance, with links to the original sources."),
}
def med_meta_new(m):
    """(title, description, "") from template 2, or (None, None, why) when the page has to keep its own."""
    g, own, brands, purpose = med_name_parts(m)
    old_title = med_title_desc(m)[0]
    if purpose or is_unlisted(m):
        return None, None, "a condition in the title, or an AME Guide Reference page"
    if own:
        return None, None, "a formulation or note in the name"
    used = [b for b in brands if b in old_title]          # the brand the title already shows comes first
    brand = (used or brands or [None])[0]
    names = [f"{brand} ({cap1(g)}) for Pilots: FAA Guidance", f"{brand} ({cap1(g)}) for Pilots"] if brand else [f"{cap1(g)} for Pilots: FAA Guidance"]
    title = next((t for t in names if len(t) <= 60), old_title)
    who = f"{brand} ({g})" if brand else g
    desc = next((d for d in (
        f"See the FAA guidance for pilots on {who}, including any listed wait times and cautions. From FAA sources; not medical advice.",
        f"See the FAA guidance for pilots on {who}, including any listed wait times. From FAA sources; not medical advice.",
        f"FAA guidance for pilots on {who}, with links to FAA sources. Not medical advice.") if len(d) <= 155), None)
    return (title, desc, "") if desc else (None, None, "no description fits 155 characters")

_MED_META, med_meta_kept = {}, []
def med_meta(m):
    """The <title> and description of one medication page. A page on template 2 goes back to its own title and description
    when the new ones would repeat another page's (med_meta_kept lists every page that kept its own, and why)."""
    if not _MED_META:
        old = {slugs[x["genericName"]]: med_title_desc(x) for x in MEDS}
        new = {}
        for x in MEDS:
            k = slugs[x["genericName"]]
            if k in MED_META_NEVER or not (MED_META_PAGES == "all" or k in MED_META_PAGES):
                continue
            t, d, why = (*MED_META_OWN[k], "") if k in MED_META_OWN else med_meta_new(x)
            if why:
                med_meta_kept.append((k, why))
            else:
                new[k] = (t, d)
        while True:   # drop every page of a clash, then look again, until nothing repeats
            now = {**old, **new}
            ts, ds = collections.Counter(t for t, _ in now.values()), collections.Counter(d for _, d in now.values())
            clash = [k for k in new if ts[new[k][0]] > 1 or ds[new[k][1]] > 1]
            if not clash:
                break
            for k in clash:
                del new[k]; med_meta_kept.append((k, "the new title or description would repeat another page's"))
        _MED_META.update({**old, **new})
    return _MED_META[slugs[m["genericName"]]]

def _cite_urls():
    """{exact document title: its one FAA address} from the data itself: every entry's links, plus each entry that cites
    a single document. A title seen with two addresses is left out."""
    seen = {}
    for x in MEDS:
        for l in x.get("links") or []:
            seen.setdefault(l["title"], set()).add(l["url"])
        p = citation_parts(x["envelope"]["sourceCitation"])
        if len(p) == 1:
            seen.setdefault(p[0][0], set()).add(x["envelope"]["sourceURL"])
    return {t: next(iter(u)) for t, u in seen.items() if len(u) == 1}

_CITE_URLS = {}
def citation_ld(m):
    """The JSON-LD citation list, each document with its own address (12/22, FAA_CHANGE_LOG_2026 section 16: 156 pages
    gave every document the first one's address). The entry's own link with that exact title comes first, then the one
    address the title has anywhere in the data; the first document otherwise keeps the entry's sourceURL, and any other
    unmatched document has no url (never a wrong one). Hidden data only: no visible change, so no lastmod change."""
    if not _CITE_URLS:
        _CITE_URLS.update(_cite_urls())
    env, own = m["envelope"], {l["title"]: l["url"] for l in m.get("links") or []}
    parts, out = citation_parts(env["sourceCitation"]), []
    for i, (t, _) in enumerate(parts):
        url = env["sourceURL"] if len(parts) == 1 else own.get(t) or _CITE_URLS.get(t) or (env["sourceURL"] if i == 0 else None)
        out.append({"@type": "CreativeWork", "name": no_dash(t), **({"url": url} if url else {})})
    return out

def cites_mg(m):
    """The entry cites the FAA MedGuide: one of its citation parts is the MedGuide (FAA MedGuide, Guide for Aviation
    Medical Examiners ...). Its page links the MedGuide table (approvals wave 2)."""
    return any(t.startswith("FAA MedGuide") for t, _ in citation_parts(m["envelope"]["sourceCitation"]))

# One more FAA sentence on one page (Ryan 12/28: "add the FAA's own sentence about DM / dextromethorphan products, quoted
# exactly, with a link to the FAA source page"). Website only: the app's entry is v1/ content and is not touched here. The
# words are the FAA OTC guide's Cough row, read from the FAA's PDF on DM_CHECKED. The dextromethorphan entry quotes the same
# sentence and check-content-fidelity.py re-reads that one against the FAA, so when the entry no longer carries it the box
# comes off the page (with a build warning) instead of showing old FAA words.
DM_PAGE = "guaifenesin"
DM_FAA = ("If the label states PM (for nighttime use) or DM (containing dextromethorphan), you should not fly while using these "
          "medications and for at least 5 dosage intervals after the last dose (see Dosage Interval Timetable).")
DM_URL = "https://www.faa.gov/pilots/medical_certification/media/OTCMedicationsforPilots.pdf"
DM_CHECKED = "2026-12-28"
DM_CHANGED = "2026-12-28"   # set it to the day the box goes live
def dm_box(slug):
    if slug != DM_PAGE:
        return ""
    entry = next((x for x in MEDS if x["genericName"] == "dextromethorphan"), None)
    if not entry or DM_FAA.split(" (see Dosage")[0] not in entry["faaStatusDescription"] or entry["envelope"]["sourceURL"] != DM_URL \
            or "08-28-2024" not in entry["envelope"]["sourceCitation"]:   # the date the box prints
        print("::warning title=DM sentence::the dextromethorphan entry no longer quotes DM_FAA from DM_URL; the box is off the Mucinex page until it is re-read")
        return ""
    return (f'\n        <section class="also-faa" aria-labelledby="dm-h" style="margin:var(--v-3) 0 0;padding:16px 24px 4px;background:var(--v-surface);'
            f'border:1px solid var(--v-line);border-left:4px solid var(--v-accent);border-radius:var(--v-r-l)">'
            f'<h2 class="h-s" id="dm-h" style="margin:0 0 6px">If the label says DM (dextromethorphan)</h2>'
            f'<p style="margin:0 0 10px;font-size:1.125rem;line-height:1.6">&quot;{e(DM_FAA)}&quot;</p>'
            f'<p style="margin:0 0 12px;font-size:.9375rem;line-height:1.6;color:var(--v-ink-2)">Source: <a href="{e(DM_URL)}" rel="noopener">FAA Over-the-Counter (OTC) Medications Reference Guide{I_EXT}</a> '
            f'(updated 08-28-2024), checked {iso_nice(DM_CHECKED)}. See also <a href="/faa-medications/dextromethorphan.html">Dextromethorphan (Delsym)</a>.</p></section>')

# "Get the app" near the top and at the bottom of the six most visited medication pages (Ryan 12/28: the 10 highest-traffic
# pages). The other four of the ten are hand-written; home and the MedXPress guide already had a store button in both places.
# One tag for all six: Apple hides a campaign with fewer than five downloads, so a tag per drug would show nothing. retag.js
# turns web-med into seo-med for a visit from a search, the row these pages already report under.
GET_APP = {"oseltamivir", "azithromycin", "amoxicillin", "doxycycline", "guaifenesin", "finasteride"}
GET_APP_LINK = ('<a class="primary get-app" href="https://apps.apple.com/app/apple-store/id6772534988?pt=128922811&amp;ct=web-med&amp;mt=8">'
                'Get the app</a>')
def get_app(slug): return f'<div class="links get-app-row">{GET_APP_LINK}</div>' if slug in GET_APP else ""

def med_page(m):
    g, slug, env = m["genericName"], slugs[m["genericName"]], m["envelope"]
    G = cap1(g)
    brands = m.get("brandNames") or []
    bshort = brand_str(brands)
    head = f"{G} ({bshort})" if bshort else G
    title, desc = med_title_desc(m)
    _old_desc = (f"{head} and the FAA medical for pilots: the FAA reference text, the FAA source document and its date, "
            f"and when I last checked it. Information, not advice.")
    crumb_html, crumb_ld = crumbs([("Home", "/"), ("FAA medications", "/faa-medications/"), (G, None)])
    faa, inner = faa_part(m), note_inner(m)
    note = f'<section class="my-note" aria-labelledby="my-note-h">\n{inner}\n        </section>' if inner else ""
    box = f'        <section class="faa-text" aria-label="FAA reference text">\n{prose(faa)}\n        </section>' if faa else ""
    # The FAA box, then the Add card (12/22), then its Source panel; "My note" goes below the source. With no FAA
    # text, the note takes the box's place, above the card and the source it points to ("cited below").
    top, below = (box, f"\n        {note}" if note else "") if faa else (f"        {note}", "")
    dm = dm_box(slug)
    if dm:   # between the FAA box and the card, so the FAA box closes on its own
        top = top.replace('<section class="faa-text"', '<section class="faa-text" style="border-bottom:1px solid var(--v-line);border-radius:var(--v-r-l)"', 1) + dm
    # With no FAA text on the page, "This is what the FAA publishes" would not be true: the short line only.
    neutral = "Your AME decides." if not faa or "not a determination about you" in (faa + note_part(m)) else NEUTRAL
    parts = citation_parts(env["sourceCitation"])
    dates = []
    for _, d in parts:
        if d and (d, short_date(*d)) not in dates:
            dates.append((d, short_date(*d)))
    checked_short, checked_long = iso_short(env["lastVerified"]), iso_nice(env["lastVerified"])
    age = (TODAY - datetime.date.fromisoformat(env["lastVerified"][:10])).days
    stale = (f'\n          <p class="src-meta"><strong>Re-check pending.</strong> It has been more than {STALE_DAYS} days since my last check. Rely on the FAA source linked above.</p>') if age > STALE_DAYS else ""
    # Trust strip: visible above the fold on a phone.
    tr = []
    if dates:
        lab = "FAA document updated" if len(dates) == 1 else "FAA documents updated"
        tr.append(f'<span><span class="t-k">{lab}</span> ' + "; ".join(f'<time datetime="{y}-{mo}-{da}">{t}</time>' for (y, mo, da), t in dates) + '</span>')
    tr.append(f'<span><span class="t-k">Checked</span> <time datetime="{env["lastVerified"][:10]}">{checked_short}</time></span>')
    tr.append(f'<a href="{e(env["sourceURL"])}" rel="noopener">FAA source{I_EXT}</a>')
    trust = '<p class="trust">' + "".join(tr) + "</p>"
    meta = " · ".join(x for x in (", ".join(brands), m["category"]) if x)
    mx = ""
    if m.get("medxpressName"):
        n = m["medxpressName"]
        mx = (f'<div class="mx"><p>In MedXPress, this is listed as: <b class="mx-name">{e(n)}</b></p>'
              f'<button type="button" class="cp" data-copy="{e(n)}" aria-label="Copy {e(n)}">'
              f'<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 3.5v-.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h.5"/></svg>'
              f'<span class="cp-l">Copy</span></button></div>')
    cites = "".join(f'<li>{e(no_dash(t))}</li>' for t, _ in parts)
    links = ""
    if m.get("links"):
        links = ('<h2 class="h-s">Related FAA documents</h2><ul class="doc-links">' + "".join(
            f'<li><a href="{e(l["url"])}" rel="noopener">{e(l["title"])}{I_EXT}</a></li>' for l in m["links"]) + "</ul>")
    rel = [x for x in by_cat[m["category"]] if x is not m][:8]
    related = ""
    if rel:
        related = ('<p class="related"><span class="t-k">Same category</span> ' + ", ".join(
            f'<a href="/faa-medications/{slugs[x["genericName"]]}.html">{e(cap1(x["genericName"]))}</a>' for x in rel) + "</p>")
    nearby = ('<p class="related"><span class="t-k">Nearby, A to Z</span> ' + ", ".join(
        f'<a href="/faa-medications/{slugs[x["genericName"]]}.html">{e(cap1(x["genericName"]))}</a>' for x in az_neighbors(m))
        + f', <a href="/faa-medications/">all {len(MEDS)} medications</a></p>')
    cps = [cp for cp in CPAGES if m in cp_meds(cp)]
    if cps:
        related += "".join(f'<p class="related"><span class="t-k">FAA documents</span> <a href="{cpage_url(cp)}">{e(cp["h1"])}</a></p>' for cp in cps)
    if cites_mg(m):   # approvals wave 2: every entry that cites the MedGuide links the MedGuide table, same line format
        related += f'<p class="related"><span class="t-k">FAA documents</span> <a href="{MG_PATH}">{e(MG_LINK)}</a></p>'
    body = tool_band(lookup_bar()) + "\n" + head_block(crumb_html, e(title), extra=f'<p class="meta-line">{e(meta)}</p>{trust}{mx}{get_app(slug)}')
    body += f"""
  <div class="v2-main">
    <div class="wrap wide">
      <div class="answer">
{top}
        {med_card(m)}
        <div class="src">
          <p class="src-h">Source</p>
          <ul class="src-list">{cites}</ul>
          <p class="src-meta"><a href="{e(env['sourceURL'])}" rel="noopener">Open the FAA source{I_EXT}</a><span class="src-url">{e(env['sourceURL'].replace('https://', ''))}</span></p>
          <p class="src-meta">Last checked against the FAA source on {checked_long}.</p>{stale}
        </div>{below}
        <p class="neutral">{neutral}</p>
        {PREP_LINK}
        {links}
        {related}
        {nearby}
        {related_links(("/medxpress-guide.html", "/medxpress-checklist.html"), ("/aviation-medical-examiners/",))}{get_app(slug)}
      </div>
    </div>
  </div>
  </main>"""
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "MedicalWebPage", "name": title, "description": desc,
        "url": f"{SITE}/faa-medications/{slug}.html", "lastReviewed": env["lastVerified"][:10],
        # Substance, not Drug: schema.org Drug is a Product subtype, so Google read every page as a
        # Product snippet missing offers/review/aggregateRating (Rich Results Test 2026-11-16). We sell nothing here.
        "about": {"@type": "Substance", "name": g, **({"alternateName": brands} if brands else {})},
        "citation": citation_ld(m),
        "publisher": {"@type": "Organization", "name": "Pilot Medical Guardian", "url": SITE + "/"},
    }]}
    # sitemap lastmod: the pages whose FAA box became "My note" changed for a reader on NOTE_CHANGED; no other page did.
    lastmod = max(env["lastVerified"][:10], NOTE_CHANGED) if ours_only(m) else env["lastVerified"][:10]
    if cites_mg(m):   # the MedGuide table link line (MG_LINKS_CHANGED) is a visible change on these pages only
        lastmod = max(lastmod, MG_LINKS_CHANGED)
    if dm:
        lastmod = max(lastmod, DM_CHANGED)
    return page(f"/faa-medications/{slug}.html", *med_meta(m), body, ld, "seo-med", "med", lastmod)

# Internal links so Google finds every medication page (Hub 11/29, Ryan: "Get the SEO numbers up ASAP").
# URL Inspection 11/29: only 204 of 597 medication pages indexed; 282 "Discovered, not indexed", 111 unknown.
# Each page linked to ~4 others; now each also links its 4 A-to-Z neighbors on each side, so every page has
# inbound links from 8 others. The most-searched pages Google had not read get the medication row (MED SEEDS)
# on six pages it rereads (patch_med_seeds, near the end of this file).
_AZ = []
def az_neighbors(m, n=4):
    if not _AZ:
        _AZ.extend(sorted(MEDS, key=lambda x: sort_key(x["genericName"])))
    i, L = _AZ.index(m), len(_AZ)
    return [_AZ[(i + k) % L] for k in list(range(-n, 0)) + list(range(1, n + 1))]

# Browse by type (Hub 11/30, Ryan: "DRIVE UP THE DOWNLOADS!": make /faa-medications/ the hub for "faa medication
# list" searches). DRAFT wording for Ryan. The category field is our own wording (320 values); this folds them into
# plain types to browse. Type names are ours, never an FAA grouping, and the hub shows no FAA status at all: the
# medication page quotes the FAA. A medication sits in exactly one type, so every medication page gets one more
# link from the hub. Exact categories first, then the first rule that matches (specific before general). A category
# nothing places lands in "Other" and the build prints it, so a new medication gets its type on purpose.
MED_TYPES = {
    "adhd": "ADHD", "allergy": "Allergy, cold and cough", "antibiotics": "Antibiotics",
    "mood": "Antidepressants and anxiety", "antiinfective": "Antivirals, antifungals and antiparasitics",
    "asthma": "Asthma and COPD", "immune": "Immune system and biologics",
    "bladder": "Bladder, prostate and erectile dysfunction", "heart": "Blood pressure and heart",
    "thinners": "Blood thinners", "cholesterol": "Cholesterol", "diabetes": "Diabetes and weight loss", "eyes": "Eyes",
    "gout": "Gout", "hormones": "Hormones and reproductive health", "migraine": "Migraine and headache",
    "muscle": "Muscle relaxants", "nausea": "Nausea and motion sickness", "bone": "Osteoporosis and bone",
    "pain": "Pain relievers", "parkinsons": "Parkinson’s and restless legs", "smoking": "Quitting smoking",
    "seizure": "Seizure and nerve pain", "skin": "Skin", "sleep": "Sleep and wakefulness", "steroids": "Steroids",
    "stomach": "Stomach and digestion", "thyroid": "Thyroid", "vaccines": "Vaccines",
    "vitamins": "Vitamins and supplements", "other": "Other",
}
MED_TYPE_EXACT = {
    "Anticholinergic": "other", "Opioid antidote": "other", "Saliva stimulant (dry mouth)": "other",
    "Topical anti-inflammatory (canker sores)": "other", "Nasal antiseptic": "other",
    "Hormone therapy (topical)": "hormones", "Topical analgesic": "pain", "Medical food (osteoarthritis)": "pain",
    "NSAID + stomach protectant": "pain", "Topical anesthetic (mouth / throat)": "allergy",
    "Antiviral (RSV, inhaled)": "antiinfective", "Antimalarial (arthritis)": "immune",
    "Corticosteroid (nasal; oral or enema for colitis)": "steroids", "BTK inhibitor (hives)": "skin",
    "Enzyme replacement (CSID)": "stomach", "Wakefulness agent": "sleep",
    "Central alpha-agonist (hypertension/ADHD)": "heart",   # guanfacine: the FAA lists it with the blood pressure drugs
    "Oral retinoid (acne)": "skin", "Histamine analog (vertigo)": "nausea",
}
MED_TYPE_RULES = [(re.compile(rx), k) for rx, k in (
    (r"eye|glaucoma", "eyes"), (r"vaccine", "vaccines"), (r"adhd", "adhd"),
    (r"anticonvulsant|gabapentinoid", "seizure"), (r"migraine|headache", "migraine"), (r"muscle relaxant", "muscle"),
    (r"antidepressant|depression|anxi", "mood"), (r"insomnia|sleep", "sleep"), (r"smoking|nicotine replacement", "smoking"),
    (r"cholesterol|triglyceride", "cholesterol"), (r"diabet|weight loss|insulin", "diabetes"),
    (r"anticoagulant|antiplatelet", "thinners"),
    (r"hypertension|blood pressure|angina|arrhythm|cardiac|diuretic|beta blocker", "heart"),
    (r"osteoporosis|bisphosphonate|hypophosphatasia", "bone"), (r"thyroid", "thyroid"), (r"gout", "gout"),
    (r"parkinson|dopamine agonist", "parkinsons"), (r"asthma|copd|bronchodilator|inhaled", "asthma"),
    (r"^topical|\(topical\)|^antiseptic$|psoralen", "skin"), (r"nausea|antiemetic|motion sickness", "nausea"),
    (r"allerg|antihistamine|decongestant|cough|rhinitis|runny nose|throat|nasal", "allergy"),
    (r"corticosteroid", "steroids"),
    (r"interleukin|tnf|jak inhibitor|immunosuppressant|biologic|t-cell|cd20|pde4|adhesion-molecule", "immune"),
    (r"gerd|antacid|ulcer|pylori|laxative|stool|diarrh|digestive|pancreatic|\bibs\b|\bibd\b|colitis|gallstone|gas\b|stomach|aminosalicylate", "stomach"),
    (r"antibiotic|difficile", "antibiotics"), (r"antivir|antifungal|antimalarial|anthelmintic", "antiinfective"),
    (r"bph|bladder|urinary|erectile|5-alpha", "bladder"),
    (r"hormon|contracept|estrogen|androgen|fertility|menopause|serm|aromatase|oxytocin|iud", "hormones"),
    (r"nsaid|analgesic|antipyretic|cox-2", "pain"), (r"supplement|vitamin|iron|magnesium|calcium|potassium", "vitamins"))]
MED_INDEX_LEAD = '{n} medications, <a href="#types">by type</a> and <a href="#a-z">A to Z</a>. '   # DRAFT for Ryan
TYPES_NOTE = "My own grouping, not the FAA’s. Open a type to see its medications."                  # DRAFT for Ryan
# The FAA's own medication list, linked, never quoted (CONTENT_PIPELINE2.md 0.6: link to the FAA, don't host). People
# searching "faa medication list" often want it, and the hub never pointed to it. Both halves are the app's shipped
# Medications screen wording ("About medication status", MedicationsView.swift): the "FAA-approved" sentence and the
# "Open the FAA MedGuide" link. DRAFT for Ryan.
MEDGUIDE = "https://www.faa.gov/ame_guide/medguide"
MED_INDEX_FAA = ('Nothing here means a medication is <span class="nw">“FAA-approved.”</span> '
                 f'<a href="{MEDGUIDE}" rel="noopener">Open the FAA MedGuide{I_EXT}</a>')
unplaced_types = set()

def med_type(cat):
    if cat in MED_TYPE_EXACT:
        return MED_TYPE_EXACT[cat]
    c = cat.lower()
    k = next((k for rx, k in MED_TYPE_RULES if rx.search(c)), None)
    if k is None:
        unplaced_types.add(cat)
    return k or "other"

def types_block():
    """Hub section: one entry per type (A to Z, Other last); an entry opens in place to its medications' links.
    Names only, first brand muted, no status. Outside #dl, so the filter never counts these links twice.
    No details[name]: one-open-at-a-time closed a long list ABOVE the tapped type, and on a phone that threw the
    tapped header off the top of the screen (375x812 touch emulation: Allergy open, Diabetes tapped at 400 px, its
    header landed at -698 px with scroll anchoring and -721 px without, which is iOS Safari before 27). Each type
    opens and closes on its own; several can be open at once."""
    groups = collections.defaultdict(list)
    for m in sorted(MEDS, key=lambda x: sort_key(x["genericName"])):
        groups[med_type(m["category"])].append(m)
    order = sorted((k for k in groups if k != "other"), key=lambda k: sort_key(MED_TYPES[k])) + [k for k in ("other",) if k in groups]
    def name(m):
        g, b = m["genericName"], [x for x in (m.get("brandNames") or []) if not x.startswith("(")]
        return e(cap1(g)) + (f" <span>({e(b[0])})</span>" if b and "(" not in g else "")
    chips = "".join(
        f'<details class="ty" id="t-{k}"><summary><h3>{e(MED_TYPES[k])}</h3><span class="ty-n">{len(groups[k])}</span></summary>'
        f'<ul class="ty-l">' + "".join(f'<li><a href="/faa-medications/{slugs[m["genericName"]]}.html">{name(m)}</a></li>' for m in groups[k])
        + "</ul></details>" for k in order)
    return (f'<section class="types" aria-labelledby="types"><h2 class="dg-h dg-h-l" id="types">Browse by type</h2>'
            f'<p class="dg-note">{TYPES_NOTE}</p><div class="ty-g">{chips}</div></section>')

def az_nav(letters):
    return '<nav class="az" aria-label="Jump to letter">' + "".join(
        f'<a href="#l-{"num" if L == "#" else L}">{L}</a>' for L in letters) + "</nav>"

def no_match(id_, tail):
    return f'<p id="{id_}" class="empty" hidden><b>No match for “<span data-q></span>”.</b> {tail}</p>'

# The hub's own last visible change (sitemap lastmod; PAGES_CHANGED stays for changes to every generated page).
# 2026-11-30: Browse by type and the FAA MedGuide line. Set it to the day a hub change goes live. The
# medication row (MED SEEDS) at the top carries its own date ("changed" in crawl_seeds.json); the later wins.
MED_INDEX_CHANGED = "2026-11-30"

def med_index():
    groups = collections.defaultdict(list)
    for m in sorted(MEDS, key=lambda x: sort_key(x["genericName"])):
        groups[letter_of(m["genericName"])].append(m)
    letters = sorted(groups, key=lambda L: (L == "#", L))
    secs = []
    for L in letters:
        rows = []
        for m in groups[L]:
            b = ", ".join(m.get("brandNames") or [])
            rows.append(f'<li data-k="{e(m["genericName"] + " " + b)}"><a href="/faa-medications/{slugs[m["genericName"]]}.html">'
                        f'<span class="d-m">{e(cap1(m["genericName"]))}</span><span class="d-s">{e(b)}</span>'
                        f'<span class="d-r">{e(m["category"])}</span></a></li>')
        secs.append(f'<section class="dg" data-group id="l-{"num" if L == "#" else L}"><h2 class="dg-h">{L}</h2><ul class="dense">{"".join(rows)}</ul></section>')
    crumb_html, crumb_ld = crumbs([("Home", "/"), ("FAA medications", None)])
    # DRAFT for Ryan (seo-copy-drafts, 11/29): aims at "faa medication list" and "faa medications". Never
    # "approved", and never wording that makes this the FAA's own list (the 11/18 retitle's reason): the
    # description asks the searcher's question. Not "What the FAA Says" on every entry: 12 are not named on
    # an FAA list (their pages say "FAA AME Guide Reference"), so the title says "FAA References".
    title = f"Pilot Medication List: FAA References for {len(MEDS)} Medications"
    if len(title) > 60:
        title = "Pilot Medication List: FAA References, A to Z"
    # DRAFT for Ryan (claim change, with the "My note" pages): "the reference text and its FAA source", not "the FAA
    # reference text and its source", since on the ours_only pages that text is my note. /lookups.html's Medications
    # card reuses this description (patch_lookups).
    desc = (f"Looking for an FAA medication list? Search {len(MEDS)} medications by brand or generic name and see "
            "the reference text and its FAA source. Information, not advice.")
    if len(desc) > 155:
        desc = desc.replace(f"Search {len(MEDS)} medications", "Look up a medication")
    body = tool_band(filter_bar("dl", "dl-none", "Filter medications by brand or generic name", "Filter by brand or generic name", len(MEDS), "medications"))
    body += "\n" + head_block(crumb_html, "Medication list for FAA medicals", MED_INDEX_LEAD.format(n=len(MEDS)) +
                              "Every entry shows the reference text the app uses, the FAA document it cites, and its date when the FAA gives one. "
                              f"On {sum(map(ours_only, MEDS))} entries that text is my own note, shown under “My note”. "   # DRAFT for Ryan
                              f'In <a href="{appstore("seo-med-index")}">Pilot Medical Guardian</a>, that same reference sits next to your own medication list, free. '
                              "Information, not advice: your AME decides.", checked_stamp(MEDS, "entry"), tail=MED_INDEX_FAA)
    body += f"""
  <div class="v2-main">
    <div class="wrap wide">
      {SEED_OPEN}
      {SEED_CLOSE}
      <p class="dg-note mg-hub">{MG_HUB} <a href="{MG_PATH}">{e(MG_NAME)}</a>.</p>
      {types_block()}
      <h2 class="dg-h dg-h-l" id="a-z">A to Z</h2>
      {az_nav(letters)}
      <div id="dl">
      {no_match('dl-none', 'Try the generic name, or check the spelling. If a medication is not here, ask your AME.')}
      {"".join(secs)}
      </div>
      <p class="neutral">{NEUTRAL}</p>
      {app_block('med', 'seo-med-index')}
    </div>
  </div>
  </main>"""
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "CollectionPage", "name": title, "description": desc, "url": SITE + "/faa-medications/", "numberOfItems": len(MEDS)}]}
    return page("/faa-medications/index.html", title, desc, body, ld, "seo-med", "med",
                max(max(x["envelope"]["lastVerified"] for x in MEDS)[:10], MED_INDEX_CHANGED, NOTE_CHANGED,   # the lead's "My note" line
                    SEEDS["changed"]))

# ---------------------------------------------------------------- conditions
def dispo_meta(d):
    items = d.get("examItems") or []
    item_s = (f'Item{"s" if len(items) > 1 else ""} {", ".join(items)}') if items else ""
    date_s = ""
    if d.get("updated"):
        y, mo, da = d["updated"].split("-")
        date_s = f'{d.get("dateWord") or "Updated"} {short_date(y, mo, da)}'
    return item_s, date_s

def cond_index():
    groups = collections.defaultdict(list)
    for d in sorted(DISPO, key=lambda x: sort_key(x["title"])):
        groups[letter_of(d["title"])].append(d)
    letters = sorted(groups, key=lambda L: (L == "#", L))
    secs = []
    for L in letters:
        rows = []
        for d in groups[L]:
            url = d["envelope"]["sourceURL"]
            item_s, date_s = dispo_meta(d)
            kind = "PDF" if url.lower().endswith(".pdf") else "Page"
            rows.append(f'<li data-k="{e(d["title"] + " " + item_s)}"><a href="{e(url)}" rel="noopener">'
                        f'<span class="d-m">{e(d["title"])}</span><span class="d-s">{e(item_s)}</span>'
                        f'<span class="d-r num">{e(date_s)}</span><span class="d-x">{kind}{I_EXT}</span></a></li>')
        secs.append(f'<section class="dg" data-group id="l-{"num" if L == "#" else L}"><h2 class="dg-h">{L}</h2><ul class="dense dense-c">{"".join(rows)}</ul></section>')
    si_rows = "".join(
        f'<li data-k="{e(s["displayName"] + " special issuance")}"><a href="{e(s["envelope"]["sourceURL"])}" rel="noopener">'
        f'<span class="d-m">{e(s["displayName"])}</span><span class="d-s">Special Issuance</span><span class="d-r"></span>'
        f'<span class="d-x">{"PDF" if s["envelope"]["sourceURL"].lower().endswith(".pdf") else "Page"}{I_EXT}</span></a></li>'
        for s in sorted(SI, key=lambda x: sort_key(x["displayName"])))
    crumb_html, crumb_ld = crumbs([("Home", "/"), ("FAA conditions", None)])
    title = "FAA AME Guide and Special Issuance Conditions, A to Z"
    desc = (f"All {len(DISPO)} FAA AME Guide disposition tables and {len(SI)} Special Issuance conditions, A to Z: ADHD, sleep apnea, "
            "syncope and more. Each opens the FAA document.")
    body = tool_band(filter_bar("cl", "cl-none", "Filter FAA conditions by name or exam item", "Filter by condition or exam item", len(DISPO) + len(SI), "entries"))
    body += "\n" + head_block(crumb_html, "FAA conditions, A to Z",
                              "The FAA's own disposition tables from the Guide for Aviation Medical Examiners, plus the Special Issuance conditions in the app. Every row opens the FAA document itself. I link, I don't paraphrase.", checked_stamp(DISPO + SI, "row"))
    body += f"""
  <div class="v2-main">
    <div class="wrap wide">
      <div id="cl">
      {az_nav(letters)}
      {no_match('cl-none', 'Try another word from the condition’s name, or an exam item number.')}
      <section class="dg" data-group id="si"><h2 class="dg-h dg-h-l">Special Issuance conditions <span class="num">{len(SI)}</span></h2><p class="dg-note">Each opens the FAA’s page for it.{cp_note()} In the app, reading what the FAA asks for on each of these is free. Tracking your own Special Issuance is part of {PRO}. More in my <a href="/special-issuance.html">FAA Special Issuance guide</a>.</p><ul class="dense dense-c">{si_rows}</ul></section>
      <h2 class="dg-h dg-h-l" id="tables">FAA disposition tables <span class="num">{len(DISPO)}</span></h2>
      {"".join(secs)}
      </div>
      <p class="fine">Titles, item numbers and dates are as the FAA publishes them. Links open faa.gov.</p>
      <p class="neutral">{NEUTRAL}</p>
      {app_block('cond', 'seo-conditions', n_si=len(SI))}
      {related_links(("/special-issuance.html", "/faa-medical-duration.html"), ("/faa-medications/",))}
    </div>
  </div>
  </main>"""
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "CollectionPage", "name": title, "description": desc, "url": SITE + "/faa-conditions/",
        "numberOfItems": len(DISPO) + len(SI)}]}
    return page("/faa-conditions/index.html", title, desc, body, ld, "seo-conditions", "cond",
                max(max(x["envelope"]["lastVerified"] for x in DISPO + SI)[:10], COND_INDEX_CHANGED))

# ---------------------------------------------------------------- condition pages (whole FAA documents)
# Ryan 2026-11-29 ("Do it now and publish now", ADHD first): one page per condition showing the FAA's own documents
# word for word, each block ONE FAA document with its link and the FAA's date. Our only wording: title,
# description, h1, lead, block labels and the page furniture below. Rules: docs repo CONTENT_PIPELINE2.md,
# "Public condition pages". Fidelity: scripts/check-condition-pages.py (fresh fetch, every line on its source,
# nothing on the FAA document left off). The hub rows still open faa.gov; the hub's note links these pages.
# The lookup opens the page for a condition whose FAA document it copies (write_index, 11/30).
_CP_DIR = os.path.join(SRC, "condition-pages")
CPAGES = ([json.load(open(os.path.join(_CP_DIR, f), encoding="utf-8")) for f in sorted(os.listdir(_CP_DIR)) if f.endswith(".json")]
          if os.path.isdir(_CP_DIR) else [])

def cpage_url(cp): return f"/faa-conditions/{cp['slug']}.html"

# Condition pages only (NEUTRAL elsewhere is unchanged): the copied FAA documents themselves describe AME and FAA
# actions (issue, defer), so "Your AME decides" alone would be narrower than the text below it (review 11/29).
COND_NEUTRAL = "This is what the FAA publishes, not a determination about you. Only your AME and the FAA can decide."
COND_FINE = ("Each document below is the FAA's text, word for word, with the FAA's bold type and links. Colors, underlines "
             "and check boxes are simplified. The \u201cRead it on this page\u201d and \u201cBack\u201d links are mine. Links with an arrow open the FAA's site.")
_FAA_HOST = re.compile(r"https?://([a-z0-9-]+\.)*faa\.gov/", re.I)

def cond_fine(cp):
    """COND_FINE, unchanged unless the FAA's own text links another site (sleep apnea page: aasm.org, YouTube), so the
    arrow sentence stays true. DRAFT wording for that case (2026-11-29), pending Ryan's read."""
    s = json.dumps([b["content"] for b in cp["blocks"]], ensure_ascii=False)
    urls = re.findall(r"\{a:([^}]*)\}", s) + re.findall(r'"u": "([^"]+)"', s)
    hosts = sorted({re.sub(r"^https?://(www\.)?([^/]+).*$", r"\2", u) for u in urls
                    if u.startswith("http") and not _FAA_HOST.match(u)})
    if not hosts:
        return COND_FINE
    return COND_FINE.replace("Links with an arrow open the FAA's site.",
                             f"Links with an arrow open the FAA's site, except the FAA's own links to {' and '.join(hosts)}, "
                             "which open those sites.")

def cp_note():
    if not CPAGES:
        return ""
    return (" Copied word for word on this site: " + ", ".join(
        f'<a href="{cpage_url(cp)}">{e(cp["name"])}</a>' for cp in sorted(CPAGES, key=lambda c: sort_key(c["name"]))) + ".")

def cp_meds(cp):
    k = cp.get("medCategory")
    return sorted((m for m in MEDS if k and k in (m.get("category") or "")), key=lambda m: sort_key(m["genericName"]))

_MARK = re.compile(r"\{b\}|\{/b\}|\{a:[^}]*\}|\{/a\}")
def _plain(t): return _MARK.sub("", t)
_LOCAL = {}   # FAA URL -> block id on the page being built: the FAA's own links to a document copied on the same page jump to it
def _md(line):
    """Escape one line of FAA text, then turn the FAA's own {b}bold{/b} and {a:URL}links{/a} into HTML."""
    out = []
    for tok in re.split(r"(\{b\}|\{/b\}|\{a:[^}]*\}|\{/a\})", line):
        if tok == "{b}": out.append("<strong>")
        elif tok == "{/b}": out.append("</strong>")
        elif tok.startswith("{a:"):
            u = tok[3:-1]
            if u in _LOCAL:
                out.append(f'<a class="inl" href="#{e(_LOCAL[u])}">')
            else:
                out.append(f'<a class="inl" href="{e(u)}" rel="noopener">')
                out.append("\x00ext")
        elif tok == "{/a}":
            out.append("</a>")
        else:
            out.append(e(tok))
    h = "".join(out)
    # the external-link arrow goes just before the closing tag of an external link
    while "\x00ext" in h:
        i = h.index("\x00ext"); j = h.index("</a>", i)
        h = h[:i] + h[i + 4:j] + I_EXT + h[j:]
    return h
def _br(t): return "<br>".join(_md(l) for l in t.split("\n"))

def cnode(nd):
    """One node of an FAA document: FAA heading line, paragraph, the FAA's link list, or a list (FAA numbering kept as text)."""
    if "h" in nd:
        return f'<p class="faa-h">{_br(nd["h"])}</p>'
    if "p" in nd:
        return f"<p>{_br(nd['p'])}</p>"
    if "links" in nd:
        lis = []
        for ln in nd["links"]:
            on = f'<a class="on-page" href="#{e(ln["on"])}">Read it on this page</a>' if ln.get("on") else ""
            lis.append(f'<li><a href="{e(ln["u"])}" rel="noopener">{e(ln["t"])}{I_EXT}</a>{on}</li>')
        return '<ul class="doc-links">' + "".join(lis) + "</ul>"
    if "list" in nd:
        lis = []
        for it in nd["items"]:
            if isinstance(it, str):
                lis.append(f"<li>{_br(it)}</li>")
            else:
                lis.append(f"<li>{_br(it['text'])}" + "".join(cnode(x) for x in it.get("sub", [])) + "</li>")
        return f'<ul class="faa-list faa-{e(nd["list"])}">' + "".join(lis) + "</ul>"
    if "table" in nd:
        # A small table inside a copied document (2026-11-29, sleep apnea "Two Machines" target goals): the FAA's rows
        # and cells, each cell the FAA's words, so no row is read as a phrase the FAA did not print (GOTCHAS_CONTENT §23).
        # DRAFT EXCEPTION, waiting for Ryan's read: his 11/29 rule (docs repo CONTENT_PIPELINE2.md, "Public condition
        # pages") says tables and charts are LINKED, not copied. If he says link, drop the two-machines block from
        # condition-pages/sleep-apnea.json. Either way, his answer goes into that rule's text when the page ships.
        # Whole-document tables and charts (disposition tables, flow charts) stay linked, not copied.
        return ('<table class="faa-table"><tbody>' + "".join(
            "<tr>" + "".join(f"<td>{_br(c)}</td>" for c in row) + "</tr>" for row in nd["table"]) + "</tbody></table>")
    raise ValueError(f"unknown condition-page node {sorted(nd)}")

def cunits(nodes):
    """Every string a block shows, in order (what --check compares the built page with)."""
    for nd in nodes:
        if "h" in nd: yield _plain(nd["h"])
        elif "p" in nd: yield _plain(nd["p"])
        elif "links" in nd: yield from (ln["t"] for ln in nd["links"])
        elif "table" in nd: yield from (_plain(c) for row in nd["table"] for c in row)
        else:
            for it in nd["items"]:
                if isinstance(it, str): yield _plain(it)
                else:
                    yield _plain(it["text"]); yield from cunits(it.get("sub", []))

# App Store token for a condition page. The SEO panel plan (Ryan 11/30 "Yes go") pools condition page installs
# into the conditions hub's ct=seo-conditions, so small pages clear Apple's 5-download floor together and no new
# token is added. ADHD keeps seo-adhd: it went live 11/29 under that token (SEO_METRICS marker). Pool it too only
# when Ryan says so.
COND_CT = {"adhd": "seo-adhd"}

def cond_page(cp):
    slug, ct, checked = cp["slug"], COND_CT.get(cp["slug"], "seo-conditions"), cp["checked"][:10]
    crumb_html, crumb_ld = crumbs([("Home", "/"), ("FAA conditions", "/faa-conditions/"), (cp["name"], None)])
    stale = (TODAY - datetime.date.fromisoformat(checked)).days > STALE_DAYS
    stamp = (f'<p class="stamp"><svg class="stamp-i" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7"/></svg>'
             f'<span><strong>FAA sources checked {iso_nice(checked)}.</strong> Dates on individual entries when the FAA provides one.</span></p>')
    meds = cp_meds(cp)
    _LOCAL.clear(); _LOCAL.update({b["url"]: b["id"] for b in cp["blocks"]})
    toc = ('<nav class="toc" id="on-this-page" aria-label="On this page"><p class="t-k">On this page</p><ul>' + "".join(
        f'<li><a href="#{e(b["id"])}">{e(b["label"])}</a></li>' for b in cp["blocks"])
        + (f'<li><a href="#meds">{e(cp["name"])} medications</a></li>' if meds else "")
        + '<li><a href="#app">In Pilot Medical Guardian</a></li></ul></nav>')
    blocks = []
    for b in cp["blocks"]:
        y, mo, da = b["date"].split("-")
        kind = "PDF" if b["kind"] == "pdf" else "page"
        trust = (f'<p class="trust"><span><span class="t-k">FAA {kind} dated</span> <time datetime="{b["date"]}">{short_date(y, mo, da)}</time></span>'
                 f'<span><span class="t-k">Checked</span> <time datetime="{checked}">{iso_short(checked)}</time></span>'
                 f'<a href="{e(b["url"])}" rel="noopener">FAA {kind}{I_EXT}</a></p>')
        old = (f'\n          <p class="src-meta"><strong>Re-check pending.</strong> It has been more than {STALE_DAYS} days since my last check. '
               f'Rely on the FAA source linked above.</p>') if stale else ""
        blocks.append(f"""
      <section class="answer cdoc" id="{e(b['id'])}" aria-labelledby="{e(b['id'])}-h">
        <h2 class="cdoc-h" id="{e(b['id'])}-h">{e(b['label'])}</h2>
        {trust}
        <div class="faa-text faa-doc" data-src="{e(b['url'])}">
<!-- faa:{b['id']} -->
{"".join(cnode(n) for n in b['content'])}
<!-- /faa:{b['id']} -->
        </div>
        <div class="src">
          <p class="src-h">Source</p>
          <ul class="src-list"><li>{e(b['cite'])}</li><li>FAA date: {e(b['dateText'])}</li></ul>
          <p class="src-meta"><a href="{e(b['url'])}" rel="noopener">Open the FAA {kind}{I_EXT}</a><span class="src-url">{e(b['url'].replace('https://', ''))}</span></p>
          <p class="src-meta">Last checked word for word against the FAA's copy on {iso_nice(checked)}.</p>{old}
          <p class="src-meta"><a href="#on-this-page">Back to the list of documents</a></p>
        </div>
      </section>""")
    medsec = ""
    if meds:
        medsec = (f'<h2 class="h-s" id="meds">{e(cp["name"])} medications in the free lookup</h2>'
                  '<p class="related"><span class="t-k">The FAA reference text, one page per medication</span> ' + ", ".join(
                      f'<a href="/faa-medications/{slugs[m["genericName"]]}.html">{e(cap1(m["genericName"]))}</a>' for m in meds) + "</p>")
    body = tool_band(lookup_bar()) + "\n" + head_block(crumb_html, e(cp["h1"]), e(cp["lead"]), stamp)
    body += f"""
  <div class="v2-main">
    <div class="wrap wide">
      <div class="answer">
        <p class="neutral">{COND_NEUTRAL}</p>
        <p class="fine">{cond_fine(cp)}</p>
        {toc}
      </div>{"".join(blocks)}
      <div class="answer cdoc-end">
        {PREP_LINK}
        {app_block(slug if slug in APP_BLOCKS else 'cond', ct, n_si=len(SI))}
        {medsec}
        {related_links(("/special-issuance.html", "/medxpress-checklist.html"), ("/faa-conditions/", "/faa-medications/", "/aviation-medical-examiners/"))}
      </div>
    </div>
  </div>
  </main>"""
    ab = cp.get("about") or {}
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "MedicalWebPage", "name": cp["title"], "description": cp["description"], "url": SITE + cpage_url(cp),
        "lastReviewed": checked,
        **({"about": {"@type": "MedicalCondition", "name": ab["name"], **({"alternateName": ab["alternateName"]} if ab.get("alternateName") else {})}} if ab.get("name") else {}),
        "citation": [{"@type": "CreativeWork", "name": b["cite"], "url": b["url"], "dateModified": b["date"]} for b in cp["blocks"]],
        "publisher": {"@type": "Organization", "name": "Pilot Medical Guardian", "url": SITE + "/"},
    }]}
    return page(cpage_url(cp), cp["title"], cp["description"], body, ld, ct, "cond", checked)

# ---------------------------------------------------------------- FAA MedGuide table (one page: the FAA's own rows)
# Ryan 2026-11-30 ("Yes go" to the SEO panel plan, week 2, and approvals list 6.3, which also counts as his ruling to
# show the MedGuide rows as a table, word for word). The FAA MedGuide (faa.gov/ame_guide/medguide) is a Tableau viewer
# that search engines cannot read row by row, and curl gets 403 from it, so the rows come from the pinned capture the
# fidelity checks already read (.fidelity-pinned/faa-medguide-v1.json). Method and history: docs repo
# content/audit/2026-10-05-medguide/README.md and FAA_CHANGE_LOG_2026.md sections 9 and 14; the capture method that
# works today (column "Link", decode by paneIndices/columnIndices, not by position) is in
# content/audit/2026-12-13-medguide/README.md and section 20. Nothing is fetched here.
# The FAA's Use column is left off (the plan: no colors or badges), so the build FAILS CLOSED: any row that is not
# Use = ALLOW for User = Pilot stops it. MedGuide 1.0 lists allowed medications only and the FAA says later versions
# add conditional and unacceptable ones, which must never land in this table looking like the rest (critic's gap).
# The capture is filtered to Use = ALLOW, and that filter would DROP such a row before the row check sees it, so each
# re-read must also record what the FAA showed about Use that day (MG_USE_SEEN, mg_use_findings; reviewer 11/30).
# NOTHING HERE WATCHES THE FAA: this script never fetches. The Monday digest (check-source-freshness.py) flags a new
# MedGuide date and never advances source-dates.json itself; until someone re-reads the table, the page keeps its rows
# and dates. A stop here also stops the Pages deploy, app content (v1/) included (.github/workflows/pages.yml). So
# an FAA-side change the records show (mg_findings: a Use choice other than ALLOW or a NOTE other than MG_USE_NOTE in
# MG_USE_SEEN, or a newer FAA date in source-dates.json, committed from the digest before the re-read) is a NARROW
# stop: the page is built with the Re-check pending line in place of its "All N rows" claim (mg_lead, mg_desc), a
# warning is printed (mg_warn), and the build and --check do not fail for that alone. Every other stop stays.
# Our wording: title, description, h1, lead, the column labels (the FAA MedGuide page's own terms), the letter
# headings, the "On this site" links, the fine print and the source box. Claim changes need Ryan's read.
# A row links to an entry only when that entry shows this row's own MedGuide values, form by form (mg_link_ok).
# --check proves the built page shows exactly the pinned rows (mg_check, with negative controls).
MG_FILE = os.path.join(SRC, ".fidelity-pinned", "faa-medguide-v1.json")
MG_URL = "https://www.faa.gov/ame_guide/medguide"
MG_PATH = "/faa-medications/medguide.html"
MG_CT = "seo-med"   # pooled with the medication pages (the plan: no new App Store tags); --check refuses any other ct
# The dates the page shows. When the FAA's MedGuide date changes: re-read the table in a browser session Ryan approves
# (12/13 README method), replace the pinned file if any row changed, add the re-read to its "reverified" note, record
# MG_USE_SEEN, advance source-dates.json, then update these together. The rows can also change under an UNCHANGED
# date (12/13: 11 new, 2 changed, page still 10/27); since then a weekly browser capture compares every row
# (scripts/check-medguide-rows.py, FAA_CHANGE_LOG_2026.md section 20). The build stops while they disagree with the
# pinned file, or with the registry by a missing, malformed, future or older date. A newer FAA date there (the
# digest's, committed before the re-read) puts the page in Re-check pending instead (mg_reg_findings).
MG_VERSION = "1.0"                                           # the FAA page: "This is version 1.0 of the MedGuide."
MG_FAA_DATE = "2026-10-27"
MG_FAA_DATE_TEXT = "Last updated: Tuesday, October 27, 2026"  # the FAA page's own date line (curl, 2026-11-29; again 2026-12-13)
MG_CAPTURED = "2026-12-13"       # rows read from the FAA's viewer: the pinned rows are the 12/13 capture (docs repo
                                 # content/audit/2026-12-13-medguide/README.md; 299 of its 312 rows byte-identical to the
                                 # first capture, "TABLE CAPTURED 2026-10-05", content 91f1f71)
MG_ROWS_CHECKED = "2026-12-13"   # every row re-read against the 10/27 page: 312 Pilot rows, the pinned file replaced with
                                 # them (11 new, 2 changed; the 11/02 re-read, content b4a596b, found the 301 byte-identical)
MG_ROWS_SHA = "f945862a54866f50e9664ef98c7890993671b45a8c8f4459f20e4e1fb7c682ad"   # mg_sha() of those rows
MG_CHANGED = "2026-11-30"        # this page's own wording last changed (sitemap lastmod floor)
MG_ALLOW = ("\U0001F7E2", "ALLOW")   # the green dot is what the FAA's viewer returned for every row of the Use = ALLOW capture
# Why "All N rows ... for pilots" is true although the capture is filtered to Use = ALLOW: the FAA's own word that this
# version has no other kind. MG_USE_NOTE is the FAA page's line this page relies on; MG_USE_SEEN is what was last SEEN,
# pasted as found, with the day: "viewer" = the Use choices the viewer's filter offered (() if it offered none),
# "page" = the NOTE line (curl; None if the page no longer has one). Every re-read records both on the day of the
# re-read (mg_use_findings). A choice other than ALLOW, or a NOTE other than MG_USE_NOTE, takes "All N rows" off the
# page (Re-check pending goes in its place) until Ryan rules on what the page shows and the table is re-read. The rows
# stay, and a conditional or unacceptable row still never enters them (mg_problems stops the build on one).
# Both are compared as a reader sees them (mg_words): spacing, line breaks, non-breaking spaces, HTML entities and
# tags, and letter case are a paste slip, not an FAA change (reviewer 11/30: a trailing space put a false "the FAA's
# MedGuide page has changed" on the page). Any other difference in words is an FAA change. Tableau's own "(All)" entry
# is not a Use choice: leave it out.
MG_USE_NOTE = ("NOTE: This version of the guide only shows those medications that are allowed. Subsequent versions of "
               "this tool will also show conditional and unacceptable medications.")
MG_USE_SEEN = {
    "viewer": ("2026-12-13", ("ALLOW",)),   # built-in browser 12/13: the Use Status filter offered only "(All)" and the
                                            # green dot (ALLOW's alias, MG_ALLOW); 10/25 likewise (FAA_CHANGE_LOG_2026.md section 9)
    "page": ("2026-12-13", "NOTE: This version of the guide only shows those medications that are allowed. Subsequent "
                           "versions of this tool will also show conditional and unacceptable medications."),   # curl 12/13, page dated 10/27
}
MG_USE_UNRECORDED = "2026-11-02"   # the one re-read that did not record the viewer's Use choices (content b4a596b); the
                                   # 10/25 re-check before it did, and the FAA's 10/27 NOTE covers its version. Not reusable.
MG_ROW_KEYS = {"drugs", "cond", "freq", "wait", "use", "link", "link2", "body"}
MG_ROW_OPTIONAL = {"user": "Pilot", "useStatus": "ALLOW"}    # a later capture may name these per row; any other field stops the build
MG_DOTS, MG_TILDE = "·" * 16, "~" * 29                  # the FAA's two divider lines inside the wait cell
MG_WAIT_LABELS = ("Initial:", "Initial/Subsequent:", "Subsequent:", "Discontinuation:")

# DRAFT wording for Ryan's read (nothing here is live until he says so).
MG_NAME = "FAA MedGuide table"
MG_TITLE = "FAA MedGuide Medication List for Pilots, With Wait Times"
# "All {n}" is tied to my last check (reviewer 11/30): the page keeps its rows until a re-read, so a present-tense
# "shows" could go false the day the FAA adds rows (it did: 11 rows on 12/13). The link sentence is gone: it was untrue
# for 2 rows on 11/30 (Flonase, Litfulo); after 12/13 (Litfulo now ritlecitinib, with an entry) see the build log's "no link".
# MG_LEAD_ALL and MG_DESC are the rows' completeness claim. While mg_recheck() finds an FAA change they are not shown:
# MG_RECHECK (after a bold "Re-check pending.", the condition pages' re-check line worded for this page) and
# MG_DESC_RECHECK take their place. "Linked below" is the trust line under the lead, which links the FAA MedGuide.
MG_DESC = ("All {n} FAA MedGuide rows for pilots as of {chk}, word for word: drugs, brands, condition, frequency and "
           "wait times. Information, not advice.")
MG_DESC_RECHECK = ("FAA MedGuide rows for pilots as of {chk}, word for word. Re-check pending: the FAA's MedGuide page "
                   "has changed. Information, not advice.")
MG_H1 = "The FAA MedGuide for pilots, in the FAA's words"
MG_LEAD_ALL = ("All {n} rows the FAA's MedGuide showed for pilots when last checked, copied word for word: drugs "
               "and brand names, underlying condition, frequency and wait times.")
MG_RECHECK = ("The FAA's MedGuide page has changed, so these {n} rows may not be every row it shows for pilots. "
              "Rely on the FAA source linked below.")
MG_LEAD_RULES = ("The FAA's rules for using the MedGuide and its definitions are on the FAA's MedGuide page, which I "
                 "link rather than copy.")
MG_COLS = ("Drug(s)", "Underlying Condition", "Frequency", "Wait Times")
MG_FINE = ("Each row is the FAA's text, word for word. The FAA's Use column is not shown. The A to Z order, the column "
           "labels, the letter headings and the “On this site” links are mine, and the FAA's dotted and wavy divider lines are "
           "drawn as plain lines. Links with an arrow open the FAA's site.")
MG_METHOD = ("I copied these rows from the FAA's MedGuide on {cap}, with the FAA's filters set to “Pilot” and “ALLOW”, "
             "and last checked them row by row against the FAA's table on {chk}.")   # both filters (README: User = Pilot, Use = ALLOW)
MG_NONE = ('Try the generic or brand name, or check the spelling. The <a href="/faa-medications/">medication list</a> '
           "has more names. If a medication is in neither, ask your AME.")
MG_OUR = "On this site"
MG_HUB = "Copied word for word on this site:"   # the conditions hub's own phrase (cp_note)
# Link label for the footer (Free lookups) and the medication pages that cite the MedGuide (approvals wave 2, the
# plan's "linked from the medication list, the footer and every entry that cites the MedGuide"). No new wording: it is
# the page's own title up to " for Pilots", in the footer's sentence case (one line in the footer on a 320 px phone;
# "...list for pilots" wrapped). The hub keeps MG_NAME (the breadcrumb name).
MG_LINK = "FAA MedGuide " + MG_TITLE.split(" for ")[0][len("FAA MedGuide "):].lower()
assert MG_TITLE.lower().startswith(MG_LINK.lower()) and MG_LINK.startswith("FAA MedGuide "), MG_LINK
# 4D (Ryan 11/30, approvals wave 2): the FAA MedGuide page's own NOTE, quoted under the lead, verbatim, dated and
# linked. It IS the recorded MG_USE_NOTE, the string mg_use_findings guards at every re-read, minus the FAA's "NOTE: "
# label, so the page and the check cannot drift. Checked word for word against the FAA page by curl on 2026-11-30.
# Shown only while the Use evidence is unchanged: during Re-check pending the FAA's page may no longer say it.
assert MG_USE_NOTE.startswith("NOTE: ")
MG_NOTE_QUOTE = MG_USE_NOTE[len("NOTE: "):]

def mg_note_quote():
    """The FAA's NOTE as the page shows it: in double quotes, then (FAA, <the FAA page's date>) linked to the page."""
    return (f'<blockquote class="mg-q" cite="{MG_URL}"><p>“{e(MG_NOTE_QUOTE)}”</p>'
            f'<p class="mg-q-c">(<a href="{MG_URL}" rel="noopener">FAA, <time datetime="{MG_FAA_DATE}">'
            f'{iso_nice(MG_FAA_DATE)}</time>{I_EXT}</a>)</p></blockquote>')
MG_FILTER_LABEL = "Filter the FAA MedGuide rows by drug, brand or condition"   # screen readers
MG_FILTER_HINT = "Filter by drug or condition"                                 # fits a 375 px phone
# The plan's "one approved app line": app_line('medguide') (4E, 11/30: app_line('med') narrowed), not the block.

def mg_desc(n, recheck=()):
    """The meta, og and JSON-LD description: the completeness claim, or its Re-check pending version."""
    return (MG_DESC_RECHECK if recheck else MG_DESC).format(n=n, chk=iso_short(MG_ROWS_CHECKED))

def mg_lead(n, recheck=()):
    """The lead's HTML: the completeness claim, or (while the FAA's Use evidence shows a change) the re-check line."""
    first = f"<strong>Re-check pending.</strong> {e(MG_RECHECK.format(n=n))}" if recheck else e(MG_LEAD_ALL.format(n=n))
    return f"{first} {e(MG_LEAD_RULES)}"

def mg_sha(rows):
    import hashlib
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()

def mg_cells(r):
    """(generic, brands, condition, frequency, wait lines) of one pinned row. ValueError for any cell shape this page
    has never shown, so a new FAA layout stops the build instead of rendering half right."""
    m = re.fullmatch(r"\nGeneric:\n([^\n]+)\n\nBrand Name:\n([^\n]+)", r["drugs"])
    if not m:
        raise ValueError("the Drug(s) cell is not 'Generic:' then 'Brand Name:'")
    c, f = re.fullmatch(r"\n([^\n]+)", r["cond"]), re.fullmatch(r"\n([^\n]+)", r["freq"])
    if not c or not f:
        raise ValueError("the condition or frequency cell is not one line")
    lines, prev, last = [l.strip() for l in r["wait"].split("\n") if l.strip()], "start", ""
    for l in lines:
        if l in MG_WAIT_LABELS:
            if prev == "label":
                raise ValueError(f"wait label {l!r} follows a label with no value")
            prev = "label"
        elif l.startswith("- "):
            if prev not in ("label", "value"):
                raise ValueError(f"wait value {l!r} is not under a label")
            prev = "value"
        elif l in (MG_DOTS, MG_TILDE):
            if prev != "value":
                raise ValueError("a divider line does not follow a value")
            prev = "sep"
        elif prev == "value" and last.endswith(", and") and not l.startswith("-"):
            # 12/13: the FAA's new vaccine rows run one value onto a second line after its own ", and" ("- 24 hours,
            # and" / "warning of prolonged/delayed symptom ... until symptom-free."). Only that shape: any other free
            # line ("Note: see AME", mg_controls) is still a new layout and stops the build. Shown line for line.
            prev = "value"
        else:
            raise ValueError(f"wait line {l!r} is not a label, a '- ' value or one of the two divider lines")
        last = l
    if prev != "value":
        raise ValueError("the wait cell does not end with a value")
    return m.group(1).strip(), m.group(2).strip(), c.group(1).strip(), f.group(1).strip(), lines

def mg_problems(d):
    """Every reason the pinned file cannot be shown as this page; [] when it can (fail closed)."""
    if not isinstance(d, dict):
        return ["the pinned file is not a JSON object"]
    p = []
    if d.get("user") != "Pilot":
        p.append(f"the capture's User filter is {d.get('user')!r}, not 'Pilot'")
    if d.get("useStatus") != "ALLOW":
        p.append(f"the capture's Use filter is {d.get('useStatus')!r}, not 'ALLOW'")
    if d.get("source") != MG_URL:
        p.append(f"the capture's source is {d.get('source')!r}, not {MG_URL}")
    rows = d.get("rows")
    if not isinstance(rows, list) or not rows:
        return p + ["the pinned file has no rows"]
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            p.append(f"row {i} is not an object"); continue
        missing, extra = MG_ROW_KEYS - set(r), set(r) - MG_ROW_KEYS - set(MG_ROW_OPTIONAL)
        if missing or extra:
            p.append(f"row {i}: fields missing {sorted(missing)}, unknown {sorted(extra)}"); continue
        if r["use"] not in MG_ALLOW:
            p.append(f"row {i}: Use is {r['use']!r}, not ALLOW")
        for k, want in MG_ROW_OPTIONAL.items():
            if k in r and r[k] != want:
                p.append(f"row {i}: {k} is {r[k]!r}, not {want!r}")
        if not all(isinstance(r[k], str) for k in ("drugs", "cond", "freq", "wait")):
            p.append(f"row {i}: a cell is not text"); continue
        try:
            mg_cells(r)
        except ValueError as x:
            p.append(f"row {i}: {x}")
    return p

def mg_dates_problems(d):
    """The page's dates must describe the rows it shows: the pinned rows, its re-read note and the FAA date registry
    (a newer FAA date there is not a problem but the narrow stop: mg_findings)."""
    p = []
    if mg_sha(d["rows"]) != MG_ROWS_SHA:
        p.append("the pinned rows changed since the dates on this page were set (MG_ROWS_SHA)")
    note = d.get("reverified") or ""
    for want in (MG_ROWS_CHECKED, MG_FAA_DATE, "version " + MG_VERSION):
        if want not in note:
            p.append(f"the pinned file's 'reverified' note does not say {want!r}")
    y, mo, da = MG_FAA_DATE.split("-")
    day = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[datetime.date(int(y), int(mo), int(da)).weekday()]
    if MG_FAA_DATE_TEXT != f"Last updated: {day}, {nice_date(y, mo, da)}":
        p.append(f"MG_FAA_DATE_TEXT {MG_FAA_DATE_TEXT!r} is not the FAA's line for {MG_FAA_DATE}")
    if not (MG_CAPTURED <= MG_ROWS_CHECKED <= TODAY.isoformat() and MG_FAA_DATE <= MG_ROWS_CHECKED):
        p.append("the capture, FAA and check dates are out of order")
    return p + mg_findings(MG_USE_SEEN, mg_reg(), MG_ROWS_CHECKED, MG_FAA_DATE, TODAY.isoformat())[0]

def mg_reg():
    """The FAA MedGuide date source-dates.json records (the Monday digest's registry), or None if it records none."""
    try:
        with open(os.path.join(SRC, "source-dates.json"), encoding="utf-8") as f:
            return ((json.load(f).get("sources") or {}).get(MG_URL) or {}).get("faaLastUpdated")
    except (OSError, ValueError, AttributeError):
        return None

def mg_words(s):
    """What a reader sees of pasted text, to tell a paste slip from an FAA change: tags dropped, HTML entities decoded
    (the FAA's page has &nbsp;), every run of whitespace (line breaks and non-breaking spaces too) one space, letter
    case ignored. Any other difference stays a difference."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", s)).split()).casefold()

def mg_findings(seen, reg, checked, faa_date, today):
    """(record problems, FAA changes) from every record of what the FAA showed: the Use evidence (mg_use_findings) and
    the registry's FAA date (mg_reg_findings). Record problems stop the build and fail --check. FAA changes put the
    page in Re-check pending (mg_recheck) and never fail the build or --check on their own."""
    use, regd = mg_use_findings(seen, checked, today), mg_reg_findings(reg, faa_date, today)
    return use[0] + regd[0], use[1] + regd[1]

def mg_reg_findings(reg, faa_date, today):
    """(record problems, FAA changes) for reg, the FAA MedGuide date source-dates.json records, against faa_date, the
    FAA date the pinned rows were checked against (MG_FAA_DATE). The Monday digest flags a new FAA date and someone
    commits it there, maybe before the table is re-read: a newer date is an FAA change (the narrow stop; the page's
    rows and dates stay those of the re-read, which they describe). A missing, malformed or future date, or one older
    than faa_date, is a record problem and stops the build."""
    try:
        ok = isinstance(reg, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", reg)) and bool(datetime.date.fromisoformat(reg))
    except ValueError:
        ok = False
    if not ok:
        return [f"source-dates.json has the MedGuide at {reg!r}, not a YYYY-MM-DD date: record the FAA's own date"], []
    if reg > today:
        return [f"source-dates.json has the MedGuide at {reg}, after today ({today})"], []
    if reg < faa_date:
        return [f"source-dates.json has the MedGuide at {reg}, before {faa_date}, the FAA date this page's rows were "
                "checked against"], []
    if reg > faa_date:
        return [], [f"source-dates.json has the FAA's MedGuide page dated {reg}, after {faa_date}, the version these rows "
                    "were checked against: rows may have been added, removed or changed"]
    return [], []

def mg_use_findings(seen, checked, today):
    """(record problems, FAA changes) for the FAA's own word that the Use = ALLOW capture holds every Pilot row, seen
    at the re-read the page dates. A capture filtered to Use = ALLOW cannot contain a conditional or unacceptable row,
    so the row check alone would never notice the FAA adding them: this is what does.
    Record problems stop the build and fail --check (fail closed): a missing or malformed record, a bad or future date,
    a record older than the re-read. FAA changes are the NARROW stop: the viewer offered a Use choice other than
    ALLOW, or the page's NOTE is not MG_USE_NOTE. They take the "All N rows" claim off the page (mg_lead, mg_desc) and
    print a warning (mg_warn), and never fail the build or --check on their own. Both are compared as a reader sees
    them (mg_words), so a slip in spacing or letter case is neither."""
    hard, faa, v, pg = [], [], seen.get("viewer"), seen.get("page")
    def day_ok(x):
        return isinstance(x, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)) and x <= today
    if not (isinstance(v, (tuple, list)) and len(v) == 2 and isinstance(v[1], (tuple, list))
            and all(isinstance(c, str) and mg_words(c) for c in v[1])):
        hard.append(f"MG_USE_SEEN['viewer'] is {v!r}, not (day, the Use choices the FAA viewer offered): record them at the re-read")
        v = None
    if not (isinstance(pg, (tuple, list)) and len(pg) == 2 and (pg[1] is None or (isinstance(pg[1], str) and mg_words(pg[1])))):
        hard.append(f"MG_USE_SEEN['page'] is {pg!r}, not (day, the FAA page's NOTE as found, or None if it has none): "
                    f"read it at the re-read (curl {MG_URL})")
        pg = None
    for k, x in (("viewer", v), ("page", pg)):
        if x and not day_ok(x[0]):
            hard.append(f"MG_USE_SEEN[{k!r}] has a bad date {x[0]!r}")
    if pg and day_ok(pg[0]) and pg[0] < checked:
        hard.append(f"the FAA page's NOTE was last seen {pg[0]}, before the re-read on {checked}: read it again (curl {MG_URL})")
    if v and day_ok(v[0]) and v[0] < checked and checked != MG_USE_UNRECORDED:
        hard.append(f"the FAA viewer's Use choices were last seen {v[0]}, before the re-read on {checked}: record them at the re-read")
    if v and {mg_words(c) for c in v[1]} != {mg_words("ALLOW")}:
        faa.append(f"the FAA viewer's Use choices were seen as {list(v[1])} on {v[0]}, not only 'ALLOW': rows of another kind "
                   "may exist and a Use = ALLOW capture leaves them out")
    if pg and (pg[1] is None or mg_words(pg[1]) != mg_words(MG_USE_NOTE)):
        faa.append(f"the FAA page's NOTE was seen as {pg[1]!r} on {pg[0]}, not the line this page relies on (MG_USE_NOTE)")
    return hard, faa

def mg_recheck():
    """The FAA changes the records show (mg_findings): [] while the page may make its "All N rows" claim."""
    return mg_findings(MG_USE_SEEN, mg_reg(), MG_ROWS_CHECKED, MG_FAA_DATE, TODAY.isoformat())[1]

def mg_recheck_days():
    """The days of the records behind Re-check pending, for the sitemap lastmod: the MG_USE_SEEN days, and the
    registry's newer FAA date (the earliest day that change can have been recorded)."""
    reg = mg_reg()
    return [MG_USE_SEEN[k][0] for k in ("viewer", "page")] + ([reg] if mg_reg_findings(reg, MG_FAA_DATE, TODAY.isoformat())[1] else [])

def mg_warn(recheck, n, step):
    """The narrow stop's alarm: loud, never fatal. A GitHub Actions warning (shown on the run's summary page) and a
    banner in the log."""
    say = (f"The MedGuide page is built with the Re-check pending line in place of its 'All {n} rows' claim (lead and "
           "description); the rows and every other check are unchanged. This does not stop the build, --check or the Pages "
           "deploy, and nothing clears it on its own. Next: the table is re-read (docs repo "
           "content/audit/2026-12-13-medguide/README.md, 'Capture method (works 12/13)'), then the pinned file, MG_* and "
           "MG_USE_SEEN are updated together. "
           "A Use choice other than ALLOW or a new NOTE needs Ryan's ruling on what the page shows first.")
    # No ':' or ',' in the title: GitHub reads them as workflow-command syntax there.
    print(f"::warning title=MedGuide table Re-check pending::{'; '.join(recheck)}. {say}", flush=True)
    bar = "!" * 100
    print("\n".join([bar, f"!! MEDGUIDE TABLE: RE-CHECK PENDING ({step} goes on: a warning, not a stop)"]
                    + [f"!!   - {x}" for x in recheck] + [f"!! {say}", bar]), file=sys.stderr, flush=True)

def mg_load():
    """(the pinned capture, the FAA changes that put the page in Re-check pending), or stop the build (nothing is
    written) with every reason and what to do."""
    try:
        with open(MG_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as x:
        sys.exit(f"MedGuide table: STOPPED, cannot read {MG_FILE}: {x}")
    stop = mg_problems(d)
    stop += [] if stop else mg_dates_problems(d)
    if stop:
        sys.exit("MedGuide table: STOPPED, nothing was built.\n  - " + "\n  - ".join(stop) +
                 "\nThis page shows the FAA's Pilot rows with Use = ALLOW only, word for word, with the dates in MG_* "
                 "(scripts/gen_faa_pages.py). A row of another kind needs Ryan's ruling on what the page shows "
                 "before it can be built. New rows or new dates: re-read the table (docs repo "
                 "content/audit/2026-12-13-medguide/README.md, 'Capture method (works 12/13)'), record what the FAA "
                 "showed about Use that day "
                 "(MG_USE_SEEN), then update the pinned file, source-dates.json and MG_* together. (A recorded FAA change "
                 "alone never stops this: a Use choice other than ALLOW, a new NOTE or a newer FAA date in "
                 "source-dates.json puts the page in Re-check pending instead.)"
                 "\nWHILE THIS STOPS, THE PAGES DEPLOY STOPS TOO, app content (v1/) included. To unblock it, fix what the "
                 "reasons above name, or undo the half-done update.")
    recheck = mg_recheck()
    if recheck:
        mg_warn(recheck, len(d["rows"]), "the build")
    return d, recheck

def mg_rows(d):
    """The pinned rows, A to Z by generic name (our order; the capture's order is the FAA dropdown's)."""
    out = []
    for r in d["rows"]:
        g, b, c, f, w = mg_cells(r)
        out.append({"r": r, "g": g, "b": b, "c": c, "f": f, "w": w})
    out.sort(key=lambda x: (sort_key(x["g"]), x["g"], x["b"], x["c"], x["f"], x["r"]["wait"]))
    return out

# How a medication entry shows a MedGuide row (docs repo content/audit/2026-10-05-medguide/apply_medguide.py table():
# brands de-duplicated, "(no brand)" dropped, "; " shown as ", ", each wait on one line). An entry CARRIES a row when
# these lines sit in its faaStatusDescription one after another, as one whole block.
MG_ENTRY_WAIT = {"Initial/Subsequent:": "Initial and subsequent wait: ", "Initial:": "Initial wait (after first dose): ",
                 "Subsequent:": "Subsequent wait (after each dose): ", "Discontinuation:": "Discontinuation wait (after final dose): "}
def mg_entry_block(x):
    brands = []
    for s in x["b"].split(";"):
        s = s.strip()
        if s and s != "(no brand)" and s not in brands:
            brands.append(s)
    out = (["Brands: " + ", ".join(brands)] if brands else []) + [
        "Underlying condition: " + x["c"].replace("; ", ", "), "Frequency limit: " + x["f"]]
    lab, vals = None, []
    for l in x["w"]:
        if l in (MG_DOTS, MG_TILDE):
            continue
        if l in MG_ENTRY_WAIT:
            if lab:
                out.append(MG_ENTRY_WAIT[lab] + " ".join(vals))
            lab, vals = l, []
        else:
            vals.append(l[2:].strip() if l.startswith("- ") else l)   # a continuation line (mg_cells) is kept whole
    return out + [MG_ENTRY_WAIT[lab] + " ".join(vals)]

def mg_entry_lines(m):
    """The entry's lines, without a leading "\u2022 ". A bulleted table is the same table: the app's search row leads with
    the first wait line of a plain one, so an entry whose longer wait sits on another form or FAA page bullets it and
    leads with its own first sentence instead (nicotine, Kutrase, 12/23)."""
    return [l[2:] if l.startswith("\u2022 ") else l for l in (m.get("faaStatusDescription") or "").split("\n")]

def mg_block_at(m, block):
    """Line index where the entry shows this block as a whole block, or None."""
    T, n = mg_entry_lines(m), len(block)
    for i in range(len(T) - n + 1):
        if T[i:i + n] == block and not (i and T[i - 1].startswith(("Brands: ", "Underlying condition: ", "Frequency limit: "))):
            return i
    return None

# Forms. MedGuide names rows by form ("cetirizine (ophthalmic)" is in it, oral Zyrtec is not), and the 10/05 audit got
# exact-name matching wrong twice, so a row links to an entry only when the entry shows this row's own values AND
# (1) any form in the entry's name is the row's form, and (2) an entry not named by form labels the block with the
# row's form (or shows only this one MedGuide row, for a product the row names by brand).
MG_ROUTES = {"topical": "topical", "ophthalmic": "ophthalmic", "nasal": "nasal", "oral": "oral", "inhalation": "inhalation",
             "inhaled": "inhalation", "percutaneous": "percutaneous", "injection": "injection", "rectal enema": "rectal enema",
             "intranasal swab": "intranasal swab", "implant": "implant", "injection, oral": "injection, oral"}
MG_FORM_WORDS = {"ophthalmic": ("eye drop", "(ophthalmic)"), "nasal": ("nasal",), "topical": ("topical",),
                 "oral": ("oral", "patch"),   # the FAA lists the Nicoderm CQ patch as "nicotine (oral)"
                 "inhalation": ("inhal",), "percutaneous": ("percutaneous",), "injection": ("injection",),
                 "rectal enema": ("rectal enema",), "intranasal swab": ("swab",), "implant": ("implant",),
                 "injection, oral": ("injection, oral",)}
_MG_ROUTE_RE = re.compile(r"\((" + "|".join(sorted(map(re.escape, MG_ROUTES), key=len, reverse=True)) + r")\)")
def mg_route(name):
    m = _MG_ROUTE_RE.search(name or "")
    return MG_ROUTES[m.group(1)] if m else None

def _mg_norm(s): return re.sub(r"\s+", " ", re.sub(r"\[[A-Z]+\]", "", s or "")).strip().lower()
def mg_names(x):
    """The row's own names: each ';' synonym (with and without its form) and its brands, normalized."""
    g = x["g"][len("Any combination of:"):] if x["g"].startswith("Any combination of:") else x["g"]
    names = {_mg_norm(x["g"])}
    for s in g.split(";"):
        if s.strip():
            names |= {_mg_norm(s), _mg_norm(_MG_ROUTE_RE.sub("", s))}
    brands = {_mg_norm(s) for s in x["b"].split(";") if s.strip() and s.strip() != "(no brand)"}
    return names, brands

def mg_link_ok(x, m):
    """(True, "") when entry m may be linked from row x, else (False, why). Used to build the links and, again, by --check."""
    block = mg_entry_block(x)
    at = mg_block_at(m, block)
    if at is None:
        return False, "the entry does not show this row's MedGuide values"
    names, brands = mg_names(x)
    lines = mg_entry_lines(m)
    named = (("MedGuide lists it as: " + x["g"]) in lines
             or bool({_mg_norm(m["genericName"]), _mg_norm(_MG_ROUTE_RE.sub("", m["genericName"]))} & names)
             or bool({_mg_norm(s) for s in (m.get("brandNames") or [])} & brands))
    if not named:
        return False, "the entry does not name this row's drug or brands"
    rr, er = mg_route(x["g"]), mg_route(m["genericName"])
    if er and er != rr:
        return False, f"the entry is named for another form ({m['genericName']})"
    if rr and not er:
        prev = next((l for l in reversed(lines[:at]) if l.strip()), "")
        label = prev.startswith(("Form: ", "MedGuide lists it as: ")) or ", in the FAA MedGuide" in prev
        if label:
            if not any(w in prev.lower() for w in MG_FORM_WORDS[rr]):
                return False, f"the entry labels this block {prev!r}, not the row's form ({rr})"
        else:
            single = sum(l.startswith("Underlying condition: ") for l in lines) == 1
            own = {_mg_norm(s) for s in (m.get("brandNames") or [])}
            if not (single and own and own <= brands):
                return False, f"the entry does not label this block with the row's form ({rr})"
    return True, ""

def mg_links(x):
    return sorted((m for m in MEDS if mg_link_ok(x, m)[0]), key=lambda m: sort_key(m["genericName"]))

def mg_unlinked_why(x):
    """For the build log: why a row has no link (an entry that shows the row but fails the form rule, or none)."""
    why = [f"{m['genericName']}: {w}" for m in MEDS for ok, w in [mg_link_ok(x, m)]
           if not ok and mg_block_at(m, mg_entry_block(x)) is not None]
    return "; ".join(why) or "no entry shows this row"

def mg_wait_html(raw):
    """The wait cell, line for line: FAA labels and '- ' values as written, its two divider lines as rules."""
    parts, para = [], []
    def flush():
        if para:
            parts.append('<p class="mg-wp">' + "<br>".join(para) + "</p>"); para.clear()
    for l in raw.split("\n"):
        s = l.strip()
        if not s:
            flush()
        elif s in (MG_DOTS, MG_TILDE):
            flush(); parts.append(f'<hr class="mg-sep {"mg-dots" if s == MG_DOTS else "mg-tilde"}">')
        elif s in MG_WAIT_LABELS:
            para.append(f'<span class="mg-wl">{e(s)}</span>')
        else:
            para.append(f'<span class="mg-wv">{e(s)}</span>')
    flush()
    return "".join(parts)

def mg_row_html(x, rid, links):
    our = ""
    if links:
        our = (f'<p class="mg-our"><span class="t-k">{MG_OUR}</span> ' + ", ".join(
            f'<a href="/faa-medications/{slugs[m["genericName"]]}.html">{e(cap1(m["genericName"]))}</a>' for m in links) + "</p>")
    k = " ".join([x["g"], x["b"], x["c"]] + [m["genericName"] for m in links])
    return (f'<li class="mg-row" id="{rid}" data-k="{e(k)}">'
            f'<div class="mg-c mg-c-d"><div class="mg-v" data-c="drugs"><p class="mg-wl">Generic:</p><h3 class="mg-g">{e(x["g"])}</h3>'
            f'<p class="mg-wl">Brand Name:</p><p class="mg-b">{e(x["b"])}</p></div></div>'
            f'<div class="mg-c mg-c-c"><p class="mg-k">{e(MG_COLS[1])}</p><div class="mg-v" data-c="cond"><p>{e(x["c"])}</p></div></div>'
            f'<div class="mg-c mg-c-f"><p class="mg-k">{e(MG_COLS[2])}</p><div class="mg-v" data-c="freq"><p>{e(x["f"])}</p></div></div>'
            f'<div class="mg-c mg-c-w"><p class="mg-k">{e(MG_COLS[3])}</p><div class="mg-v" data-c="wait">{mg_wait_html(x["r"]["wait"])}</div></div>'
            f"{our}</li>")

def mg_page(d, recheck=()):
    """recheck: the FAA changes from mg_load(); while there are any, the re-check line replaces the "All N rows" claim."""
    xs = mg_rows(d)
    groups, ids = collections.defaultdict(list), collections.Counter()
    for x in xs:
        groups[letter_of(x["g"])].append(x)
    letters = sorted(groups, key=lambda L: (L == "#", L))
    head = '<div class="mg-hd" aria-hidden="true">' + "".join(f"<span>{e(c)}</span>" for c in MG_COLS) + "</div>"
    secs, n_linked, pages, unlinked = [], 0, set(), []
    for L in letters:
        lis = []
        for x in groups[L]:
            s = slugify(x["g"])
            base = "mg-" + ((s if len(s) <= 48 else s[:49].rsplit("-", 1)[0]) or "row")   # anchors cut at a word
            ids[base] += 1
            links = mg_links(x)
            n_linked += bool(links); pages |= {m["genericName"] for m in links}
            if not links:
                unlinked.append(f"{x['g']} | {x['b']} ({mg_unlinked_why(x)})")
            lis.append(mg_row_html(x, base if ids[base] == 1 else f"{base}-{ids[base]}", links))
        secs.append(f'<section class="dg" data-group id="l-{"num" if L == "#" else L}"><h2 class="dg-h">{L}</h2>'
                    f'{head}<ul class="mg-list">{"".join(lis)}</ul></section>')
    n = len(xs)
    crumb_html, crumb_ld = crumbs([("Home", "/"), ("FAA medications", "/faa-medications/"), (MG_NAME, None)])
    fy, fm, fd = MG_FAA_DATE.split("-")
    cite = f"FAA MedGuide, Guide for Aviation Medical Examiners (version {MG_VERSION}, updated {fm}-{fd}-{fy})"
    trust = (f'<p class="trust"><span><span class="t-k">FAA MedGuide</span> version {e(MG_VERSION)}</span>'
             f'<span><span class="t-k">FAA page dated</span> <time datetime="{MG_FAA_DATE}">{iso_short(MG_FAA_DATE)}</time></span>'
             f'<span><span class="t-k">Rows checked</span> <time datetime="{MG_ROWS_CHECKED}">{iso_short(MG_ROWS_CHECKED)}</time></span>'
             f'<a href="{MG_URL}" rel="noopener">FAA MedGuide{I_EXT}</a></p>')
    stale = (f'\n          <p class="src-meta"><strong>Re-check pending.</strong> It has been more than {STALE_DAYS} days since my last check. '
             f'Rely on the FAA source linked above.</p>') if (TODAY - datetime.date.fromisoformat(MG_ROWS_CHECKED)).days > STALE_DAYS else ""
    body = tool_band(filter_bar("mg", "mg-none", MG_FILTER_LABEL, MG_FILTER_HINT, n, "rows", stay=True))
    body += "\n" + head_block(crumb_html, e(MG_H1), mg_lead(n, recheck), ("" if recheck else mg_note_quote()) + trust)
    body += f"""
  <div class="v2-main">
    <div class="wrap wide">
      <div class="answer">
        <p class="neutral">{COND_NEUTRAL}</p>
        <p class="fine">{e(MG_FINE)}</p>
      </div>
      {az_nav(letters)}
      <div id="mg" class="mg">
      {no_match('mg-none', MG_NONE)}
      {"".join(secs)}
      </div>
      <div class="answer mg-end">
        <div class="src">
          <p class="src-h">Source</p>
          <ul class="src-list"><li>{e(cite)}</li><li>FAA date: {e(MG_FAA_DATE_TEXT)}</li></ul>
          <p class="src-meta"><a href="{MG_URL}" rel="noopener">Open the FAA MedGuide{I_EXT}</a><span class="src-url">{e(MG_URL.replace('https://', ''))}</span></p>
          <p class="src-meta">{e(MG_METHOD.format(cap=iso_nice(MG_CAPTURED), chk=iso_nice(MG_ROWS_CHECKED)))}</p>{stale}
        </div>
        {app_line('medguide', MG_CT)}
        {related_links(("/medxpress-guide.html", "/special-issuance.html"), ("/faa-medications/", "/faa-conditions/", "/aviation-medical-examiners/"))}
      </div>
    </div>
  </div>
  </main>"""
    desc = mg_desc(n, recheck)
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "MedicalWebPage", "name": MG_TITLE, "description": desc, "url": SITE + MG_PATH, "lastReviewed": MG_ROWS_CHECKED,
        "citation": [{"@type": "CreativeWork", "name": cite, "url": MG_URL, "dateModified": MG_FAA_DATE}],
        "publisher": {"@type": "Organization", "name": "Pilot Medical Guardian", "url": SITE + "/"},
    }]}
    # The re-check line is a visible change, so lastmod moves up to the newest day of the records behind it
    # (mg_recheck_days: an MG_USE_SEEN day, or the registry's newer FAA date).
    lastmod = max([MG_ROWS_CHECKED, MG_CHANGED] + (mg_recheck_days() if recheck else []))
    out = page(MG_PATH, MG_TITLE, desc, body, ld, MG_CT, "med", lastmod)
    print(f"MedGuide table: {n} rows (FAA version {MG_VERSION}, {MG_FAA_DATE_TEXT}; captured {MG_CAPTURED}, rows checked "
          f"{MG_ROWS_CHECKED}); {n_linked} rows link to {len(pages)} medication pages; {len(unlinked)} without a link"
          + "".join(f"\n    no link: {u}" for u in unlinked)
          + ("\n    RE-CHECK PENDING: the lead and description show the re-check line, not 'All N rows' (warning above)"
             if recheck else ""))
    return out

def mg_cell_lines(h):
    """A built cell's HTML back to the FAA's lines (what --check compares): divider rules become the FAA's divider
    lines, line breaks become new lines, tags are dropped, blank lines are dropped."""
    h = h.replace('<hr class="mg-sep mg-dots">', "\n" + MG_DOTS + "\n").replace('<hr class="mg-sep mg-tilde">', "\n" + MG_TILDE + "\n")
    h = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br>|</p>|</h3>", "\n", h)))
    return [l.strip() for l in h.split("\n") if l.strip()]

def mg_want(x):
    """The FAA's own lines for each cell of one row, blank lines dropped (the --check reference)."""
    return {"drugs": [l.strip() for l in x["r"]["drugs"].split("\n") if l.strip()], "cond": [x["c"]], "freq": [x["f"]], "wait": x["w"]}

_MG_ROW_RE = re.compile(r'<li class="mg-row" id="[^"]*" data-k="[^"]*">([\s\S]*?)</li>')
_MG_CELL_RE = re.compile(r'<div class="mg-v" data-c="(drugs|cond|freq|wait)">([\s\S]*?)</div>')
def mg_page_rows(doc):
    """[(cells {name: lines}, link hrefs, leftover text)] for every row on a built page."""
    out = []
    for inner in _MG_ROW_RE.findall(doc):
        cells = _MG_CELL_RE.findall(inner)
        hrefs = re.findall(r'<a href="([^"]+)"', "".join(re.findall(r'<p class="mg-our">[\s\S]*?</p>', inner)))
        rest = _MG_CELL_RE.sub("", re.sub(r'<p class="mg-(?:k|our)">[\s\S]*?</p>', "", inner))
        out.append(([(c, mg_cell_lines(h)) for c, h in cells], hrefs, html.unescape(re.sub(r"<[^>]+>", "", rest)).strip()))
    return out

def mg_compare(page_rows, xs):
    """Differences between a built page's rows and the pinned rows (in page order); [] when they match exactly."""
    bad = []
    if len(page_rows) != len(xs):
        bad.append(f"the page shows {len(page_rows)} rows, the pinned file has {len(xs)}")
    for i, (x, (cells, hrefs, rest)) in enumerate(zip(xs, page_rows), 1):
        want = mg_want(x)
        if [c for c, _ in cells] != ["drugs", "cond", "freq", "wait"]:
            bad.append(f"row {i} ({x['g']}): cells {[c for c, _ in cells]}")
            continue
        for c, lines in cells:
            if lines != want[c]:
                bad.append(f"row {i} ({x['g']}): {c} shows {lines}, the FAA's is {want[c]}")
        if rest:
            bad.append(f"row {i} ({x['g']}): text outside the FAA's cells: {rest[:80]!r}")
        exp = [f"/faa-medications/{slugs[m['genericName']]}.html" for m in mg_links(x)]
        if hrefs != exp:
            bad.append(f"row {i} ({x['g']}): links {hrefs}, expected {exp}")
    return bad

def mg_texts(doc):
    """What a reader or a search engine gets from a built page, as one string: its text (tags dropped), every attribute
    value (the meta and og descriptions live there) and every string in its JSON-LD."""
    out = [html.unescape(re.sub(r"<[^>]+>", "", doc))]
    out += [html.unescape(v) for tag in re.findall(r"<[^>]+>", doc) for v in re.findall(r'="([^"]*)"', tag)]
    def walk(x):
        if isinstance(x, str):
            out.append(x)
        for y in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ()):
            walk(y)
    for blob in re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', doc):
        try:
            walk(json.loads(blob))
        except ValueError:
            out.append(blob)
    return "\n".join(out)

def mg_claim_problems(doc, n, recheck):
    """A built page makes the "All N rows" claim exactly when the Use evidence allows it, everywhere it makes it (lead,
    meta and og descriptions, JSON-LD), and shows the re-check line exactly when it does not; [] when it does."""
    t = mg_texts(doc)
    want = ((f"the lead's 'All {n} rows' claim", MG_LEAD_ALL.format(n=n), not recheck),
            (f"the description's 'All {n} rows' claim", mg_desc(n), not recheck),
            ("the lead's Re-check pending line", "Re-check pending. " + MG_RECHECK.format(n=n), bool(recheck)),
            ("the description's Re-check pending version", mg_desc(n, ["recheck"]), bool(recheck)))
    state = "the FAA's Use evidence shows a change" if recheck else "the FAA's Use evidence is unchanged"
    return [f"{what} is {'missing' if on else 'on the page'}, but {state}" for what, s, on in want if (s in t) != on]

def mg_quote_problems(doc, recheck):
    """4D: the FAA's NOTE is on the page exactly once, word for word from MG_USE_NOTE, in double quotes, with the FAA
    page's date and a link to it, exactly when the Use evidence is unchanged (gone during Re-check pending)."""
    text = html.unescape(re.sub(r"<[^>]+>", "", doc))
    want = 0 if recheck else 1
    bad = []
    if text.count(f"“{MG_NOTE_QUOTE}”") != want:
        bad.append(f"the FAA's NOTE quote is on the page {text.count(MG_NOTE_QUOTE)} time(s), not {want}")
    if want and doc.count(mg_note_quote()) != 1:
        bad.append("the FAA's NOTE quote is not rendered with its date and its link to the FAA MedGuide")
    if recheck and 'class="mg-q"' in doc:
        bad.append("the FAA's NOTE block is on the page during Re-check pending")
    return bad

def mg_controls():
    """Negative controls, run on every --check: each instrument must catch what it exists to catch."""
    bad = []
    r0 = {"drugs": "\nGeneric:\nzzdrug (ophthalmic)\n\nBrand Name:\nZzbrand", "cond": "\nDry eye", "freq": "\nAs prescribed",
          "wait": f"\nInitial:\n- 24 hours\n{MG_DOTS}\nSubsequent:\n- None\n{MG_TILDE}\n\nDiscontinuation:\n- None\n\n",
          "use": MG_ALLOW[0], "link": "%null%", "link2": "%null%", "body": "OPHTHALMOLOGY (EYES)"}
    good = {"source": MG_URL, "user": "Pilot", "useStatus": "ALLOW", "rows": [r0]}
    if mg_problems(good):
        bad.append(f"validator refused a good row: {mg_problems(good)}")
    for what, d in (("a non-ALLOW row", {**good, "rows": [{**r0, "use": "\U0001F7E1"}]}),
                    ("a row for FAA ATCS", {**good, "rows": [{**r0, "user": "FAA ATCS"}]}),
                    ("a row with Use CONDITIONAL", {**good, "rows": [{**r0, "useStatus": "CONDITIONAL"}]}),
                    ("an ATCS capture", {**good, "user": "FAA ATCS"}),
                    ("a capture of every Use", {**good, "useStatus": None}),
                    ("a row with an unknown field", {**good, "rows": [{**r0, "status": "UNACCEPTABLE"}]}),
                    ("a new wait layout", {**good, "rows": [{**r0, "wait": "\nInitial:\n- 24 hours\nNote: see AME\n"}]})):
        if not mg_problems(d):
            bad.append(f"validator accepted {what}")
    x = mg_rows(good)[0]
    blk = "\n".join(mg_entry_block(x))
    other = "Brands: Zzoral\nUnderlying condition: Dry eye\nFrequency limit: As prescribed\nInitial wait (after first dose): 48 hours\nSubsequent wait (after each dose): None\nDiscontinuation wait (after final dose): None"
    def ent(name, text, brands=("Zzbrand",)): return {"genericName": name, "brandNames": list(brands), "faaStatusDescription": text}
    cases = [("labeled form block", ent("zzdrug", f"Summary.\n\nForm: oral\n{other}\n\nForm: eye drops\n{blk}\n\nSource."), True),
             ("single-product entry", ent("zzdrug", f"Summary.\n\n{blk}\n\nSource."), True),
             ("entry named for another form", ent("zzdrug (oral)", f"Summary.\n\n{blk}"), False),
             ("unlabeled block in a two-form entry", ent("zzdrug", f"Summary.\n\n{other}\n\n{blk}", ("Zzbrand", "Zzoral")), False),
             ("block labeled with another form", ent("zzdrug", f"Form: topical\n{blk}\n\nForm: oral\n{other}"), False),
             ("entry that only names the drug", ent("zzdrug", "Zzbrand is mentioned on another FAA page."), False),
             ("entry for another drug with the same values", ent("yydrug", f"Summary.\n\n{blk}", ("Yybrand",)), False)]
    for what, m, want in cases:
        if mg_link_ok(x, m)[0] != want:
            bad.append(f"link rule got {what} wrong")
    page_ok = [([(c, l) for c, l in mg_want(x).items()], [], "")]
    if mg_compare(page_ok, [x]):
        bad.append("comparator failed a correct row")
    w = mg_want(x); w2 = {**w, "wait": [l.replace("24 hours", "12 hours") for l in w["wait"]]}
    for what, rows in (("a changed word", [([(c, l) for c, l in w2.items()], [], "")]), ("a missing row", []),
                       ("text added to a row", [([(c, l) for c, l in w.items()], [], "Recommended")])):
        if not mg_compare(rows, [x]):
            bad.append(f"comparator missed {what}")
    if mg_cell_lines(mg_wait_html(r0["wait"])) != w["wait"]:
        bad.append("the wait cell does not read back as the FAA's lines")
    # The Use evidence: a capture filtered to Use = ALLOW cannot hold a row of another kind, so the row check above can
    # never see the FAA add one. mg_use_findings must catch each way that could slip through, and sort it: an FAA
    # change is the narrow stop (Re-check pending, the build goes on), a record problem stops the build.
    V, P, D = ("2026-12-01", ("ALLOW",)), ("2026-12-01", MG_USE_NOTE), "2026-12-01"
    NEW = MG_USE_NOTE.replace("only shows those medications that are allowed", "shows allowed, conditional and unacceptable medications")
    if mg_use_findings({"viewer": V, "page": P}, D, D) != ([], []):
        bad.append(f"Use evidence refused a good re-read: {mg_use_findings({'viewer': V, 'page': P}, D, D)}")
    for what, seen in (("a viewer offering CONDITIONAL", {"viewer": (D, ("ALLOW", "CONDITIONAL")), "page": P}),
                       ("a viewer offering no choice", {"viewer": (D, ()), "page": P}),
                       ("a viewer without ALLOW", {"viewer": (D, ("CONDITIONAL", "UNACCEPTABLE")), "page": P}),
                       ("a changed FAA NOTE", {"viewer": V, "page": (D, NEW)}),
                       ("a NOTE gone from the FAA page", {"viewer": V, "page": (D, None)}),
                       ("a NOTE with a sentence added", {"viewer": V, "page": (D, MG_USE_NOTE + " Version 2.0 also shows conditional medications.")}),
                       ("a NOTE with its second sentence gone", {"viewer": V, "page": (D, MG_USE_NOTE.split(". ")[0] + ".")}),
                       ("both at once", {"viewer": (D, ("ALLOW", "CONDITIONAL", "UNACCEPTABLE")), "page": (D, NEW)})):
        hard, faa = mg_use_findings(seen, D, D)
        if not faa or hard:
            bad.append(f"Use evidence did not make {what} a Re-check pending alone: changes {faa}, stops {hard}")
    # A paste slip is neither an FAA change nor a stop (mg_words; reviewer 11/30): the page must not say the FAA's page
    # changed when only the pasting did.
    for what, seen in (("a NOTE with a trailing space", {"viewer": V, "page": (D, MG_USE_NOTE + " ")}),
                       ("a NOTE broken over two lines", {"viewer": V, "page": (D, MG_USE_NOTE.replace(". ", ".\n    ", 1))}),
                       ("a NOTE with non-breaking spaces", {"viewer": V, "page": (D, MG_USE_NOTE.replace(" ", "\xa0", 3))}),
                       ("a NOTE pasted from curl with &nbsp; and its <em> tag", {"viewer": V, "page": (D, f"<em>{MG_USE_NOTE.replace('. ', '.&nbsp; ', 1)}</em>")}),
                       ("a NOTE in other letter case", {"viewer": V, "page": (D, MG_USE_NOTE.replace("NOTE: This", "Note: this"))}),
                       ("a Use choice with a trailing space", {"viewer": (D, ("ALLOW ",)), "page": P}),
                       ("a Use choice in lower case", {"viewer": (D, ("allow",)), "page": P}),
                       ("a Use choice pasted twice", {"viewer": (D, ("ALLOW", " Allow")), "page": P})):
        if mg_use_findings(seen, D, D) != ([], []):
            bad.append(f"Use evidence took {what} for more than a paste slip: {mg_use_findings(seen, D, D)}")
    for what, seen in (("no Use record", {}),
                       ("a NOTE read before the re-read", {"viewer": V, "page": ("2026-11-29", MG_USE_NOTE)}),
                       ("a changed NOTE read before the re-read", {"viewer": V, "page": ("2026-11-29", NEW)}),
                       ("viewer choices not recorded at the re-read", {"viewer": ("2026-10-25", ("ALLOW",)), "page": P}),
                       ("a date in the future", {"viewer": V, "page": ("2099-01-01", MG_USE_NOTE)}),
                       ("a NOTE left blank", {"viewer": V, "page": (D, " ")}),
                       ("a NOTE of markup only", {"viewer": V, "page": (D, "<em>&nbsp;</em>")}),
                       ("a Use choice of only &nbsp;", {"viewer": (D, ("ALLOW", "&nbsp;")), "page": P}),
                       ("choices pasted as one string", {"viewer": (D, "ALLOW"), "page": P}),
                       ("a record with no day", {"viewer": ("ALLOW",), "page": P})):
        if not mg_use_findings(seen, D, D)[0]:
            bad.append(f"Use evidence did not stop the build on {what}")
    # The registry's FAA date (mg_reg_findings; reviewer 11/30): a newer one than the rows were checked against is an
    # FAA change, the same one is fine, anything else stops the build. mg_findings carries both kinds of evidence.
    F = "2026-10-27"
    for what, reg, want in (("the rows' own FAA date", F, (0, 0)), ("a newer FAA date", "2026-11-20", (0, 1)),
                            ("a newer FAA date of today", D, (0, 1)), ("an older FAA date", "2026-10-01", (1, 0)),
                            ("no FAA date", None, (1, 0)), ("a date after today", "2026-12-02", (1, 0)),
                            ("a date with a one-digit day", "2026-11-2", (1, 0)), ("a date that does not exist", "2026-11-31", (1, 0)),
                            ("the FAA's own date line", "Tuesday, October 27, 2026", (1, 0)), ("a number", 20261120, (1, 0))):
        if tuple(len(x) for x in mg_reg_findings(reg, F, D)) != want:
            bad.append(f"registry date check got {what} wrong: {mg_reg_findings(reg, F, D)}")
    for what, seen, reg, want in (("a good re-read", {"viewer": V, "page": P}, F, (0, 0)),
                                  ("a newer FAA date alone", {"viewer": V, "page": P}, "2026-11-20", (0, 1)),
                                  ("a newer FAA date and a changed NOTE", {"viewer": V, "page": (D, NEW)}, "2026-11-20", (0, 2)),
                                  ("a changed NOTE and an older FAA date", {"viewer": V, "page": (D, NEW)}, "2026-10-01", (1, 1)),
                                  ("a newer FAA date and no Use record", {}, "2026-11-20", (2, 1))):
        if tuple(len(x) for x in mg_findings(seen, reg, D, F, D)) != want:
            bad.append(f"mg_findings got {what} wrong: {mg_findings(seen, reg, D, F, D)}")
    # The claim follows the evidence (mg_lead, mg_desc), and --check catches a page that does not (mg_claim_problems).
    for rc in ([], ["an FAA change"]):
        lead, desc = mg_lead(7, rc), mg_desc(7, rc)
        if (["All 7 rows" in lead, "All 7 FAA" in desc] != [not rc] * 2
                or ["Re-check pending." in lead, "Re-check pending" in desc] != [bool(rc)] * 2):
            bad.append(f"the {'Re-check pending' if rc else 'normal'} lead or description is wrong: {lead!r} {desc!r}")
        def doc_of(meta, ld):
            return (f'<meta name="description" content="{e(meta)}"><script type="application/ld+json">'
                    f'{json.dumps({"description": ld}, ensure_ascii=False)}</script><p class="v2-sub">{lead}</p>')
        other = mg_desc(7, [] if rc else ["an FAA change"])
        if mg_claim_problems(doc_of(desc, desc), 7, rc):
            bad.append(f"claim check refused a correct page: {mg_claim_problems(doc_of(desc, desc), 7, rc)}")
        if not mg_claim_problems(doc_of(desc, desc), 7, [] if rc else ["an FAA change"]):
            bad.append(f"claim check missed a page built {'during' if rc else 'without'} Re-check pending")
        for what, d0 in (("meta description", doc_of(other, desc)), ("JSON-LD description", doc_of(desc, other))):
            if not mg_claim_problems(d0, 7, rc):
                bad.append(f"claim check missed a {what} that disagrees with the lead")
    # 4D: the quote check catches a missing, reworded or undated quote, and one left on during Re-check pending.
    good_doc = f"<p>lead</p>{mg_note_quote()}<p>trust</p>"
    if mg_quote_problems(good_doc, []) or mg_quote_problems("<p>lead</p>", ["an FAA change"]):
        bad.append("quote check refused a correct page")
    for what, d0, rc in (("a page with no quote", "<p>lead</p>", []),
                         ("a reworded quote", good_doc.replace("only shows", "shows"), []),
                         ("a quote without its date", good_doc.replace(iso_nice(MG_FAA_DATE), ""), []),
                         ("a quote shown twice", good_doc + mg_note_quote(), []),
                         ("a quote left on during Re-check pending", good_doc, ["an FAA change"])):
        if not mg_quote_problems(d0, rc):
            bad.append(f"quote check missed {what}")
    return bad

def mg_check():
    """--check: the built MedGuide page shows exactly the pinned rows, every link passes the form rule, our wording
    has no dash, and the medication list links the page once. Returns the number of problems."""
    bad = [f"CONTROL {b}" for b in mg_controls()]
    try:
        with open(MG_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as x:
        print("MedGuide: cannot read", MG_FILE, x); return 1
    unusable = mg_problems(d)
    bad += unusable or mg_dates_problems(d)
    recheck = [] if unusable else mg_recheck()   # the narrow stop: a warning, never counted as a problem
    if recheck:
        mg_warn(recheck, len(d["rows"]), "--check")
    p = os.path.join(OUT, MG_PATH.lstrip("/"))
    try:
        doc = open(p, encoding="utf-8").read()
    except FileNotFoundError:
        doc = None; bad.append(f"MISSING {p}")
    if doc is not None and not unusable:
        xs = mg_rows(d)
        bad += mg_compare(mg_page_rows(doc), xs)
        bad += mg_claim_problems(doc, len(xs), recheck)
        bad += mg_quote_problems(doc, recheck)
        for x in xs:
            for m in mg_links(x):
                ok, why = mg_link_ok(x, m)
                if not ok or not os.path.exists(os.path.join(OUT, "faa-medications", slugs[m["genericName"]] + ".html")):
                    bad.append(f"link {x['g']} -> {m['genericName']}: {why or 'page missing'}")
        if "—" in doc:
            bad.append("an em dash is on the page")
        ours = re.sub(r'<div class="mg-v" data-c="[a-z]+">[\s\S]*?</div>| data-k="[^"]*"', "", doc)   # FAA cells and their filter keys
        if "–" in ours:
            bad.append("an en dash is in our own wording")
        for want in (MG_FAA_DATE_TEXT, iso_nice(MG_CAPTURED), iso_nice(MG_ROWS_CHECKED), f"version {MG_VERSION}", MG_URL):
            if e(want) not in doc:
                bad.append(f"the page does not show {want!r}")
        cts = set(re.findall(r"ct=([A-Za-z0-9_-]+)", doc))
        if cts != {"seo-med"}:
            bad.append(f"App Store tags on the page are {sorted(cts)}, not only the pooled seo-med (the plan: no new tags)")
        if doc.count('class="app-line"') != 1 or 'class="app-block"' in doc:
            bad.append("the page does not carry exactly the one approved app line")
        if APP_LINES["medguide"] not in doc or APP_LINES["med"] in doc:
            bad.append("the app line is not the approved MedGuide line (4E)")
        if not re.search(r'<div class="lk lk-filter" data-filter="mg" data-empty="mg-none" data-enter="stay">[\s\S]{0,700}?enterkeyhint="done"', doc):
            bad.append("the filter bar does not keep Enter on the page (data-enter=stay, enterkeyhint=done)")
    # Our own wording: the condition pages' rules (scripts/check-condition-pages.py, OUR OWN WORDS), the plan's "never
    # 'approved', 'allowed' or 'safe' in our own words", and the title and description lengths every lookup page keeps.
    banned = ["instead", "stricter", "easier", "harder", "better", "worse", "faster", "slower", "than the", "should",
              "recommend", "you need", "you must", "qualify", "eligible", "disqualif", "pass", "fail", "approved", "approval",
              "allowed", "safe"]
    n = len((d.get("rows") or []))
    for where, s in (("name", MG_NAME), ("title", MG_TITLE), ("description", mg_desc(n)), ("h1", MG_H1),
                     ("lead", MG_LEAD_ALL.format(n=n) + " " + MG_LEAD_RULES), ("column labels", " ".join(MG_COLS)),
                     ("fine print", MG_FINE), ("source box", MG_METHOD), ("no-match line", re.sub(r"<[^>]+>", "", MG_NONE)),
                     ("link label", MG_OUR), ("hub line", MG_HUB), ("footer and entry link", MG_LINK),
                     ("app line", APP_LINES["medguide"]),
                     ("re-check line", "Re-check pending. " + MG_RECHECK.format(n=n)),
                     ("re-check description", mg_desc(n, ["recheck"]))):
        if re.search("—|–|--", s):
            bad.append(f"our {where} uses a dash: {s!r}")
        for w in banned:
            if re.search(r"\b" + re.escape(w), s.lower()):
                bad.append(f"our {where} uses {w!r}: {s!r}")
    for desc in (mg_desc(n), mg_desc(n, ["recheck"])):
        if len(MG_TITLE) > 60 or len(desc) > 155:
            bad.append(f"title {len(MG_TITLE)} chars (max 60), description {len(desc)} chars (max 155): {desc!r}")
    hub = os.path.join(OUT, "faa-medications", "index.html")
    try:
        n_hub = no_footer(open(hub, encoding="utf-8").read()).count(f'href="{MG_PATH}"')
    except FileNotFoundError:
        n_hub = 0
    if n_hub != 1:
        bad.append(f"the medication list links the MedGuide table {n_hub} times outside the footer, not once")
    # Every entry that cites the MedGuide links the table once outside the footer, with the page's own title words;
    # no other entry does (approvals wave 2).
    want_line = f'<p class="related"><span class="t-k">FAA documents</span> <a href="{MG_PATH}">{e(MG_LINK)}</a></p>'
    n_cite = 0
    for m in MEDS:
        try:
            body = no_footer(open(os.path.join(OUT, "faa-medications", slugs[m["genericName"]] + ".html"), encoding="utf-8").read())
        except FileNotFoundError:
            continue   # check() reports a missing page
        n_cite += cites_mg(m)
        if body.count(f'href="{MG_PATH}"') != body.count(want_line) or body.count(want_line) != (1 if cites_mg(m) else 0):
            bad.append(f"{m['genericName']}: the MedGuide table link is {'missing or wrong' if cites_mg(m) else 'on a page that does not cite the MedGuide'}")
    print(f"check: {n_cite} medication pages cite the MedGuide and link the MedGuide table")
    for b in bad:
        print("MEDGUIDE", b)
    print(f"check: MedGuide table, {len(d.get('rows') or [])} pinned rows, {len(bad)} problem(s)"
          + (", RE-CHECK PENDING (the warning above; not a problem)" if recheck else ""))
    return len(bad)

# ---------------------------------------------------------------- AMEs
STATES = {"AK": "Alaska", "AL": "Alabama", "AR": "Arkansas", "AZ": "Arizona", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DC": "District of Columbia", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
          "GU": "Guam", "HI": "Hawaii", "IA": "Iowa", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "KS": "Kansas",
          "KY": "Kentucky", "LA": "Louisiana", "MA": "Massachusetts", "MD": "Maryland", "ME": "Maine",
          "MH": "Marshall Islands", "MI": "Michigan", "MN": "Minnesota", "MO": "Missouri",
          "MP": "Northern Mariana Islands", "MS": "Mississippi", "MT": "Montana", "NC": "North Carolina",
          "ND": "North Dakota", "NE": "Nebraska", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
          "NV": "Nevada", "NY": "New York", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "PR": "Puerto Rico", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
          "TX": "Texas", "UT": "Utah", "VA": "Virginia", "VI": "U.S. Virgin Islands", "VT": "Vermont",
          "WA": "Washington", "WI": "Wisconsin", "WV": "West Virginia", "WY": "Wyoming"}
LOC_RE = re.compile(r"^(.*?),\s*([A-Z]{2})(?:\s+\d{5}(?:-\d{4})?)?\s*$")
ame_by_state = collections.defaultdict(list)
ame_oddities = []
for a in AMES:
    mm = LOC_RE.match(a.get("location") or "")
    if not mm or mm.group(2) not in STATES:
        ame_oddities.append(a.get("location")); continue
    if not re.search(r"\d{5}", a["location"]):
        ame_oddities.append(a["location"])
    city = mm.group(1).strip()
    ame_by_state[mm.group(2)].append((city.title() if city.isupper() else city, a))
RETRIEVED = iso_nice(AMES[0]["envelope"]["lastVerified"])
LOCATOR = AMES[0]["envelope"]["sourceURL"]
def tel(p):
    d = re.sub(r"\D", "", p or "")
    return ("+1" + d) if len(d) == 10 else ("+" + d if d else "")
def state_slug(st): return slugify(STATES[st])

def ame_flags(a):
    """Classes text plus the Class I / Senior AME / HIMS flags, shared by the state tables and the near-me data."""
    tags = [t for t in (a.get("examStyleIndicators") or []) if t != "HIMS-trained"]
    return tags, any(t.startswith("Class I,") for t in tags), "Senior AME" in tags, bool(a.get("isHIMSTrained"))

def ame_row(city, a, town, who, anchor=""):
    tags, c1, sr, hims = ame_flags(a)
    cls = " · ".join(tags)
    flags = ""
    if c1: flags += " data-c1"
    if sr: flags += " data-sr"
    if hims: flags += " data-h"
    k = f'{a["name"]} {a.get("clinicName") or ""} {city}' + (" hims" if hims else "")
    clinic = f'<span class="a-c">{e(a["clinicName"])}</span>' if a.get("clinicName") else ""
    ph = f'<a href="tel:{tel(a["phone"])}">{e(a["phone"])}</a>' if a.get("phone") else ""
    at = f' id="{anchor}" style="scroll-margin-top:calc(var(--nav-h) + 16px)"' if anchor else ""   # clears the sticky header
    return (f'<tr{at} data-k="{e(k)}" data-n="{e(sort_key(a["name"]))}" data-t="{e(sort_key(town))}" data-p="{who}"{flags}>'
            f'<th scope="row" class="a-n"><span class="a-nm">{e(a["name"])}</span>{clinic}</th>'
            f'<td class="a-t">{e(city)}</td><td class="a-p num">{ph}</td><td class="a-k">{e(cls)}</td>'
            f'<td class="a-h">{"HIMS" if hims else ""}</td></tr>')

STATE_THE = {"DC", "MH", "MP", "VI"}   # "in the District of Columbia"
def in_state(st): return ("the " if st in STATE_THE else "") + STATES[st]

# The FAA's own designee number tells two examiners with one name apart (Florida lists two Robert Collins Greers, 12/28) and
# keeps one examiner with two offices as one. Most codes carry it (ame-faa-<number>-<zip>); the 241 older ame-hims-NNN codes
# get it from the frozen list the directory build keeps.
_LEGACY_AME = {v: k for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "legacy_ame_codes.json"),
                                             encoding="utf-8")).items()}
def person(a):
    """One examiner, however many offices the FAA lists: the designee number, or the name when a code carries none."""
    code = a["envelope"]["code"]
    m = re.match(r"ame-faa-(\d+)-", _LEGACY_AME.get(code, code))
    return m.group(1) if m else sort_key(a["name"])
def people(rows): return len({person(a) for _, a in rows})

def ame_meta(st, n, towns, top, hims):
    """Title (60 characters at most) and description (155) of a state page, from the same rows as its table, so both follow
    every directory refresh (Ryan's SEO brief 12/28). n counts examiners, not listings (Ryan 12/28). top: the towns, most examiners first. HIMS is named only when the page
    lists a HIMS examiner."""
    name, ames = STATES[st], "AME" if n == 1 else "AMEs"
    title = next(t for t in (f"{name} Aviation Medical Examiners: {n} FAA {ames}", f"{name} Aviation Medical Examiners",
                             f"{name} FAA Medical Examiners (AMEs)") if len(t) <= 60)
    lead = f"Find an FAA aviation medical examiner in {in_state(st)}"
    if st == "PA" and hims and "Pittsburgh" in top:
        return title, f"{lead}. Browse {n} {ames} in {towns} towns, including Pittsburgh, with phone numbers and HIMS filters."
    if towns == 1:   # one examiner with offices in two towns takes the general sentence below
        return title, next((d for d in (f"{lead}: {n} {ames} in {top[0]}, from the FAA Designee Locator. See phone numbers and exam classes.",
                                        f"{lead}: {n} {ames} in {top[0]}. See phone numbers and exam classes.") if len(d) <= 155),
                           f"{lead}. See phone numbers and exam classes.")
    lead += f": {n} {ames} in {towns} towns"
    descs = [f"{lead}, including {top[0]} and {top[1]}. See phone numbers and exam classes."]
    if hims:
        descs.append(f"{lead}. See phone numbers, exam classes and which examiners are HIMS trained.")
    descs.append(f"{lead}. See phone numbers and exam classes.")
    return title, next((d for d in descs if len(d) <= 155), descs[-1])

# "Nearby states" on every state page (Ryan's SEO brief 12/28): 3 to 5 neighbors each, picked so that every page also gets
# at least one link back. Bordering states first; where fewer than 3 border, the closest others.
NEARBY = {
    "AL": "FL GA MS TN", "AZ": "CA NV NM UT", "AR": "LA MS MO OK TN", "CA": "AZ NV OR", "CO": "KS NE NM UT WY",
    "CT": "MA NY RI", "DE": "MD NJ PA", "DC": "MD VA WV", "FL": "AL GA SC", "GA": "AL FL NC SC TN", "ID": "MT OR UT WA WY",
    "IL": "IN IA KY MO WI", "IN": "IL KY MI OH", "IA": "IL MN MO NE WI", "KS": "CO MO NE OK", "KY": "IL IN OH TN WV",
    "LA": "AR MS TX", "ME": "MA NH VT", "MD": "DE DC PA VA WV", "MA": "CT NH NY RI VT", "MI": "IN OH WI",
    "MN": "IA ND SD WI", "MS": "AL AR LA TN", "MO": "AR IL IA KS OK", "MT": "ID ND SD WY", "NE": "CO IA KS SD WY",
    "NV": "AZ CA ID OR UT", "NH": "ME MA VT", "NJ": "DE NY PA", "NM": "AZ CO OK TX UT", "NY": "CT MA NJ PA VT",
    "NC": "GA SC TN VA", "ND": "MN MT SD", "OH": "IN KY MI PA WV", "OK": "AR KS MO NM TX", "OR": "CA ID NV WA",
    "PA": "MD NJ NY OH WV", "RI": "CT MA NY", "SC": "GA NC TN", "SD": "IA MN NE ND WY", "TN": "AL GA KY MS NC",
    "TX": "AR LA NM OK", "UT": "AZ CO ID NV WY", "VT": "MA NH NY", "VA": "DC MD NC TN WV", "WA": "ID MT OR",
    "WV": "KY MD OH PA VA", "WI": "IL IA MI MN", "WY": "CO ID MT SD UT",
}
# No land neighbor in the directory: three other pages a pilot there would use next, under a heading that does not say "nearby".
FARTHER = {"AK": "HI OR WA", "HI": "AK CA GU", "GU": "HI MH MP", "MP": "GU HI MH", "MH": "GU HI MP", "PR": "FL GA VI", "VI": "FL GA PR"}
def state_link(st): return f'<a href="/aviation-medical-examiners/{state_slug(st)}.html">{e(STATES[st])} aviation medical examiners</a>'
def nearby_block(st):
    # A state with no examiner left has no page, and a new code may have no line above: never link a missing page and never
    # stop the build (it also publishes the app's content). Say so in the build log and fill up to 3 from what is listed.
    codes = [c for c in (NEARBY.get(st) or FARTHER.get(st, "")).split() if c in ame_by_state and c != st]
    if len(codes) < 3:
        print(f"::warning::{STATES[st]}: only {len(codes)} of its nearby examiner pages exist, filled up to 3; check NEARBY / FARTHER")
        near = [d for c in codes for d in NEARBY.get(c, "").split()] + sorted(ame_by_state, key=lambda c: STATES[c])
        for c in near:
            if len(codes) < 3 and c in ame_by_state and c != st and c not in codes:
                codes.append(c)
    return (f'<section aria-labelledby="nearby-h" style="margin-top:var(--v-4)"><h2 class="dg-h-l" id="nearby-h">{"Nearby states" if st in NEARBY else "More AME directories"}</h2>'
            f'<ul class="dense dense-cols">{"".join(f"<li>{state_link(c)}</li>" for c in codes)}</ul></section>')

TOWN_MUST = {"PA": "Pittsburgh"}   # always among the town links while the directory lists it
def town_only(t):
    """The town without a state the FAA row repeats in the town field ("Salt Lake city, Ut 84102")."""
    return re.sub(r",\s*[A-Za-z]{2}(\s+\d{5})?$", "", t)
def town_key(t):
    """One key for the ways the FAA list spells one town: St Louis, st. Louis, Saint Louis; Sea Tac, Seatac; "Green bay, Wi"."""
    w = re.sub(r"[.'\u2019]", " ", sort_key(town_only(t))).split()
    return re.sub(r"[^a-z0-9]", "", "".join({"st": "saint", "ste": "sainte", "ft": "fort", "mt": "mount"}.get(x, x) for x in w))
def town_names(rows):
    """{key: the spelling to show}: a capitalized one first, then the most used, then alphabetical."""
    seen = collections.defaultdict(collections.Counter)
    for c, _ in rows:
        seen[town_key(c)][town_only(c)] += 1
    best = {k: min(v, key=lambda t: (not t[:1].isupper(), -v[t], t)) for k, v in seen.items()}
    return {k: t.title() if t.islower() else t[:1].upper() + t[1:] for k, t in best.items()}   # "kailua-kona" as Kailua-Kona

def town_links(st, top):
    """The up to 5 towns with the most examiners, as links to the first row of each, and {town: anchor id}."""
    pick = top[:5]
    must = TOWN_MUST.get(st)
    if must in top and must not in pick:
        pick = pick[:4] + [must]
    ids = {t: "town-" + (re.sub(r"[^a-z0-9]+", "-", sort_key(t)).strip("-") or town_key(t)) for t in pick}
    links = ", ".join(f'<a href="#{ids[t]}">{e(t)}</a>' for t in pick)
    return f'{"Jump to a town" if len(pick) > 1 else "Town"}: {links}', ids

def ame_state(st):
    rows = ame_by_state[st]; name = STATES[st]
    names = town_names(rows)          # one town, however the FAA list spells it: counted once, its rows side by side
    town = lambda c: names[town_key(c)]
    rows = sorted(rows, key=lambda r: (sort_key(town(r[0])), sort_key(r[1]["name"])))
    n = people(rows); towns = len(names)   # examiners, not listings: the table can be longer than n
    exam = "examiner" if n == 1 else "examiners"; town_w = "town" if towns == 1 else "towns"
    crumb_html, crumb_ld = crumbs([("Home", "/"), ("Find an AME", "/aviation-medical-examiners/"), (name, None)])
    town_n = collections.Counter(t for t, _ in {(town(c), person(a)) for c, a in rows})
    top = [c for c, _ in sorted(town_n.items(), key=lambda kv: (-kv[1], sort_key(kv[0])))]
    title, desc = ame_meta(st, n, towns, top, sum(1 for _, a in rows if a.get("isHIMSTrained")))
    jump, ids = town_links(st, top)
    who = {p: i for i, p in enumerate(dict.fromkeys(person(a) for _, a in rows))}   # the filter line counts these, not rows
    trs = "".join(ame_row(c, a, town(c), who[person(a)], ids.pop(town(c), "")) for c, a in rows)   # pop: the town's first row carries the anchor
    # One search box per state page: the examiner filter (#aq) below the H1. The site lookup band
    # stays in the markup (its ids are kept) but is hidden here.
    body = tool_band(lookup_bar(), hidden=True) + "\n" + head_block(
        crumb_html, f"Aviation medical examiners in {e(name)}",
        f'This directory lists {n} FAA aviation medical {exam} in {e(in_state(st))}. {jump}</p>'
        f'<p class="v2-sub">{n} {exam} in {towns} {town_w}, from the <a href="{e(LOCATOR)}" rel="noopener">FAA Designee Locator</a>, retrieved {RETRIEVED}. Call the office to confirm details before you book.')
    body += f"""
  <div class="v2-main">
    <div class="wrap wide">
      {near_finder()}
      <div class="ame-tools" role="search" aria-label="Filter examiners in {e(name)}">
        <div class="lk-field sm">{I_SEARCH}<label class="sr" for="aq">Filter examiners in {e(name)} by name, clinic, or town</label><input id="aq" type="search" autocomplete="off" spellcheck="false" placeholder="Name, clinic, or town"></div>
        <fieldset class="tg"><legend class="sr">Show only</legend>
          <label><input type="checkbox" value="c1"><span>Class I</span></label>
          <label><input type="checkbox" value="sr"><span>Senior AME</span></label>
          <label><input type="checkbox" value="h"><span>HIMS</span></label>
        </fieldset>
        <p class="lk-count" id="acount" aria-live="polite">{n} {exam}</p>
      </div>
      <p id="anone" class="empty" hidden><b>No examiner matches.</b> Clear a filter, try a nearby town, or <a href="/aviation-medical-examiners/">pick another state</a>.</p>
      <table class="ame-t">
        <caption class="sr">Aviation medical examiners in {e(name)}, from the FAA Designee Locator</caption>
        <thead><tr><th scope="col" aria-sort="none"><button type="button" data-sort="n">Name</button></th><th scope="col" aria-sort="ascending"><button type="button" data-sort="t">Town</button></th><th scope="col">Phone</th><th scope="col">Classes</th><th scope="col">HIMS</th></tr></thead>
        <tbody>{trs}</tbody>
      </table>
      <p class="fine">Names, clinics, towns, phone numbers, classes and HIMS training are as the FAA Designee Locator lists them. I leave out street and email addresses.</p>
      {nearby_block(st)}
      {app_block('ame', 'seo-ame')}
      {related_links(("/medxpress-checklist.html", "/faa-medical-duration.html"), ("/faa-medications/",))}
      <p class="fine"><a href="/aviation-medical-examiners/">All states and territories</a></p>
    </div>
  </div>
  </main>"""
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "CollectionPage", "name": title, "description": desc,
        "url": f"{SITE}/aviation-medical-examiners/{state_slug(st)}.html",
        "isBasedOn": {"@type": "WebPage", "name": "FAA Designee Locator", "url": LOCATOR}, "numberOfItems": n}]}
    return page(f"/aviation-medical-examiners/{state_slug(st)}.html", title, desc, body, ld, "seo-ame", "ame", max(AMES[0]["envelope"]["lastVerified"][:10], AME_CHANGED), gtag=False)

# ---------------------------------------------------------------- near-me finder (AME index + every state page)
# Concept approved by Ryan 2026-11-18 (FEEDBACK.md:88 item 1); built as the SMALL version the 11/18 review set
# (FEEDBACK.md:93): nearest first, "Use my location" + ZIP, on the index AND the state pages, one filter for Class I
# (Senior AME = Class I in our data), no airport codes, a slim data file, its own App Store ct tag.
# Visible wording below is a DRAFT for Ryan's read.
# Privacy: the browser reads the position only after a tap on the button; the ZIP only as typed. Both stay inside the
# page (faa-lookup.src.js Near): never sent, stored or put in the URL. The two files are fetched whole, the same for
# every visitor. The examiner file carries only what the state pages show, with positions ROUNDED to 2 decimals
# (about 1 km). The ZIP file is the Census ZCTA internal points the directory build already uses, also rounded.
NEAR_JSON = "aviation-medical-examiners/ame-near.json"
ZIP_JSON = "aviation-medical-examiners/zip-points.json"
ZIP_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "zip_centroids.csv")
NEAR_CT = "seo-ame-near"
NEAR_FAR_MI = 50   # a listing this far from its town's other listings sits on a bad ZIP point
I_LOC = ('<svg class="nr-i" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="5.5"/>'
         '<circle cx="10" cy="10" r="1.75"/><path d="M10 2v2.5M10 15.5V18M2 10h2.5M15.5 10H18"/></svg>')

# USPS ZIP prefix (first 3 digits) -> the state(s) it is assigned to. Used only to catch a ZIP typo in the FAA's
# data ("Show Low, AZ 95901" is a California ZIP, so its point sits in Marysville CA). Military prefixes have no state.
ZIP3 = [(5, 5, "NY"), (6, 7, "PR"), (8, 8, "VI"), (9, 9, "PR"), (10, 27, "MA"), (28, 29, "RI"), (30, 38, "NH"),
        (39, 49, "ME"), (50, 54, "VT"), (55, 55, "MA"), (56, 59, "VT"), (60, 69, "CT"), (70, 89, "NJ"),
        (100, 149, "NY"), (150, 196, "PA"), (197, 199, "DE"), (200, 200, "DC"), (201, 201, "VA"), (202, 205, "DC"),
        (206, 219, "MD"), (220, 246, "VA"), (247, 268, "WV"), (270, 289, "NC"), (290, 299, "SC"), (300, 319, "GA"),
        (320, 339, "FL"), (341, 349, "FL"), (350, 369, "AL"), (370, 385, "TN"), (386, 397, "MS"), (398, 399, "GA"),
        (400, 427, "KY"), (430, 459, "OH"), (460, 479, "IN"), (480, 499, "MI"), (500, 528, "IA"), (530, 549, "WI"),
        (550, 567, "MN"), (569, 569, "DC"), (570, 577, "SD"), (580, 588, "ND"), (590, 599, "MT"), (600, 629, "IL"),
        (630, 658, "MO"), (660, 679, "KS"), (680, 693, "NE"), (700, 714, "LA"), (716, 729, "AR"), (730, 732, "OK"),
        (733, 733, "TX"), (734, 749, "OK"), (750, 799, "TX"), (800, 816, "CO"), (820, 831, "WY"), (832, 838, "ID"),
        (840, 847, "UT"), (850, 865, "AZ"), (870, 884, "NM"), (885, 885, "TX"), (889, 898, "NV"), (900, 961, "CA"),
        (967, 967, "HI AS"), (968, 968, "HI"), (969, 969, "GU MP MH FM PW"), (970, 979, "OR"), (980, 994, "WA"),
        (995, 999, "AK")]
def zip3_states(z):
    n = int(z[:3])
    return next((set(sts.split()) for lo, hi, sts in ZIP3 if lo <= n <= hi), None)

def miles(p, q):
    import math
    la1, lo1, la2, lo2 = map(math.radians, (p[0], p[1], q[0], q[1]))
    x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 7917.6 * math.asin(min(1, math.sqrt(x)))

def median_pt(pts):
    import statistics
    return (statistics.median(p[0] for p in pts), statistics.median(p[1] for p in pts))

_NEAR_POS = None
def near_positions():
    """id(listing) -> (lat, lon) rounded to 2 decimals, or None; plus notes for the build log.
    Each listing starts from its ZIP's Census point. The point is dropped when the ZIP's 3-digit prefix belongs to
    another state (a ZIP typo), or when it is over NEAR_FAR_MI miles from the same town's other listings (huge ZIP
    areas: Fairbanks 99701 is placed about 170 mi north of town). A listing with no usable point takes the median of
    its town's good points. No town match = no position: it stays in the file and on its state page, and the finder
    names it under the list instead of sorting it."""
    global _NEAR_POS
    if _NEAR_POS is not None:
        return _NEAR_POS
    notes, good = [], {}
    items = [(st, city, a) for st in sorted(ame_by_state) for city, a in ame_by_state[st]]
    for st, city, a in items:
        lat, lon = a.get("latitude"), a.get("longitude")
        z = re.search(r"\b(\d{5})(?:-\d{4})?\s*$", a.get("location") or "")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)) or (not lat and not lon):
            continue
        ok = zip3_states(z.group(1)) if z else None
        if ok and st not in ok:
            notes.append(f"{a['location']}: ZIP prefix is {'/'.join(sorted(ok))}, point dropped"); continue
        good[id(a)] = (lat, lon)
    town = collections.defaultdict(list)
    for st, city, a in items:
        if id(a) in good:
            town[(city.lower(), st)].append(a)
    bad = set()
    for (c, st), mem in town.items():
        if len(mem) >= 3:
            for a in mem:
                if miles(good[id(a)], median_pt([good[id(b)] for b in mem if b is not a])) > NEAR_FAR_MI:
                    bad.add(id(a))
        elif len(mem) == 2 and miles(good[id(mem[0])], good[id(mem[1])]) > NEAR_FAR_MI:
            # Two listings that disagree: drop the one farther from its nearest listing in another town of the
            # same state (Fairbanks 99701 sits in the Brooks Range, 99709 next to North Pole).
            near_other = [min((miles(good[id(a)], good[id(b)]) for s2, c2, b in items
                               if s2 == st and id(b) in good and c2.lower() != c), default=None) for a in mem]
            if None not in near_other and abs(near_other[0] - near_other[1]) > NEAR_FAR_MI:
                bad.add(id(mem[0] if near_other[0] > near_other[1] else mem[1]))
            else:
                notes.append(f"{mem[0]['location']} and {mem[1]['location']} are {miles(good[id(mem[0])], good[id(mem[1])]):.0f} mi apart; kept both")
    for st, city, a in items:
        if id(a) in bad:
            d = miles(good[id(a)], median_pt([good[id(b)] for b in town[(city.lower(), st)] if b is not a]))
            notes.append(f"{a['location']}: point {d:.0f} mi from the town's other listings, dropped")
            del good[id(a)]
    town = collections.defaultdict(list)
    for st, city, a in items:
        if id(a) in good:
            town[(city.lower(), st)].append(good[id(a)])
    pos, n_town, none = {}, 0, []
    for st, city, a in items:
        if id(a) in good:
            p = good[id(a)]
        elif town.get((city.lower(), st)):
            p = median_pt(town[(city.lower(), st)]); n_town += 1
        else:
            p = None; none.append(f"{city}, {st}")
        pos[id(a)] = (round(p[0], 2), round(p[1], 2)) if p else None
    notes.append(f"{len(items) - n_town - len(none)} from the ZIP point, {n_town} from the town's other listings, "
                 f"{len(none)} with no position: {', '.join(none)}")
    _NEAR_POS = (pos, notes)
    return _NEAR_POS

def near_rows():
    """Every listing, in the state tables' order: name, clinic, town, state, phone, Class I, HIMS, lat, lon
    (rounded to 2 decimals, or null when there is no trustworthy position). Same values as the state tables."""
    pos, _ = near_positions()
    out = []
    for st in sorted(ame_by_state):
        for city, a in sorted(ame_by_state[st], key=lambda r: (sort_key(r[0]), sort_key(r[1]["name"]))):
            _, c1, _, h = ame_flags(a)
            p = pos[id(a)] or (None, None)
            out.append([a["name"], a.get("clinicName") or "", city, st, a.get("phone") or "", int(c1), int(h), p[0], p[1]])
    return out

def zip_points():
    """Census ZCTA internal points as one flat list of deltas (ZIP, lat x100, lon x100), sorted by ZIP: about 100 KB
    gzipped, fetched only when a visitor types a ZIP, the same file for everyone."""
    rows = []
    with open(ZIP_CSV, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or line.startswith("zip"):
                continue
            z, la, lo = line.strip().split(",")
            rows.append((int(z), round(float(la) * 100), round(float(lo) * 100)))
    rows.sort()
    flat, prev = [], (0, 0, 0)
    for r in rows:
        flat += [r[0] - prev[0], r[1] - prev[1], r[2] - prev[2]]; prev = r
    return flat

def write_near():
    rows = near_rows()
    with open(os.path.join(OUT, NEAR_JSON), "w", encoding="utf-8") as f:
        json.dump({"v": V, "s": {st: state_slug(st) for st in sorted(ame_by_state)}, "r": rows}, f,
                  ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, ZIP_JSON), "w", encoding="utf-8") as f:
        json.dump({"v": V, "src": "US Census Bureau 2024 Gazetteer, ZCTA internal points (public domain), rounded to 2 decimals",
                   "z": zip_points()}, f, separators=(",", ":"))
    return len(rows), sum(1 for r in rows if r[7] is not None)

def near_finder():
    return f"""<section class="near" id="near" aria-labelledby="near-h" data-near="/{NEAR_JSON}?v={V}" data-zip="/{ZIP_JSON}?v={V}">
        <h2 class="dg-h dg-h-l" id="near-h">Find an AME near you</h2>
        <div class="nr-row">
          <button type="button" class="nr-go" aria-describedby="nr-priv">{I_LOC}<span>Use my location</span></button>
          <span class="nr-or" aria-hidden="true">or</span>
          <div class="nr-zip"><label class="sr" for="nzip">ZIP code</label><input id="nzip" type="text" inputmode="numeric" maxlength="5" autocomplete="off" spellcheck="false" enterkeyhint="search" placeholder="ZIP code" aria-describedby="nr-priv"><button type="button" class="nr-zgo">Find</button></div>
        </div>
        <p class="nr-priv" id="nr-priv">Distances are worked out on your device. I never send or save your location or the ZIP you type.</p>
        <p class="nr-status" role="status" aria-live="polite"></p>
        <div class="nr-out" hidden>
          <div class="nr-res" hidden>
            <fieldset class="tg nr-tg"><legend class="sr">Show only</legend>
              <label><input type="checkbox" value="c1"><span>Class I</span></label>
              <label><input type="checkbox" value="h"><span>HIMS</span></label>
            </fieldset>
            <ol class="nr-list" aria-labelledby="near-h"></ol>
            <p class="nr-miss" hidden></p>
            <p class="app-line nr-app"><img src="/logo-96.png" alt="" width="24" height="24" loading="lazy"><span>This same list is in Pilot Medical Guardian, where you can save your own AME. <a href="{appstore(NEAR_CT)}">Free to download on the App Store</a></span></p>
          </div>
        </div>
      </section>"""

def ame_index():
    total = sum(len(v) for v in ame_by_state.values())
    hims = sum(1 for v in ame_by_state.values() for _, a in v if a.get("isHIMSTrained"))
    rows = "".join(
        f'<li data-k="{e(STATES[st] + " " + st)}"><a href="/aviation-medical-examiners/{state_slug(st)}.html">'
        f'<span class="d-m">{e(STATES[st])}</span><span class="d-r num">{people(ame_by_state[st])}</span></a></li>'
        for st in sorted(ame_by_state, key=lambda s: STATES[s]))
    crumb_html, crumb_ld = crumbs([("Home", "/"), ("Find an AME", None)])
    # Ryan 11/30 "Yes, drop the tag" approved the finder's H1 and privacy line; title and description: SEO brief 12/28.
    title = "Find an FAA Medical Examiner Near You: AME Directory"
    desc = ("Find an FAA aviation medical examiner near you by ZIP code or location, or browse by state and town. "
            "See phone numbers, Class I examiners and HIMS AMEs.")
    body = tool_band(lookup_bar("Town, medication, or condition")) + "\n" + head_block(
        crumb_html, "Find an aviation medical examiner near you",
        f'{total:,} examiner listings, {hims} of them HIMS-trained, from the <a href="{e(LOCATOR)}" rel="noopener">FAA Designee Locator</a>, retrieved {RETRIEVED}. Type a town above, or pick a state. The number by each state counts examiners; some have more than one office.')
    body += f"""
  <div class="v2-main">
    <div class="wrap wide">
      {near_finder()}
      <h2 class="dg-h dg-h-l">States and territories <span class="num">{len(ame_by_state)}</span></h2>
      <ul class="dense dense-cols">{rows}</ul>
      <p class="fine">I leave out street and email addresses.</p>
      {app_block('ame-index', 'seo-ame-index', total=f"{total:,}")}
      {related_links(("/medxpress-checklist.html", "/faa-medical-duration.html"), ("/faa-medications/",))}
    </div>
  </div>
  </main>"""
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "CollectionPage", "name": title, "description": desc, "url": SITE + "/aviation-medical-examiners/",
        "isBasedOn": {"@type": "WebPage", "name": "FAA Designee Locator", "url": LOCATOR}, "numberOfItems": total}]}
    return page("/aviation-medical-examiners/index.html", title, desc, body, ld, "seo-ame", "ame", max(AMES[0]["envelope"]["lastVerified"][:10], AME_CHANGED), gtag=False), total, hims

# ---------------------------------------------------------------- lookup index + JS
def write_index():
    m = [[x["genericName"], ", ".join(x.get("brandNames") or []), slugs[x["genericName"]]]
         for x in sorted(MEDS, key=lambda x: sort_key(x["genericName"]))]
    # 11/30: a condition whose FAA document a condition page copies word for word (ADHD: the AME Guide's ADHD page)
    # opens that page from the lookup, as x[3]. x[2] stays the faa.gov path, so a cached older faa-lookup.js still
    # opens faa.gov, never a broken link.
    copied = {}
    for cp in CPAGES:
        for b in cp["blocks"]:
            copied.setdefault(b["url"].rstrip("/"), cpage_url(cp))
    def cond(name, sub, url):
        x = [name, sub, url.replace("https://www.faa.gov/", "")]
        return x + [copied[url.rstrip("/")]] if url.rstrip("/") in copied else x
    c = []
    for d in sorted(DISPO, key=lambda x: sort_key(x["title"])):
        item_s, _ = dispo_meta(d)
        c.append(cond(d["title"], item_s or "FAA disposition table", d["envelope"]["sourceURL"]))
    for s in sorted(SI, key=lambda x: sort_key(x["displayName"])):
        c.append(cond(s["displayName"], "Special Issuance", s["envelope"]["sourceURL"]))
    # examiners, not listings, the same count as on the state page a town result opens
    cnt = collections.Counter(k for k, _ in {((city, st), person(a)) for st, v in ame_by_state.items() for city, a in v})
    t = [[cty, st, state_slug(st), n] for (cty, st), n in sorted(cnt.items())]
    p = os.path.join(OUT, "faa-lookup-index.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"v": V, "m": m, "c": c, "t": t}, f, ensure_ascii=False, separators=(",", ":"))


def minify(src, dst, css=False):
    """Tiny, safe minifier for our own two files: drop /* */ comments and indentation."""
    t = open(os.path.join(HERE, src), encoding="utf-8").read()
    t = re.sub(r"/\*[\s\S]*?\*/", "", t)
    t = "\n".join(l.strip() for l in t.splitlines() if l.strip())
    if css:
        t = re.sub(r"\s*([{};,>])\s*", r"\1", t).replace(";}", "}")
    open(os.path.join(OUT, dst), "w", encoding="utf-8").write(t + "\n")

def write_assets():
    minify("faa-lookup.src.js", "faa-lookup.js")
    minify("site-v2.src.css", "site-v2.css", css=True)

# ---------------------------------------------------------------- What changed (/what-changed.html, Ryan 12/22)
# A dated list of FAA updates that shipped in the app, linked from every medication page's card and every footer. The rows
# live in faa_pages/what-changed.json, and each one names the release note it comes from ("note", the app's own
# DesignSystem/ReleaseNotes.swift; iOS and Mac carry the same line). RULES: a row goes in only after the release that
# carries it is live; no before and after of two FAA rules; no verdict; every FAA fact is already on the page it links,
# with the FAA's own date (the dates on the cards are app release dates).
# A medication or worksheet v1/ no longer has drops out of its row with a warning, as in seed_links(): never a stop.
WC = json.load(open(os.path.join(HERE, "what-changed.json"), encoding="utf-8"))
WC_CT = "web-whatsnew"   # pooled with the What's New page: a tag of its own would sit under Apple's 5-download floor
_CACI = {x["envelope"]["code"]: x for x in load("caci_worksheets.json")}

def wc_link(l):
    """("href", "label") for one row's link: a medication page by slug, an FAA worksheet by its app code, or a site path.
    The href is None when v1/ no longer has that medication or worksheet."""
    if "med" in l:
        return (f'/faa-medications/{l["med"]}.html' if l["med"] in slugs.values() else None), l["label"]
    if "caci" in l:
        return _CACI.get(l["caci"], {}).get("worksheetURL") or None, l["label"]
    return l["href"], l["label"]

def wc_versions(r):
    ios, mac = f'iPhone and iPad version {r["ios"]}', f'Mac version {r["mac"]}'
    if r["macDate"] is None:
        return f"{ios}, {mac} (coming soon)"
    if r["iosDate"] == r["macDate"]:
        return f"{ios}, {mac}"
    return f'{ios} ({iso_nice(r["iosDate"])}), {mac} ({iso_nice(r["macDate"])})'

def wc_row(x):
    pro = ' <span class="pro-tag">Guardian Pro</span>' if x.get("pro") else ""
    links = []
    for l in x.get("links", []):
        href, label = wc_link(l)
        if not href:
            continue   # wc_check warns; the dated row stays
        ext = href.startswith("https://")
        links.append(f'<a href="{e(href)}"{" rel=" + chr(34) + "noopener" + chr(34) if ext else ""}>{e(label)}{I_EXT if ext else ""}</a>')
    return (f'<li><h3>{e(x["title"])}{pro}</h3>' + (f'<p>{e(x["text"])}</p>' if x.get("text") else "")
            + (f'<p class="wc-a">{" ".join(links)}</p>' if links else "") + "</li>")

def wc_body():
    """Everything between the site header and the footer; --check requires the built page to hold exactly this."""
    crumb_html, _ = crumbs([("Home", "/"), ("What changed", None)])
    secs = "\n".join(
        f'        <section class="card wc" aria-labelledby="wc-{r["iosDate"]}">\n'
        f'          <h2 id="wc-{r["iosDate"]}"><time datetime="{r["iosDate"]}">{iso_nice(r["iosDate"])}</time></h2>\n'
        f'          <p class="wc-v">{wc_versions(r)}</p>\n          <ul>{"".join(map(wc_row, r["rows"]))}</ul>\n        </section>'
        for r in WC["releases"])
    return head_block(crumb_html, "What changed", e(WC["lead"])) + f"""
  <div class="v2-main">
    <div class="wrap wide">
      <div class="answer">
{secs}
        {related_links(("/medxpress-guide.html", "/medxpress-checklist.html"), ("/faa-medications/", "/faa-conditions/"))}
      </div>
    </div>
  </div>
  </main>"""

def wc_page():
    title = "What changed | Pilot Medical Guardian"
    _, crumb_ld = crumbs([("Home", "/"), ("What changed", None)])
    ld = {"@context": "https://schema.org", "@graph": [crumb_ld, {
        "@type": "WebPage", "name": title, "description": WC["desc"], "url": SITE + WHAT_CHANGED,
        "publisher": {"@type": "Organization", "name": "Pilot Medical Guardian", "url": SITE + "/"}}]}
    return page(WHAT_CHANGED, title, WC["desc"], wc_body(), ld, WC_CT, None, WC["changed"])

# Our own words on the page never say what a pilot may do or how the FAA will decide, and never carry a dash.
WC_NEVER = re.compile(r"[\u2013\u2014]|\b(?:approv\w*|cleared|(?:dis)?qualif\w+|issued?|(?:in)?eligib\w+|acceptable|safe(?:ly)?|unsafe|fly(?:ing)?"
                      r"|den(?:y|ied|ial)|allowed|permitted|grounded)\b", re.I)
# "36 hours", "36-hour", "thirty hours", and both ends of "12 to 36 hours".
_N = r"\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fourteen|twenty|thirty|sixty|ninety"
_WC_NUM = re.compile(rf"\b({_N})(?=(?:\s*(?:to|or|and|-)\s*(?:{_N}))?[\s-]*(minute|hour|day|week|month|year)s?\b)", re.I)
def wc_nums(t): return {(n.lower(), u.lower()) for n, u in _WC_NUM.findall(t)}

def wc_row_problems(x):
    """What is wrong with one row's words ([] = nothing). Every number with a unit must be in the release note the row
    names: a shipped note never changes, so an FAA change later cannot turn this red and hold back a content deploy."""
    ours = [x["title"], x.get("text", "")] + [l["label"] for l in x.get("links", [])]
    out = [f"a dash or a verdict word in: {t}" for t in ours if WC_NEVER.search(t)]
    if not x.get("note"):
        out.append(f'no release note named for: {x["title"]}')
    out += [f'{n} {u}s is not in the release note for: {x["title"]}' for n, u in sorted(wc_nums(" ".join(ours)) - wc_nums(x.get("note", "")))]
    return out

def wc_controls():
    """Negative controls, run on every --check: wc_row_problems catches each of these."""
    ok = {"title": "Lunesta (eszopiclone)", "text": "The FAA's wait after the last dose is 36 hours.", "note": "the wait is now 36 hours."}
    bad = ["You can fly after taking it.", "Your certificate will be issued.", "The FAA will issue it.", "You are cleared.", "You qualify.",
           "It is not disqualifying.", "Both are acceptable.", "You are eligible.", "It is approved.", "The wait is 30 hours.",
           "The wait is 36 days.", "A wait \u2014 36 hours.", "A 30-hour wait.", "Wait 12 to 36 hours.", "Wait thirty hours.",
           "Wait 2 years.", "Wait 90 minutes.", "You will be denied.", "You are allowed to take it."]
    fails = [t for t in bad if not wc_row_problems({**ok, "text": t})]
    if not wc_row_problems({**ok, "note": ""}):
        fails.append("a row with no release note")
    if wc_row_problems(ok) or wc_row_problems({**ok, "text": "A 36-hour wait."}) or WC_NEVER.search("Special Issuance"):
        fails.append("(a good row does not pass)")
    if "<a " in wc_row({**ok, "links": [{"med": "no-such-drug", "label": "x"}, {"caci": "no-such-worksheet", "label": "x"}]}):
        fails.append("a link to a medication or worksheet v1/ does not have")
    return fails

def wc_check():
    """The What changed page: real dates, none in the future, newest first; every row names its release note and says no
    number the note does not; every site link opens a page that exists; our wording has no dash and no verdict; and the
    built page is exactly what what-changed.json renders to. What a v1/ change can cause is a ::warning:: only, because a
    content deploy must not wait for this page: a linked medication or worksheet that is gone (the row stays, without
    the link), and a number the linked medication entry no longer shows (the row is dated)."""
    bad = 0
    def no(why):
        nonlocal bad
        print("WHAT CHANGED", why); bad += 1
    def day(iso, what):
        try:
            d = datetime.date.fromisoformat(iso)
        except (TypeError, ValueError):
            no(f"{what} is not a date: {iso}"); return None
        if d > TODAY:
            no(f"{what} is in the future: {iso}")
        return d
    for k in wc_controls():
        no(f"this check is broken, it misses: {k}")
    day(WC["changed"], "changed")
    ios, mac = [day(r["iosDate"], "iosDate") for r in WC["releases"]], [day(r["macDate"], "macDate") for r in WC["releases"] if r is not WC["releases"][0] or r["macDate"]]
    if None not in ios + mac and (ios != sorted(set(ios), reverse=True) or mac != sorted(mac, reverse=True)):
        no("the releases are not newest first, one per iPhone date")
    for t in (WC["lead"], WC["desc"]):
        if WC_NEVER.search(t):
            no(f"a dash or a verdict word in: {t}")
    by_slug = {slugs[m["genericName"]]: m for m in MEDS}
    def warn(why): print(f"::warning title=What changed::{why}")
    for r in WC["releases"]:
        for x in r["rows"]:
            for why in wc_row_problems(x):
                no(why)
            entries = []
            for l in x.get("links", []):
                if not wc_link(l)[0]:
                    warn(f'v1/ no longer has {l.get("med") or l.get("caci")}, so the row "{x["title"]}" leaves that link out')
                elif "med" in l:
                    entries.append(by_slug[l["med"]]["faaStatusDescription"])
                elif "href" in l and not os.path.exists(os.path.join(OUT, l["href"].lstrip("/"))):
                    no(f'a link opens a page that does not exist: {l["href"]}')
            for n, u in sorted(wc_nums(x.get("text", "")) - wc_nums(" ".join(entries))) if entries else ():
                warn(f'the row "{x["title"]}" says {n} {u}s, which its medication entry no longer does')
    try:
        doc = open(os.path.join(OUT, WHAT_CHANGED.lstrip("/")), encoding="utf-8").read()
        if None in ios + mac or doc.count("<main") != 1 or wc_body() not in doc:
            no("the built page is not what what-changed.json renders to")
    except FileNotFoundError:
        no("the page is missing")
    print(f'check: What changed, {sum(len(r["rows"]) for r in WC["releases"])} rows in {len(WC["releases"])} releases, {bad} problem(s)')
    return bad

# ---------------------------------------------------------------- homepage
def home_section(ame_total):
    # The medication row's MED SEEDS block (patch_med_seeds fills it) took the place of the 12-drug "Popular:" row,
    # whose pages Google had all indexed (SEO panel plan week 1).
    # 11/30: one condition page on the homepage, the ADHD page, by its own name, right after Conditions.
    CP = "".join(f'<span aria-hidden="true">|</span><a href="{cpage_url(cp)}">{e(cp["name"])}</a>'
                 for cp in CPAGES if cp["slug"] == "adhd")
    states = "".join(f"<li>{state_link(st)}</li>" for st in sorted(ame_by_state, key=lambda c: STATES[c]))
    return f"""
  <!-- FREE FAA LOOKUPS (preview 2026-11-14): generated by sitegen/gen_faa_pages.py -->
  <section class="lookup-home" id="lookups" aria-labelledby="lookups-h">
    <div class="wrap">
      <h2 id="lookups-h">Free FAA lookups. No account.</h2>
      {lookup_bar()}
      <p class="lk-links"><a href="/faa-medications/"><span class="num">{len(MEDS)}</span> medications</a><span aria-hidden="true">·</span><a href="/faa-conditions/#tables"><span class="num">{len(DISPO)}</span> FAA tables</a><span aria-hidden="true">·</span><a href="/faa-conditions/#si"><span class="num">{len(SI)}</span> Special Issuance conditions</a><span aria-hidden="true">·</span><a href="/aviation-medical-examiners/"><span class="num">{ame_total:,}</span> examiner listings</a></p>
      <p class="lk-links lk-plain"><a href="/faa-medications/">Medications</a><span aria-hidden="true">|</span><a href="/faa-conditions/">Conditions</a>{CP}<span aria-hidden="true">|</span><a href="/aviation-medical-examiners/">Find an AME</a><span aria-hidden="true">|</span><a href="/lookups.html">All free lookups &rarr;</a></p>
      {SEED_OPEN}
      {SEED_CLOSE}
      <details class="ty" style="max-width:640px;margin:var(--v-3) auto 0;border-top:1px solid var(--v-line)">
        <summary>Aviation medical examiners by state</summary>
        <ul class="ty-l" style="columns:2 15rem">{states}</ul>
      </details>
    </div>
  </section>
"""

# ---------------------------------------------------------------- static pages: shared header + footer
# page: (ct token already in that page's Download link, current header item). expire.html is a redirect stub.
STATIC_SHELL = {
    "index.html": ("web-home", None), "features.html": ("web-features", "features"),
    "lookups.html": ("web-lookups", "lookups"), "guides.html": ("web-guides", "guides"),
    "pricing.html": ("web-pricing", "pricing"), "faq.html": ("web-faq", "faq"),
    "privacy.html": ("web-privacy", None), "terms.html": ("web-terms", None),
    "whats-new.html": ("web-whatsnew", None), "thanks.html": ("web-thanks", None),
    "autofill.html": ("seo-autofill", "guides"), "basicmed-guide.html": ("seo-basicmed", "guides"),
    "faa-form-8700-2.html": ("seo-8700", "guides"), "faa-medical-duration.html": ("seo-duration", "guides"),
    "faa-medxpress-app.html": ("seo-mxapp", "guides"), "medxpress-checklist.html": ("seo-checklist", "guides"),
    "medxpress-guide.html": ("seo-mxguide", "guides"), "special-issuance.html": ("seo-si", "guides"),
    "windows.html": ("windows-page", "guides"),
    "faa-medical-calculator.html": ("seo-calc", "guides"),   # 12/1 calculator page (Ryan "Lets do the calculator"; no Google tag)
    "about.html": ("web-about", None),   # 11/30 "About these pages and sources" (hand-written; no Google tag)
}
HUBS = {"features.html", "lookups.html", "guides.html", "pricing.html", "faq.html"}

def patch_shell():
    """Write the shared header, footer, skip link and CSS cache keys into every static page.
    Idempotent: a second run leaves the pages unchanged."""
    no_main = []
    for name, (ct, current) in STATIC_SHELL.items():
        p = os.path.join(OUT, name)
        if not os.path.exists(p):
            continue
        s = open(p, encoding="utf-8").read()
        # (a) header, guarded by the page's own App Store campaign token
        m = re.search(r'  <header class="site-nav">[\s\S]*?</header>', s)
        assert m and f"ct={ct}&" in m.group(0), f"{name}: header or ct={ct} missing"
        s = s[:m.start()] + nav(ct, current, exact=name in HUBS) + s[m.end():]
        # (b) footer: keep any page-specific plain-text line (no link, not the two shared lines)
        m = re.search(r'  <footer[^>]*>[\s\S]*?</footer>', s)
        assert m, f"{name}: footer missing"
        kept = [x for x in re.findall(r'<p(?:\s[^>]*)?>([\s\S]*?)</p>', m.group(0))
                if "<a " not in x and "YellowArc" not in x and "Not affiliated with or endorsed by the FAA." not in x]
        extra = "".join(f'<p class="foot-note">{x}</p>' for x in kept)
        s = s[:m.start()] + footer(extra) + s[m.end():]
        # (c) CSS cache keys
        s = re.sub(r'/site\.css\?v=[^"]*"', f'/site.css?v={SITE_CSS_V}"', s)
        s = re.sub(r'/site-home\.css\?v=[^"]*"', f'/site-home.css?v={HOME_CSS_V}"', s)
        # (c2) every static page with an App Store link loads /retag.js, the tag-free App Store link tagging
        #      (moved out of Google's part 11/30), whether or not the page loads the Google tag; without it a
        #      utm, AI, Aero Crew News, ad or search visit would file under the page token, and a Mac would get
        #      the iPhone listing. The line goes right after Google's part where the page loads it, otherwise
        #      right before the charset line. Added only when missing, so it is idempotent.
        if "apps.apple.com" in s and 'src="/retag.js"' not in s:
            if ADS_TAG in s:
                s = s.replace(ADS_TAG, ADS_TAG + "\n" + RETAG_TAG, 1)
            else:
                m = re.search(r'^[ \t]*<meta charset=', s, re.M)
                assert m, f"{name}: App Store links but no charset line to put /retag.js before"
                s = s[:m.start()] + RETAG_TAG + "\n" + s[m.start():]
        # (c3) and right after it the App Store tap counter; idempotent the same way.
        if 'src="/retag.js"' in s and 'src="/app-taps.js"' not in s:
            # /retag.js written any other way: nothing is added, and footer_check() warns. Never a stopped deploy.
            s = s.replace(RETAG_TAG, RETAG_TAG + "\n" + TAPS_TAG, 1)
        # (d) skip link to <main id="main">
        if re.search(r"<main(?![^>]*\sid=)[^>]*>", s) and 'id="main"' not in s:
            s = re.sub(r"<main(?![^>]*\sid=)([^>]*)>", r'<main\1 id="main">', s, count=1)
        if 'id="main"' in s and "Skip to content" not in s:
            s = re.sub(r"(<body[^>]*>\n)", r'\1  <a class="skip" href="#main">Skip to content</a>\n', s, count=1)
        # (e) <main> opens right after the site header, so the page's own header (breadcrumb and H1)
        #     is inside it and "Skip to content" lands above the title. A page's old <main class="x">
        #     becomes <div class="x page-main"> in place, closed where the old </main> was.
        hdr_end = s.index("</header>", s.index('<header class="site-nav">')) + len("</header>")
        mm = re.search(r"\n  <main\b([^>]*)>", s)
        if mm and not s[hdr_end:].lstrip().startswith('<main id="main">'):
            cls = re.search(r'class="([^"]*)"', mm.group(1))
            if cls:
                s = s[:mm.start()] + f'\n  <div class="{cls.group(1)} page-main">' + s[mm.end():]
                close = s.index("\n  </main>", mm.start())
                s = s[:close] + "\n  </div>" + s[close:]
            else:
                s = s[:mm.start()] + s[mm.end():]
            s = s[:hdr_end] + '\n\n  <main id="main">\n' + s[hdr_end:].lstrip("\n")
        assert s.count("<main") <= 1 and ("<main" not in s or "<h1" not in s or s.index("<main") < s.index("<h1")), f"{name}: H1 outside <main>"
        if "<main" not in s:
            no_main.append(name)
        open(p, "w", encoding="utf-8").write(s)
    if no_main:
        print("static pages without <main> (no skip link yet):", ", ".join(no_main))

def patch_home(section):
    p = os.path.join(OUT, "index.html")
    s = open(p, encoding="utf-8").read()
    s = re.sub(r"\n  <!-- FREE FAA LOOKUPS[\s\S]*?</section>\n", "\n", s)  # idempotent
    s = re.sub(r'<link rel="stylesheet" href="/site-v2\.css\?v=[^"]*">\n', "", s)
    s = re.sub(r'<script defer src="/faa-lookup\.js\?v=[^"]*"></script>\n', "", s)
    s = s.replace("</head>", f'<link rel="stylesheet" href="/site-v2.css?v={V}">\n<script defer src="/faa-lookup.js?v={V}"></script>\n</head>', 1)
    if '<body class="v2 v2-home">' not in s:
        s = s.replace("<body>", '<body class="v2 v2-home">', 1)
    anchor = "  <!-- THREE JOBS -->"  # 11/27: the strip sits right under the hero, on the first screen at 1280x800
    assert anchor in s, "homepage anchor missing"
    s = s.replace(anchor, section.lstrip("\n") + "\n" + anchor, 1)
    s = re.sub(r"\n{3,}(  <!-- (?:FREE FAA LOOKUPS|THREE JOBS|PRIVACY))", r"\n\n\1", s)  # idempotent: no blank lines pile up between runs
    open(p, "w", encoding="utf-8").write(s)

def patch_lookups():
    """/lookups.html: the search bar plus one card per lookup index, each card's text taken from that
    index page's own h1 and meta description (so counts and wording stay in step with the pages)."""
    p = os.path.join(OUT, "lookups.html")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8").read()
    cards = []
    ame_total = sum(len(v) for v in ame_by_state.values())
    # Ryan 11/27: short titles and a count on each card; the description is the index page's own meta description.
    for href, f, title, count in (("/faa-medications/", "faa-medications/index.html", "Medications", f'<span class="num">{len(MEDS)}</span> medications'),
                                  ("/faa-conditions/", "faa-conditions/index.html", "Conditions and disposition tables",
                                   f'<span class="num">{len(DISPO)}</span> FAA tables · <span class="num">{len(SI)}</span> Special Issuance conditions'),
                                  ("/aviation-medical-examiners/", "aviation-medical-examiners/index.html", "Find an AME", f'<span class="num">{ame_total:,}</span> examiner listings')):
        doc = open(os.path.join(OUT, f), encoding="utf-8").read()
        desc = re.search(r'<meta name="description" content="([^"]*)"', doc).group(1)
        cards.append(f'        <a class="gcard" href="{href}"><h3>{title}</h3><p class="gcard-count">{count}</p><p>{desc}</p><span class="gcard-go">Open &rarr;</span></a>')
    block = ("  <!-- LOOKUP CARDS: generated by scripts/gen_faa_pages.py -->\n      " + lookup_bar() +
             '\n      <div class="gcards lk-cards">\n' + "\n".join(cards) + "\n      </div>\n  <!-- /LOOKUP CARDS -->")
    s = re.sub(r"  <!-- LOOKUP CARDS[\s\S]*?<!-- /LOOKUP CARDS -->", lambda m: block, s, count=1)
    s = re.sub(r'<link rel="stylesheet" href="/site-v2\.css\?v=[^"]*">\n', "", s)
    s = re.sub(r'<script defer src="/faa-lookup\.js\?v=[^"]*"></script>\n', "", s)
    s = s.replace("</head>", f'<link rel="stylesheet" href="/site-v2.css?v={V}">\n<script defer src="/faa-lookup.js?v={V}"></script>\n</head>', 1)
    open(p, "w", encoding="utf-8").write(s)

# ---------------------------------------------------------------- the medication row, MED SEEDS (6 pages)
# SEO panel plan week 1 (Ryan 11/30 "Yes go"; docs repo growth/2026-11-30-seo-panel-plan.md): ONE fixed row, no
# rotation, of the medication pages Google had not indexed on 11/29 that have measured pilot search demand, linked
# from six pages Google rereads every few days so its crawler reaches them sooner. Who is in it, in what order and
# why: the _about lines of scripts/data/crawl_seeds.json, the row's only home. patch_med_seeds() is its one writer:
# it fills the MED SEEDS block on each page in SEED_PAGES (home_section and med_index write an empty block; the
# static pages carry theirs by hand, outside any FAA text and outside the FAQ's search markup) and stops the build
# if a page has lost its block. Names only, spelled exactly as v1/medications.json spells them, brand first: no FAA
# status, no verdict, nothing that reads as an FAA list. The heading and the link wording are DRAFTS for Ryan.
# site.css carries the .med-seeds rules. On the crawl-seeds branch SITE_CSS_V was NOT bumped for them on purpose: a bump
# rewrites every page, and the git-dated sitemap would then re-date static pages that did not change. The wave 2 release
# (11/30) bumped it to 20261130s: its new footer links already change every page, so the bump re-dates nothing more,
# and returning visitors get the row's rules (and the filter rule that hides it) at once. GitHub Pages serves site.css with
# max-age=600, and before the new rules arrive the row is a plain paragraph of links.
SEEDS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "crawl_seeds.json"), encoding="utf-8"))
SEED_OPEN = "<!-- MED SEEDS: generated by scripts/gen_faa_pages.py from scripts/data/crawl_seeds.json -->"
SEED_CLOSE = "<!-- /MED SEEDS -->"
SEED_RE = re.compile(r"^([ \t]*)<!-- MED SEEDS\b[^\n]*-->\n[\s\S]*?<!-- /MED SEEDS -->", re.M)
# page -> whether the medication list link follows the row (the plan: the duration page and Items 17/18/19).
SEED_PAGES = {"index.html": False, "faa-medical-duration.html": True, "medxpress-guide.html": True,
              "faq.html": False, "lookups.html": False, "faa-medications/index.html": False}
SEED_NEVER = re.compile(r"\b(?:approved|allowed|acceptable|safe)\b|[\u2013\u2014]", re.I)   # never in our own words here

def seed_warn(msg):
    """A warning, not a stop: GitHub Actions shows it on the deploy run; locally it is one printed line."""
    print(f"::warning title=crawl_seeds.json::{msg}")

def seed_links():
    """(href, label) per entry, in the data file's order. The row's own rules stop the build: a CONTROL page of the
    index-request test, a page listed twice, a word or dash our own wording never uses. A change that comes from v1/
    does not stop it, because pages.yml builds the site before it stages v1/ and a stop there would hold back the
    app's content in the same push: a page v1/ no longer has is left out, a brand v1/ no longer spells that way is
    dropped (the generic name then stands alone; the same for a typo in crawl_seeds.json), and a v1/ name with a word or dash the row never shows is left
    out, each with a warning. Then update crawl_seeds.json to match."""
    by_slug = {slugs[m["genericName"]]: m for m in MEDS}
    control, out = set(SEEDS["control"]["slugs"]), []
    listed = [d["slug"] for d in SEEDS["drugs"]]
    assert len(set(listed)) == len(listed), "crawl_seeds.json: a page is in the row twice"
    for t in (SEEDS["heading"], SEEDS["listLink"]):
        assert not SEED_NEVER.search(t), f"crawl_seeds.json: {t!r} says what our own wording never says"
    for d in SEEDS["drugs"]:
        s, b = d["slug"], d.get("brands") or []
        assert s not in control, f"crawl_seeds.json: {s} is a CONTROL page of the index-request test; never link it"
        m = by_slug.get(s)
        if not m:
            seed_warn(f"v1/ has no medication page {s}.html, so the row leaves it out"); continue
        gone = [x for x in b if x not in (m.get("brandNames") or [])]
        if gone:
            seed_warn(f"{s}: v1/ lists no brand spelled {', '.join(gone)}, so the row shows {s} without it")
            b = [x for x in b if x not in gone]
        names = (", ".join(b[:-1]) + " and " + b[-1]) if len(b) > 1 else "".join(b)
        label = f'{names} ({m["genericName"]})' if names else cap1(m["genericName"])
        if SEED_NEVER.search(label):
            seed_warn(f"{s}: the v1/ name {label!r} has a word or dash the row never shows, so the row leaves it out"); continue
        out.append((f"/faa-medications/{s}.html", label))
    if not out:
        seed_warn("no entry is left, so the MED SEEDS blocks stay empty")
    return out

def seed_row(indent, list_link, links):
    """One <span> per name, its separator dot inside it and held to the name by a no-break space, so a line never
    starts with a dot and a dot never sits alone on a line (site.css .med-seeds). No links: an empty block."""
    if not links:
        return ""
    dot = '&nbsp;<span aria-hidden="true">·</span>'
    units = " ".join(f'<span><a href="{h}">{e(n)}</a>{dot if i < len(links) - 1 else ""}</span>' for i, (h, n) in enumerate(links))
    row = f'{indent}<p class="med-seeds"><strong>{e(SEEDS["heading"])}:</strong> {units}</p>'
    if list_link:
        row += f'\n{indent}<p class="med-seeds-all"><a href="/faa-medications/">{e(SEEDS["listLink"])}</a></p>'
    return row + "\n"

def patch_med_seeds():
    """Write the row into the one MED SEEDS block on each page in SEED_PAGES. Idempotent."""
    links = seed_links()   # once, so a warning prints once
    for name, list_link in SEED_PAGES.items():
        p = os.path.join(OUT, name)
        s = open(p, encoding="utf-8").read()
        n = len(SEED_RE.findall(s))
        assert n == 1, f"{name}: needs exactly one MED SEEDS block, found {n}"
        s = SEED_RE.sub(lambda m: f"{m.group(1)}{SEED_OPEN}\n{seed_row(m.group(1), list_link, links)}{m.group(1)}{SEED_CLOSE}", s)
        open(p, "w", encoding="utf-8").write(s)

# Last time the generated pages changed in a way a reader sees (main content, links, the app block): 2026-12-01 the
# Guides menu and footer gained the FAA medical expiration calculator link on every page (Ryan 12/1); 2026-11-30 the
# footer's two new links (About these pages and sources, the MedGuide table) on every page, approvals wave 2; before
# that 2026-11-29 new titles, A-to-Z links, the "how the app helps" blocks. A page's <lastmod> is the later of this and
# its own FAA check date. Bump it ONLY for a visible change to the generated pages, never for a CSS or ?v= bump: Google
# uses lastmod only while it is "consistently and verifiably accurate" (its own examples of a significant change
# include "links on the page"), and Bing uses it to choose what to recrawl (index audit 2026-11-29: all 674 dates were
# older than the pages). The wave 2 bump also keeps the sitemap in step with IndexNow, which submits every page whose
# .html changed in the deploy.
PAGES_CHANGED = "2026-12-28"
# The 56 state pages and the AME index: town links, "Nearby states", and counts of examiners instead of listings. Set it to
# the day they go live.
AME_CHANGED = "2026-12-28"
# The 13 medication pages whose FAA box became "My note" (ours_only). Set it to the day that change goes live: a
# PAGES_CHANGED bump would re-date all 596 medication pages.
NOTE_CHANGED = "2026-11-30"
# The medication pages that cite the MedGuide got the "FAA documents" link to the MedGuide table (cites_mg). Set it to
# the day that link goes live; only those pages move.
MG_LINKS_CHANGED = "2026-11-30"
# The conditions hub's own last visible change: the "How I check them" link in its stamp (about-page, live 2026-11-30).
# Set it to the day a conditions hub change goes live.
COND_INDEX_CHANGED = "2026-11-30"

def sitemap(urls):
    urls = [((u, max(lm or PAGES_CHANGED, PAGES_CHANGED)), pr) for (u, lm), pr in urls]
    p = os.path.join(OUT, "sitemap.xml")
    s = open(p, encoding="utf-8").read()
    s = re.sub(r"\s*<!-- FAA lookups -->[\s\S]*?<!-- /FAA lookups -->", "", s)
    block = "\n  <!-- FAA lookups -->\n" + "".join(
        f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{lm}</lastmod>\n    <changefreq>monthly</changefreq>\n    <priority>{pr}</priority>\n  </url>\n"
        for (u, lm), pr in urls) + "  <!-- /FAA lookups -->\n"
    open(p, "w", encoding="utf-8").write(s.replace("</urlset>", block + "</urlset>"))

# ---------------------------------------------------------------- check (CI)
def check():
    """Every medication page's FAA box must equal the JSON's FAA part, verbatim, and an ours_only page must have no FAA
    box. The "Not individually listed" line, every informationalNote line and every line of an ours_only description
    must never sit in an FAA box, and "My note" must show exactly them, with no em or en dash. What it does NOT test: the
    framing sentences we write beside quoted FAA words on other pages (e.g. "That is what the FAA publishes, not a
    determination about you."), which are part of those pages' FAA part."""
    bad = n_note = n_nobox = 0
    known = set(slugs.values())   # every slug with a v1/medications.json entry
    for k in add_controls(MEDS[0]):
        print("ADD BUTTON CHECK is broken, it misses:", k); bad += 1
    # A page left behind by an entry that is gone would still offer its button.
    for f in sorted(os.listdir(os.path.join(OUT, "faa-medications"))):
        if f.endswith(".html") and f not in ("index.html", "medguide.html") and f[:-5] not in known:
            print("NO ENTRY in v1/medications.json for", f); bad += 1
    for m in MEDS:
        p = os.path.join(OUT, "faa-medications", slugs[m["genericName"]] + ".html")
        try:
            doc = open(p, encoding="utf-8").read()
        except FileNotFoundError:
            print("MISSING", p); bad += 1; continue
        faa, inner = faa_part(m), note_inner(m)
        boxes = re.findall(r'<section class="faa-text"[^>]*>\n([\s\S]*?)\n        </section>', doc)
        notes = re.findall(r'<section class="my-note"[^>]*>\n([\s\S]*?)\n        </section>', doc)
        why = []
        if doc.count('class="faa-text"') != (1 if faa else 0) or boxes != ([prose(faa)] if faa else []):
            why.append("the FAA box is not the JSON's FAA part" if faa else "an FAA box on a page with no FAA text")
        if doc.count('class="my-note"') != (1 if inner else 0) or notes != ([inner] if inner else []):
            why.append("My note is not the JSON's own wording")
        ours = own_note(m.get("informationalNote")) + ("\n" + m["faaStatusDescription"] if ours_only(m) else "")
        ours = [e(l) for l in ours.split("\n") if l.strip()]
        if any("Not individually listed" in b or any(l in b for l in ours) for b in boxes):
            why.append("our own wording inside the FAA box")
        # Em OR en dash (review 11/30): no_dash() rewrites only the em dash, so an en dash in a v1/ note would reach
        # the page and still equal note_part(). This stops the deploy instead.
        if re.search("[\u2013\u2014]", "".join(notes)):
            why.append("a dash in My note")
        # My note's text, tags stripped, is the JSON's own wording (note_part), and every link in it (2C, NOTE_LINKS)
        # opens a medication page that exists.
        for nh in notes:
            body_html = nh.split('<p class="my-note-d">', 1)[-1].split("</p>", 1)[-1]
            got = [html.unescape(re.sub(r"<[^>]+>", "", p.replace("<br>", "\n"))) for p in re.findall(r"<p>([\s\S]*?)</p>", body_html)]
            if got != [p.strip() for p in re.split(r"\n\s*\n", note_part(m).strip()) if p.strip()]:
                why.append("My note's text differs from the JSON's wording")
            for href in re.findall(r'<a href="([^"]+)"', nh):
                if not (href.startswith("/faa-medications/") and os.path.exists(os.path.join(OUT, href.lstrip("/")))):
                    why.append(f"a link in My note opens a page that does not exist: {href}")
        # Review finding 2 (11/30): a page with no FAA text must not say the app keeps "this same FAA medication
        # reference" (the 12/13 card says neither; this stays as a guard).
        if ours_only(m) and "keeps this same FAA medication reference" in doc:
            why.append('a My note page says "this same FAA medication reference"')
        # The Add card (12/22; the 12/13 download card's place and rules): exactly one, directly after the FAA box (or a first My note: only whitespace
        # between them) and before Source. Its two badges carry the card's own tag and nothing else on the page does;
        # everything outside the card is seo-med (header, smart banner). Review wf_0178e8c3-061.
        # The DM box (dm_box): exactly on its one page, word for word, right after the FAA box; the card test below reads past it.
        dm = dm_box(slugs[m["genericName"]])
        if doc.count('class="also-faa"') != bool(dm) or (dm and f"</section>{dm}\n" not in doc):
            why.append("the DM box is missing, changed or on the wrong page")
        doc = doc.replace(dm, "", 1) if dm else doc
        # "Get the app": twice on each GET_APP page, nowhere else; the store tag test below reads past it.
        ga = get_app(slugs[m["genericName"]])
        if doc.count("get-app") != (4 if ga else 0) or (ga and doc.count(ga) != 2):
            why.append("the Get the app buttons are missing, changed or on the wrong page")
        doc = doc.replace(ga, "") if ga else doc
        i_card, i_src = doc.find('<section class="app-block app-card"'), doc.find('<div class="src">')
        i_top = doc.find('class="faa-text"') if faa else doc.find('class="my-note"')
        j_top = doc.find("\n        </section>", i_top) if i_top >= 0 else -1
        if (doc.count('class="app-block') != 1 or not (0 <= i_top < j_top < i_card < i_src)
                or doc[j_top + len("\n        </section>"):i_card].strip()):
            why.append("not exactly one Add card directly after the FAA box and before Source")
        card = doc[i_card:doc.find("</section>", i_card) + len("</section>")] if i_card >= 0 else ""
        if re.findall(r"ct=([A-Za-z0-9_-]+)", card) != [MED_CARD_CT, MED_CARD_CT] or set(re.findall(r"ct=([A-Za-z0-9_-]+)", doc.replace(card, ""))) != {"seo-med"}:
            why.append(f"App Store tags: the card's two badges must be {MED_CARD_CT} and everything else seo-med")
        if card != med_card(m):
            why.append("the Add card is not this entry's card")
        why += add_problems(doc, slugs[m["genericName"]], known)
        if why:
            print("DIFFERS", m["genericName"] + ":", "; ".join(why)); bad += 1
        n_note += bool(inner); n_nobox += not faa
    # Review finding 1 (11/30): the About page names the My note count in words; it must match the data.
    _about = open(os.path.join(OUT, "about.html"), encoding="utf-8").read()
    _n_ours = sum(map(ours_only, MEDS))
    if f"On {_n_ours} entries that text is my own note" not in _about:
        print(f"DIFFERS about.html: the My note count is not {_n_ours}"); bad += 1
    for w in dict.fromkeys(note_link_warnings):
        print(f"::warning title=My note link::{w}")
    print(f"check: {len(MEDS) - bad} of {len(MEDS)} medication pages match the JSON exactly "
          f"(FAA box = the JSON's FAA part; {n_note} with My note, {n_nobox} with no FAA text and no FAA box; one Add button each, for its own entry)")
    def flat(h):
        h = re.sub(r'<a class="on-page"[^>]*>[\s\S]*?</a>', " ", h)
        h = re.sub(r"<svg\b[\s\S]*?</svg>", "", h)
        h = re.sub(r"</?(?:strong|a)\b[^>]*>", "", h)   # inline: no word break
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
    cbad = 0
    for cp in CPAGES:
        p = os.path.join(OUT, cpage_url(cp).lstrip("/"))
        try:
            doc = open(p, encoding="utf-8").read()
        except FileNotFoundError:
            print("MISSING", p); cbad += 1; continue
        for b in cp["blocks"]:
            blk = re.search(rf"<!-- faa:{re.escape(b['id'])} -->\n([\s\S]*?)\n<!-- /faa:{re.escape(b['id'])} -->", doc)
            want = re.sub(r"\s+", " ", " ".join(cunits(b["content"]))).strip()
            if not blk or flat(blk.group(1)) != want:
                print("DIFFERS", cp["slug"], b["id"]); cbad += 1
    print(f"check: {len(CPAGES)} condition page(s), {cbad} block(s) differ from condition-pages/")
    # Near-me data: every listing once, 9 fields, positions rounded to 2 decimals or null, nothing the state pages
    # do not show, each position plausible for its town; the ZIP file decodes to the Census CSV, rounded.
    nbad = 0
    try:
        nf = json.load(open(os.path.join(OUT, NEAR_JSON), encoding="utf-8")); near, nslug = nf["r"], nf["s"]
    except (FileNotFoundError, KeyError, ValueError, TypeError):
        print("MISSING or unreadable", NEAR_JSON); near, nslug, nbad = [], {}, 1
    total = sum(len(v) for v in ame_by_state.values())
    if near and len(near) != total:
        print(f"NEAR has {len(near)} rows, the directory has {total} listings"); nbad += 1
    if nslug and nslug != {st: state_slug(st) for st in ame_by_state}:
        print("NEAR state slugs differ"); nbad += 1
    streets = {(a.get("streetAddress") or "").strip().lower() for a in AMES} - {""}
    def two(x): return isinstance(x, (int, float)) and not isinstance(x, bool) and round(x, 2) == x
    for r in near:
        ok = (len(r) == 9 and r[3] in nslug and ((r[7] is None and r[8] is None) or (two(r[7]) and two(r[8])))
              and not any(isinstance(x, str) and ("@" in x or x.strip().lower() in streets) for x in r))
        if not ok:
            print("NEAR ROW", r[:4]); nbad += 1
    if near and near != near_rows():
        print("NEAR DIFFERS from the directory data"); nbad += 1
    town = collections.defaultdict(list)
    for r in near:
        if r[7] is not None:
            town[(r[2].lower(), r[3])].append((r[7], r[8]))
    for (c, st), pts in town.items():
        for i, p in enumerate(pts):
            rest = pts[:i] + pts[i + 1:]
            if len(rest) >= 2 and miles(p, median_pt(rest)) > NEAR_FAR_MI:
                print("NEAR POSITION far from its town:", c, st, p); nbad += 1
    none = sorted({f"{r[2]}, {r[3]}" for r in near if r[7] is None})
    try:
        zf = json.load(open(os.path.join(OUT, ZIP_JSON), encoding="utf-8"))["z"]
        if zf != zip_points():
            print("ZIP file differs from", ZIP_CSV); nbad += 1
    except (FileNotFoundError, KeyError, ValueError, TypeError):
        print("MISSING or unreadable", ZIP_JSON); zf, nbad = [], nbad + 1
    print(f"check: {len(near)} near-me rows of {total} listings ({sum(1 for r in near if r[7] is None)} with no position: "
          f"{'; '.join(none) or 'none'}), {len(zf) // 3} ZIP points, {nbad} problem(s)")
    mbad = mg_check()
    wbad = wc_check()
    fbad = footer_check()
    tbad = tag_free_check()
    return 1 if bad or cbad or nbad or mbad or wbad or fbad or tbad else 0

# Pages that never load the Google tag: every generated lookup page (gtag=False, see NO_GTAG) and the hand-written
# about.html. Nothing rewrites about.html's head, and the about-page branch once carried /ads-conversion.js there
# (e151fb1c line 10, caught by hand), so this proves it at every deploy (review 11/30).
TAG_FREE_DIRS = ("faa-medications", "faa-conditions", "aviation-medical-examiners")
TAG_FREE_PAGES = ("about.html", "what-changed.html")
GOOGLE_TAG_RE = re.compile(r"googletagmanager|gtag\(|ads-conversion\.js")

def tag_free_check():
    """No tag-free page carries the Google tag, a gtag( call or /ads-conversion.js."""
    paths = [os.path.join(OUT, f) for f in TAG_FREE_PAGES]
    for d in TAG_FREE_DIRS:
        for root, dirs, files in os.walk(os.path.join(OUT, d)):
            paths += [os.path.join(root, f) for f in sorted(files) if f.endswith(".html")]
    n = bad = 0
    for p in paths:
        rel = os.path.relpath(p, OUT)
        try:
            doc = open(p, encoding="utf-8").read()
        except FileNotFoundError:
            print("MISSING", rel); bad += 1; continue
        n += 1
        hit = GOOGLE_TAG_RE.search(doc)
        if hit:
            print("GOOGLE TAG", rel, "carries", repr(hit.group(0))); bad += 1
    print(f"check: {n} tag-free pages, {bad} with the Google tag or /ads-conversion.js")
    return bad

def footer_check():
    """Every built or hand-written page with the site footer carries the About link, the MedGuide table link and the What
    changed link in it, once each (approvals wave 2: "About these pages and sources" on every footer; the MedGuide table
    in the footer; What changed 12/22)."""
    skip = {".git", ".github", "scripts", "audit", "condition-pages", "v1", "node_modules", "_site"}
    n = bad = uncounted = 0
    for root, dirs, files in os.walk(OUT):
        dirs[:] = [d for d in dirs if d not in skip and not d.startswith(".")]
        for f in files:
            if not f.endswith(".html"):
                continue
            doc = open(os.path.join(root, f), encoding="utf-8").read()
            feet = re.findall(r'<footer class="site-footer">[\s\S]*?</footer>', doc)
            if not feet:
                continue
            n += 1
            ft = feet[0]
            if (len(feet) != 1 or ft.count('<a href="/about.html">About these pages and sources</a>') != 1
                    or ft.count(f'<a href="{MG_PATH}">{e(MG_LINK)}</a>') != 1
                    or ft.count(f'<a href="{WHAT_CHANGED}">What changed</a>') != 1):
                print("FOOTER", os.path.relpath(os.path.join(root, f), OUT), "lacks the About, MedGuide table or What changed link"); bad += 1
            # The two counters, once each (12/28: faa-form-8700-2.html had gone without Cloudflare's from the start). A
            # warning, never a stopped deploy: this deploy also carries the app's content.
            if doc.count("cloudflareinsights.com/beacon") != 1 or doc.count(TAPS_TAG) != ("apps.apple.com" in doc):
                print(f"::warning title=Page not counted::{os.path.relpath(os.path.join(root, f), OUT)}: Cloudflare's counter or /app-taps.js is missing or doubled"); uncounted += 1
    print(f"check: {n} pages with the site footer, {bad} without the About, MedGuide table and What changed links; {uncounted} not counted by Cloudflare or /app-taps.js")
    return bad

def main():
    if args.check:
        sys.exit(check())
    medguide, recheck = mg_load()   # fails closed BEFORE anything is deleted or written; recheck is the narrow stop
    if "medguide" in slugs.values():
        sys.exit("MedGuide table: a medication page is already named medguide.html")
    for d in ("faa-medications", "faa-conditions", "aviation-medical-examiners"):
        shutil.rmtree(os.path.join(OUT, d), ignore_errors=True)
    urls = [(med_index(), "0.8")]
    urls.append((mg_page(medguide, recheck), "0.7"))
    urls += [(med_page(m), "0.6") for m in MEDS]
    for w in dict.fromkeys(note_link_warnings):
        print(f"::warning title=My note link::{w}")
    urls.append((cond_index(), "0.8"))
    urls += [(cond_page(cp), "0.7") for cp in CPAGES]
    urls.append((wc_page(), "0.5"))
    url, total, hims = ame_index()
    urls.append((url, "0.8"))
    urls += [(ame_state(st), "0.6") for st in sorted(ame_by_state)]
    n_near, n_placed = write_near()
    write_index()
    write_assets()
    patch_shell()
    patch_home(home_section(total))
    patch_lookups()
    patch_med_seeds()
    sitemap(urls)
    print(f"meds {len(MEDS)}, conditions 1 ({len(DISPO)} tables, {len(SI)} SI) + {len(CPAGES)} condition page(s), AME index + {len(ame_by_state)} states "
          f"({total} listings, {n_near} in the near-me file, {n_placed} with a position), sitemap +{len(urls)} urls")
    print(f"search template 2: {len(_MED_META) and sum(_MED_META[k] != med_title_desc(x) for x in MEDS for k in [slugs[x['genericName']]])} medication pages")
    for k, why in med_meta_kept:
        print(f"  kept its own title and description: {k} ({why})")
    if ame_oddities:
        print("AME location oddities:", ame_oddities)
    print("Near-me positions:", near_positions()[1])
    if unplaced_types:
        print("Browse by type: no rule places these categories, so they are under Other:", sorted(unplaced_types))

if __name__ == "__main__":
    main()
