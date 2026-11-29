/* Google Ads conversion: outbound click on an App Store link.
 *
 * WHY THIS EXISTS
 * A website tag cannot see App Store installs. Apple passes nothing back to Google. The only
 * thing this site can measure is the moment a visitor leaves for the App Store, so that click
 * is the conversion. Treat it as "reached the store", never as "installed".
 *
 * THE ONLY THING TO EDIT IS SEND_TO, one line below.
 * Google Ads -> Goals -> Conversions -> Summary -> New conversion action -> Website,
 * then open the action -> Tag setup -> Use Google tag -> "Event snippet". The value you want
 * is the send_to string, which looks like 'AW-18408761824/AbC-D_efGhIjKlMnOp'. Keep the AW- part.
 *
 * Until SEND_TO is filled in, this file does nothing at all: links behave exactly as if it
 * were not here, and a click logs one console warning so a test click tells you it is unset.
 *
 * SAFETY: navigation must never depend on Google. Since 11/29 the click handler never touches
 * navigation at all: it fires the conversion as a beacon and the link opens normally.
 */
(function () {
  'use strict';

  var SEND_TO = 'AW-18408761824/jdRECKrRhuocEODT_clE';

  /* ------------------------------------------------------------------ *
   * Tell App Store Connect that this visitor came from a Google ad.
   *
   * Every App Store link on the site carries a per-page ct token, like
   * ct=web-home or ct=seo-duration, which is how ASC Campaigns groups
   * downloads. A visitor arriving from a Google ad lands on one of those
   * same pages, so without this their download is filed under the page
   * token and is indistinguishable from organic website traffic.
   *
   * Google appends gclid to an ad click (gbraid/wbraid on some iOS
   * traffic). If one is present, or was present earlier this session,
   * rewrite the ct on outbound App Store links so ASC files the download
   * separately. pt is never touched: without it ASC collects nothing.
   * ------------------------------------------------------------------ */
  var AD_CT = 'google-ads';
  var AD_FLAG = 'pmg_from_google_ad';
  var SRC_FLAG = 'pmg_src_ct';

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
  var REFERRER_CT = [
    [/(^|\.)aerocrewnews\.com$/i, 'web-acn'],
    [AI_HOST, 'web-ai']
  ];

  function referrerToken() {
    try {
      if (!document.referrer) return null;
      var h = new URL(document.referrer).hostname;
      if (h === window.location.hostname) return null;   // internal navigation
      for (var i = 0; i < REFERRER_CT.length; i++) {
        if (REFERRER_CT[i][0].test(h)) return REFERRER_CT[i][1];
      }
    } catch (e) {}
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

  function arrivedFromSearch() {
    try {
      if (!document.referrer) return false;
      var r = new URL(document.referrer);
      if (r.hostname === window.location.hostname) return false;   // internal navigation
      return SEARCH_HOST.test(r.hostname);
    } catch (e) { return false; }
  }

  function remember(v) { try { sessionStorage.setItem(SRC_FLAG, v); } catch (e) {} }
  function recall() { try { return sessionStorage.getItem(SRC_FLAG); } catch (e) { return null; } }

  /* Decide what this visitor's ct should be, given the token the page author wrote.
   *
   * Precedence, highest first:
   *   1. Google ad (gclid/gbraid/wbraid)  -> 'google-ads'
   *   2. utm_source on the landing URL    -> 'web-<source>'   e.g. web-linkedin (AI tools -> 'web-ai')
   *   3. A mapped referring site          -> its token       'web-acn', 'web-ai'
   *   4. Arrived from an organic search   -> flip 'web-' to 'seo-'
   *   5. Anything else                    -> the authored token, untouched
   *
   * Case 3 is the point of this: pages the SEO cluster targets are already authored 'seo-*',
   * so they are correct either way. The homepage is authored 'web-home', and a search visitor
   * landing there was previously indistinguishable from a bookmark or a direct visit.
   *
   * The decision is remembered for the session, because a visitor may land on one page, browse
   * to another, and click there - at which point document.referrer is our own host.
   */
  function retagToken(authored) {
    if (cameFromGoogleAd()) return AD_CT;

    var remembered = recall();
    var utm = qparam('utm_source');

    if (utm) {
      var t = AI_UTM.test(utm) ? 'web-ai' : 'web-' + slug(utm);
      remember(t);
      return t;
    }
    var ref = referrerToken();
    if (ref) {
      remember(ref);
      return ref;
    }
    if (arrivedFromSearch()) {
      remember('search');
      return authored.replace(/^web-/, 'seo-');
    }
    if (remembered === 'search') return authored.replace(/^web-/, 'seo-');
    if (remembered) return remembered;
    return authored;
  }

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
    var mac = onMac();
    for (var i = 0; i < links.length; i++) {
      var a = links[i];
      try {
        var u = new URL(a.href);
        var changed = false;
        var authored = u.searchParams.get('ct');
        if (authored) {
          var next = retagToken(authored);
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

  function appStoreLink(node) {
    var a = node && node.closest ? node.closest('a') : null;
    if (!a || !a.href) return null;
    return a.hostname === 'apps.apple.com' ? a : null;
  }

  document.addEventListener('click', function (e) {
    var a = appStoreLink(e.target);
    if (!a) return;
    if (e.defaultPrevented) return;
    if (typeof window.gtag !== 'function') return;   // tag blocked or still loading: leave the link alone

    if (!SEND_TO) {
      if (window.console && console.warn) {
        console.warn('[pmg] App Store click not counted: SEND_TO is empty in /ads-conversion.js');
      }
      return;
    }

    // Count the tap WITHOUT holding it (Hub 11/29, website conversion audit). The old code stopped the
    // link, waited for Google's callback or 900 ms, then navigated by script: every App Store tap was
    // delayed, and a slow phone could lose it. A beacon is sent even as the page unloads, so the link
    // simply opens. New-tab clicks are counted the same way.
    try { window.gtag('event', 'conversion', { send_to: SEND_TO, transport_type: 'beacon' }); } catch (err) {}
  }, true);
})();
