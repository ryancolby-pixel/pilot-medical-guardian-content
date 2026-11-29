#!/usr/bin/env python3
"""Tell Bing (and the other IndexNow engines) which public pages just changed, so they re-read them
within minutes instead of waiting for their crawler. Ryan 11/29: "set up IndexNow".

WHY: Microsoft Copilot cites this site about 1,000 times a week (Bing Webmaster AI Performance,
SEO_METRICS 11/29), and its answers come from Bing's copy of the page. When an FAA change lands in a
medication or duration page, the corrected page should reach Bing fast.

PRIVACY: sends only the addresses of our own public pages. No visitor data.

HOW: IndexNow proves ownership with a key file at the site root, KEY.txt containing KEY. The key is
public by design (anyone can read the file); it only lets someone ping for THIS site.
Only URLs listed in sitemap.xml are ever sent, so internal files (audit/, v1/, scripts/) never are.
Google does not use IndexNow; it reads sitemap.xml as before.

Usage:
  python3 scripts/indexnow.py --since <sha> [--head <sha>]   # pages whose .html changed in that range
  python3 scripts/indexnow.py --all                         # every sitemap URL (one-off refresh)
  add --dry-run to print without sending.
Never exits non-zero for an IndexNow answer (a ping is advisory, not a gate); prints the outcome.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

HOST = "pilotmedicalguardian.com"
SITE = f"https://{HOST}"
ENDPOINT = "https://api.indexnow.org/indexnow"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def key():
    found = [os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "*.txt"))
             if re.fullmatch(r"[0-9a-f]{32}", os.path.basename(p)[:-4])]
    if len(found) != 1:
        sys.exit(f"expected exactly one IndexNow key file (32 hex chars).txt at the site root, found {found}")
    k = found[0]
    if open(os.path.join(ROOT, f"{k}.txt")).read().strip() != k:
        sys.exit("the key file must contain exactly its own name")
    return k


def sitemap_urls():
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", open(os.path.join(ROOT, "sitemap.xml")).read())


def url_for(path):
    """Repo path of an .html file -> its public URL (index.html is served at the folder)."""
    if path == "index.html":
        return SITE + "/"
    if path.endswith("/index.html"):
        return f"{SITE}/{path[:-len('index.html')]}"
    return f"{SITE}/{path}"


def changed_html(since, head):
    out = subprocess.run(["git", "-C", ROOT, "diff", "--name-only", "--diff-filter=AMR", f"{since}..{head}"],
                         capture_output=True, text=True, check=True).stdout.split()
    return [p for p in out if p.endswith(".html")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    k = key()
    allowed = sitemap_urls()
    if a.all:
        urls = allowed
    elif a.since:
        wanted = {url_for(p) for p in changed_html(a.since, a.head)}
        urls = [u for u in allowed if u in wanted]
    else:
        sys.exit("pass --since <sha> or --all")
    print(f"{len(urls)} sitemap URL(s) to submit")
    for u in urls[:15]:
        print("  ", u)
    if len(urls) > 15:
        print(f"   ... and {len(urls) - 15} more")
    if not urls or a.dry_run:
        return
    body = json.dumps({"host": HOST, "key": k, "keyLocation": f"{SITE}/{k}.txt",
                       "urlList": urls[:10000]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "pmg-indexnow/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            print(f"IndexNow answered {r.status} (200 or 202 = accepted)")
    except urllib.error.HTTPError as e:
        # 400 bad request, 403 key not valid (file missing or wrong), 422 URL not on this host, 429 too many
        print(f"::warning title=IndexNow ping not accepted::HTTP {e.code} {e.reason}. 403 means the key file "
              f"is not live yet or does not match.")
    except Exception as e:
        print(f"::warning title=IndexNow ping failed::{e}")


if __name__ == "__main__":
    main()
