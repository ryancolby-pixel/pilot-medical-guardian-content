/* App Store link tagging. This file makes NO network calls and sets NO cookies.
 *
 * WHAT IT DOES
 * Every App Store link on the site carries a per-page ct token (ct=web-home, ct=seo-med, ...),
 * which is how App Store Connect > Campaigns groups downloads. When a visit came from somewhere
 * that gets its own ASC row, this file rewrites the ct on the page's App Store links so ASC files
 * the download there instead of under the page token. Precedence, highest first:
 *   1. A Google ad click (gclid, gbraid or wbraid in the address) -> 'google-ads'
 *   2. utm_source in the landing address  -> 'web-<source>', e.g. web-post-site-1 (AI tools -> 'web-ai')
 *   3. A mapped referring site            -> its token: 'web-acn' (Aero Crew News), 'web-ai' (AI assistants),
 *                                            'web-links' (the December link outreach sites, pooled)
 *   4. Arrived from an organic search     -> a 'web-' token becomes 'seo-' ('seo-' tokens are already right)
 *   5. Anything else                      -> the token the page was written with, untouched
 * On a Mac it also points links that name no platform at the Mac App Store listing.
 *
 * PRIVACY
 * It reads only this page's address, the App Store links on this page, document.referrer, the
 * browser's user agent and touch support, and the values it keeps in sessionStorage, all inside the
 * browser. The script sends nothing: no request, no beacon, no image, no cookie. To carry a visit's
 * source from the landing page to the page where the visitor taps Download, it keeps one short token
 * (like 'web-post-site-1' or 'search') in sessionStorage, plus a '1' flag after a visit from a Google
 * ad. Both stay in this browser tab and are gone when the tab closes. This script never sends the
 * token anywhere. The token reaches Apple only as the ct on the App Store link the visitor taps.
 * pt is never touched: without it ASC collects nothing.
 *
 * WHERE IT LOADS
 * Every page with an App Store link: every generated page (scripts/gen_faa_pages.py, page()) and every
 * hand-written page in STATIC_SHELL that has one (patch_shell() adds the line, right after Google's part
 * where a page still loads it). Moved here on 11/30 out of the Google Ads click file, with the same rules,
 * the same tokens and the same sessionStorage keys. That file now holds only Google's click count and
 * loads only where the Google tag still loads. Add new token rules HERE only.
 */
