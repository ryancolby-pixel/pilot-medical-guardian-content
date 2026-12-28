/* App Store tap counter (Ryan 12/28). Counts a tap on an App Store link so I can see which pages send people to the
 * App Store. It sends two things and nothing else: the page's path (/faa-medical-duration.html) and which store the link
 * opens ("ios" for iPhone and iPad, "mac"). Never sent: what is typed on the page, anything after a ? or a # in the
 * address (a lookup keeps its search there), a cookie, an ID, or where the visitor came from.
 *
 * It goes to our own counter, pmg-taps.pages.dev (source: taps-counter/ in the private docs repo), which stores the page,
 * the store and the time. No cookie is set or sent (credentials: 'omit'). The link opens normally whether or not this
 * works: nothing here waits, and nothing here changes a link. privacy.html says this in one line; if this file starts to
 * send anything else, that line changes first.
 *
 * Not counted: Safari's own app banner at the top of the page (it is not part of the page), the QR codes, and the
 * medication pages' Add button, which opens the app itself.
 */
(function () {
  'use strict';
  var COUNTER = 'https://pmg-taps.pages.dev/t';
  if (!/^(www\.)?pilotmedicalguardian\.com$/.test(location.hostname)) return;   // previews and test copies count nothing

  function tap(e) {
    if (!e.isTrusted || (e.type === 'auxclick' && e.button !== 1)) return;      // real taps, and middle clicks
    var a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
    if (!a || a.hostname !== 'apps.apple.com') return;
    var body = 'p=' + encodeURIComponent(location.pathname) + '&s=' + (/[?&](platform=mac|mt=12)(&|$)/.test(a.search) ? 'mac' : 'ios');
    try {
      fetch(COUNTER, { method: 'POST', body: body, mode: 'no-cors', credentials: 'omit', referrerPolicy: 'strict-origin', keepalive: true }).catch(function () {});
    } catch (err) {}
  }
  document.addEventListener('click', tap, true);
  document.addEventListener('auxclick', tap, true);
})();
