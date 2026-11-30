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
 *
 * GOOGLE'S PART ONLY (11/30). The App Store link tagging that used to live here (the ct token from
 * a Google ad, utm_source, Aero Crew News, AI assistants or a search referrer, and the Mac listing)
 * moved to /retag.js, which makes no network calls. /retag.js loads on every page with an App Store
 * link, with or without this file. This file loads only on the pages that still load the Google tag,
 * right before /retag.js. Do not copy token rules back here.
 */
(function () {
  'use strict';

  var SEND_TO = 'AW-18408761824/jdRECKrRhuocEODT_clE';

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