(function () {
  'use strict';

  var AD_CT = 'google-ads';
  var AD_FLAG = 'pmg_from_google_ad';
  var SRC_FLAG = 'pmg_src_ct';
  var SEARCH = 'search';

  // Organic search referrers. A visitor arriving from one of these typed a query and chose us.
  var SEARCH_HOST = /(^|\.)(google|bing|duckduckgo|yahoo|ecosia|brave|startpage|qwant|yandex|baidu)\./i;

  // Referring sites that get their own ASC row (Hub 11/29, growth analysis): the January Aero Crew
  // News article, and AI assistants (Copilot cites the site ~1,000 times a week, yet no assistant
  // showed up in the referrers). Checked BEFORE the search rule: gemini.google.com would otherwise
  // read as a Google search. ChatGPT usually sends no referrer but adds utm_source=chatgpt.com to
  // its links, so AI utm sources pool into the same web-ai token instead of splitting under
  // Apple's 5-download floor.
  // 11/29 later: also Microsoft 365 Copilot, Copilot in Edge's sidebar, Meta AI, Grok, DeepSeek, Mistral and You.com.
  var AI_HOST = /(^|\.)(copilot\.microsoft\.com|copilot\.cloud\.microsoft|m365\.cloud\.microsoft|edgeservices\.bing\.com|chatgpt\.com|chat\.openai\.com|perplexity\.ai|gemini\.google\.com|claude\.ai|meta\.ai|grok\.com|chat\.deepseek\.com|chat\.mistral\.ai|you\.com)$/i;
  var AI_UTM = /^(chatgpt|openai|perplexity|copilot|gemini|claude|meta\.ai|grok|deepseek|mistral|you\.com)/i;
  // 11/30 (Hub, link outreach Dec 8 to 12): the 7 sites asked to link a free page here. They pool
  // into ONE token, web-links, because each alone would sit under Apple's 5-download floor. Two of
  // the 7 are EAA chapters, which all live on chapters.eaa.org, and a browser sends only the host,
  // so a visit from any EAA chapter page pools here too. Each name is anchored to the whole domain,
  // (^|\.)name$: www. and other subdomains match, suu.edu.evil.com and notsuu.edu do not.
  // LAST in REFERRER_CT on purpose, so Aero Crew News and the AI assistants are always decided
  // first. Like every referrer rule it runs before the search rule; that is safe because no search
  // engine uses any of these domains. Ad clicks and utm_source are settled before any referrer
  // rule, so this never overrides them.
  var LINK_HOST = /(^|\.)(chapters\.eaa\.org|suu\.edu|michiganflyers\.org|uca\.edu|flyhaa\.com|usaviationacademy\.com)$/i;
  var REFERRER_CT = [
    [/(^|\.)aerocrewnews\.com$/i, 'web-acn'],
    [AI_HOST, 'web-ai'],
    [LINK_HOST, 'web-links']
  ];

  // The referring host, or null when there is none or it is this site (internal navigation).
  function referrerHost() {
    try {
      if (!document.referrer) return null;
      var h = new URL(document.referrer).hostname;
      return h === window.location.hostname ? null : h;
    } catch (e) { return null; }
  }

  function referrerToken(h) {
    if (!h) return null;
    for (var i = 0; i < REFERRER_CT.length; i++) {
      if (REFERRER_CT[i][0].test(h)) return REFERRER_CT[i][1];
    }
    return null;
  }

  function qparam(name) {
    try {
      return new URL(window.location.href).searchParams.get(name);
    } catch (e) { return null; }
  }

  // ASC campaign tokens are short and plain. Keep to lowercase alphanumerics and hyphens.
  function slug(v) {
    return String(v).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 24);
  }

  function remember(v) { try { sessionStorage.setItem(SRC_FLAG, v); } catch (e) {} }
  function recall() { try { return sessionStorage.getItem(SRC_FLAG); } catch (e) { return null; } }

  function cameFromGoogleAd() {
    try {
      var q = window.location.search;
      if (/[?&](gclid|gbraid|wbraid)=/.test(q)) {
        try { sessionStorage.setItem(AD_FLAG, '1'); } catch (e) {}
        return true;
      }
      return sessionStorage.getItem(AD_FLAG) === '1';
    } catch (e) {
      // Private mode can throw on sessionStorage. Fall back to this page only.
      return /[?&](gclid|gbraid|wbraid)=/.test(window.location.search);
    }
  }

  /* Where this visit came from, decided once per page view: a ct token, SEARCH, or null.
   * Remembered for the session, because a visitor may land on one page, browse to another and tap
   * Download there, at which point document.referrer is our own host. */
  function visitSource() {
    if (cameFromGoogleAd()) return AD_CT;
    var utm = qparam('utm_source');
    if (utm) {
      var t = AI_UTM.test(utm) ? 'web-ai' : 'web-' + slug(utm);
      remember(t);
      return t;
    }
    var host = referrerHost();
    var ref = referrerToken(host);
    if (ref) {
      remember(ref);
      return ref;
    }
    if (host && SEARCH_HOST.test(host)) {
      remember(SEARCH);
      return SEARCH;
    }
    return recall();   // earlier this session, or null
  }

  // The ct a link should carry, given the token the page author wrote.
  function tokenFor(authored, src) {
    if (!src) return authored;
    if (src === SEARCH) return authored.replace(/^web-/, 'seo-');
    return src;
  }

  /* A Mac visitor (Hub 11/29, website conversion audit): links that name no platform open the
   * iPhone listing, so on a Mac point them at the Mac App Store instead (platform=mac, mt=12). Read
   * from the browser here only; nothing is stored or sent. iPads report "Macintosh" too, but have
   * touch points, so maxTouchPoints < 2 leaves them out (checked 11/29: the generic link with
   * platform=mac&mt=12 renders the Mac listing). Links that already say platform=iphone stay. */
  function onMac() {
    try {
      return /Macintosh/.test(navigator.userAgent || '') && (navigator.maxTouchPoints || 0) < 2;
    } catch (e) { return false; }
  }

  function retagAppStoreLinks() {
    var links = document.querySelectorAll('a[href*="apps.apple.com"]');
    if (!links.length) return;
    var src = visitSource();
    var mac = onMac();
    for (var i = 0; i < links.length; i++) {
      var a = links[i];
      try {
        var u = new URL(a.href);
        var changed = false;
        var authored = u.searchParams.get('ct');
        if (authored) {
          var next = tokenFor(authored, src);
          if (next && next !== authored) { u.searchParams.set('ct', next); changed = true; }
        }
        if (mac && !u.searchParams.get('platform')) {
          u.searchParams.set('platform', 'mac');
          u.searchParams.set('mt', '12');
          if (a.classList.contains('nav-cta') || a.classList.contains('nav-cta-sm')) {
            a.setAttribute('aria-label', 'Download on the Mac App Store');
          }
          changed = true;
        }
        if (changed) a.href = u.toString();        // pt is never touched
      } catch (e) { /* leave the link exactly as authored */ }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', retagAppStoreLinks);
  } else {
    retagAppStoreLinks();
  }
})();
