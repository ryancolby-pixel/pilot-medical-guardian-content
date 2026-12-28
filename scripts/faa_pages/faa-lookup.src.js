/* faa-lookup.js: one small shared script for the free FAA lookups.
   - [data-lookup]  global lookup (medications, FAA conditions, examiner towns);
                    loads /faa-lookup-index.json on first focus only.
   - [data-filter]  the same bar in list mode: filters the list below it.
   - table.ame-t    examiner table: text filter, toggles, sortable columns.
   - [data-copy]    copy-to-clipboard buttons.
   - [data-near]    near-me examiner finder (AME index and state pages): loads the examiner file on a tap of
                    "Use my location" or a typed ZIP, and the ZIP file only for a ZIP. The position never
                    leaves this script.
   - Everyday words (12/22): when the names match nothing, the lookup and the lists try the app's own word list,
                    /v1/search_synonyms.json ("PTSD", "heart attack"), so the site and the app find the same FAA pages.
   No framework, no storage, no network except the index file, the word list and those two data files.
   Nothing typed goes into a URL. */
(function () {
  'use strict';
  function norm(s) { return (s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, ' ').trim(); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  var hashQ = location.hash.indexOf('#q=') === 0 ? decodeURIComponent(location.hash.slice(3)) : (new URLSearchParams(location.search).get('q') || '');
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- everyday words ----------
     The app's alias file: {entries: [{aliases, expandsTo}]}. Used only when a search finds no name, so no search that
     works today changes. A search counts when it is the whole alias; near(q) also takes the start of one (3 letters
     up), so the answer does not blink away while a pilot types. Expansions match from the start of a word ("tia" is
     not in "dementia"), and short ones match whole words only ("tia" is not Tiazac). NOWORD: expansions that point at
     the app's own regulation and question records; in this index of names they would open the wrong FAA pages ("class 2"
     found "secondary"). If the file does not load, everything works as before. */
  var SYN = null, SP = null, NOWORD = /^(first|second|third|authorization|special issuance|vascular)$/;
  function words() {
    if (!SP) {
      SP = fetch('/v1/search_synonyms.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
        var m = Object.create(null);
        d.entries.forEach(function (x) {
          var t = x.expandsTo.map(norm).filter(function (w) { return w && !NOWORD.test(w); });
          if (t.length) x.aliases.forEach(function (a) { a = norm(a); if (a) m[a] = (m[a] || []).concat(t); });
        });
        SYN = m;
      });
      SP.catch(function () { SYN = Object.create(null); });
    }
    return SP;
  }
  function near(q) {
    var out = [];
    if (SYN && q.length > 2) for (var a in SYN) if (a.indexOf(q) === 0) out = out.concat(SYN[a]);
    return out;
  }
  function hit(k, terms) { return terms.some(function (t) { return (' ' + k + ' ').indexOf(' ' + t + (t.length < 5 ? ' ' : '')) > -1; }); }
  function findWords(arr, terms, n) {
    return arr.filter(function (x) { return hit(x.k, terms); }).map(function (x) {
      return [terms.some(function (t) { return x.k.indexOf(t) === 0; }) ? 0 : 1, x];
    }).sort(function (a, b) { return a[0] - b[0] || a[1][0].length - b[1][0].length || (a[1][0] < b[1][0] ? -1 : 1); })
      .slice(0, n).map(function (x) { return x[1]; });
  }

  /* ---------- global lookup ---------- */
  var IDX = null, P = null;
  function load(src) {
    if (!P) {
      P = fetch(src).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
        ['m', 'c', 't'].forEach(function (g) { d[g].forEach(function (x) { x.k = norm(x[0] + ' ' + x[1]); }); });
        IDX = d; return d;
      });
      P.catch(function () { P = null; });
    }
    return P;
  }
  function rank(k, q, parts) {
    for (var i = 0; i < parts.length; i++) if (k.indexOf(parts[i]) < 0) return -1;
    if (k.indexOf(q) === 0) return 0;
    if ((' ' + k).indexOf(' ' + parts[0]) > -1) return 1;
    return 2;
  }
  function find(arr, q, n) {
    var parts = q.split(' '), out = [];
    for (var i = 0; i < arr.length; i++) { var r = rank(arr[i].k, q, parts); if (r >= 0) out.push([r, arr[i]]); }
    out.sort(function (a, b) { return a[0] - b[0] || a[1][0].length - b[1][0].length || (a[1][0] < b[1][0] ? -1 : 1); });
    return out.slice(0, n).map(function (x) { return x[1]; });
  }
  function opt(id, href, main, sub, ext) {
    return '<a role="option" id="lk-o' + id + '" href="' + esc(href) + '" tabindex="-1"' + (ext ? ' rel="noopener"' : '') + '>' +
      '<span class="lk-m">' + esc(main) + '</span><span class="lk-s">' + esc(sub) + '</span>' +
      (ext ? '<span class="lk-x" aria-label="opens faa.gov">faa.gov</span>' : '') + '</a>';
  }
  function Lookup(root) {
    var inp = root.querySelector('input'), pop = root.querySelector('.lk-pop'), st = root.querySelector('.lk-status');
    var src = root.getAttribute('data-lookup'), opts = [], act = -1, last = null;
    function open(b) { pop.hidden = !b; inp.setAttribute('aria-expanded', b ? 'true' : 'false'); root.classList.toggle('is-open', b); }
    function setAct(i) {
      if (act > -1 && opts[act]) opts[act].classList.remove('is-active');
      act = i;
      if (i > -1 && opts[i]) { opts[i].classList.add('is-active'); inp.setAttribute('aria-activedescendant', opts[i].id); opts[i].scrollIntoView({ block: 'nearest', behavior: reduce ? 'auto' : 'smooth' }); }
      else inp.removeAttribute('aria-activedescendant');
    }
    function render() {
      var q = norm(inp.value);
      if (q === last && IDX) return;
      if (!q) { last = q; open(false); pop.innerHTML = ''; opts = []; act = -1; st.textContent = ''; return; }
      if (!IDX) {
        pop.innerHTML = '<div class="lk-msg is-loading"><span class="lk-spin" aria-hidden="true"></span>Loading the lookup</div>';
        open(true);
        load(src).then(function () { last = null; render(); }, function () {
          pop.innerHTML = '<div class="lk-msg">The lookup did not load. Check your connection and try again.</div>';
        });
        return;
      }
      last = q;
      var fm = find(IDX.m, q, 6), fc = find(IDX.c, q, 5), ft = find(IDX.t, q, 5);
      if (!fm.length && !fc.length) {
        if (!SYN) words().then(function () { last = null; render(); }, function () {});
        var w = SYN ? SYN[q] || (ft.length ? [] : near(q)) : [];
        if (w.length) { fm = findWords(IDX.m, w, 6); fc = findWords(IDX.c, w, 5); }
      }
      /* FAA conditions: x[3], when there, is the page on this site that copies that FAA document word for word
         (ADHD); it opens here, with no faa.gov tag. Otherwise x[2] is the faa.gov page. */
      var G = [
        ['Medications', fm, function (x, n) { return opt(n, '/faa-medications/' + x[2] + '.html', cap(x[0]), x[1], false); }],
        ['FAA conditions', fc, function (x, n) { return x[3] ? opt(n, x[3], x[0], x[1], false) : opt(n, x[2].indexOf('http') === 0 ? x[2] : 'https://www.faa.gov/' + x[2], x[0], x[1], true); }],
        ['Examiners by town', ft, function (x, n) { return opt(n, '/aviation-medical-examiners/' + x[2] + '.html#q=' + encodeURIComponent(x[0]), x[0] + ', ' + x[1], x[3] + (x[3] === 1 ? ' examiner' : ' examiners'), false); }]
      ];
      var h = '', n = 0;
      G.forEach(function (g, gi) {
        if (!g[1].length) return;
        h += '<div role="group" aria-labelledby="lk-g' + gi + '"><div class="lk-gh" id="lk-g' + gi + '" role="presentation">' + g[0] + '</div>';
        g[1].forEach(function (x) { h += g[2](x, n++); });
        h += '</div>';
      });
      if (!n) h = '<div class="lk-msg"><b>No match for “' + esc(inp.value.trim()) + '”.</b> Try the generic name, one word from a condition, or a nearby town.</div>';
      pop.innerHTML = h;
      opts = [].slice.call(pop.querySelectorAll('[role=option]'));
      act = -1; open(true);
      st.textContent = n ? n + (n === 1 ? ' result' : ' results') : 'No results';
    }
    inp.addEventListener('focus', function () { load(src).catch(function () {}); if (inp.value) render(); }, { passive: true });
    inp.addEventListener('input', render);
    inp.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (pop.hidden) render();
        if (!opts.length) return;
        e.preventDefault();
        var d = e.key === 'ArrowDown' ? 1 : -1;
        setAct(act < 0 ? (d > 0 ? 0 : opts.length - 1) : (act + d + opts.length) % opts.length);
      } else if (e.key === 'Enter') {
        e.preventDefault(); go();
      } else if (e.key === 'Escape') {
        if (!pop.hidden) { open(false); setAct(-1); } else { inp.value = ''; render(); }
      }
    });
    /* Enter, or any submit of the form: open the highlighted (or first) result. Otherwise stay on this page
       and show the popup again (loading, results, or the no-match line). The form never submits and the
       input has no name, so what a pilot types never goes into a URL, even with JavaScript off. */
    function go() {
      var t = IDX && !pop.hidden && opts[act > -1 ? act : 0];
      if (t) location.href = t.href;
      else { last = null; render(); }
    }
    root.addEventListener('submit', function (e) { e.preventDefault(); go(); });
    pop.addEventListener('mousedown', function (e) { e.preventDefault(); });
    inp.addEventListener('blur', function () { setTimeout(function () { open(false); setAct(-1); }, 120); });
  }
  /* "/" focuses the first visible search field on the page, unless typing in a field already. */
  document.addEventListener('keydown', function (e) {
    if (e.key !== '/' || e.metaKey || e.ctrlKey || e.altKey) return;
    var t = e.target, tag = t && t.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (t && t.isContentEditable)) return;
    var fs = document.querySelectorAll('.lk input, #aq'), f = null;
    for (var i = 0; i < fs.length && !f; i++) if (fs[i].offsetParent !== null) f = fs[i];
    if (f) { e.preventDefault(); f.focus(); }
  });

  /* ---------- list filter (same bar, list mode) ---------- */
  function Filter(root) {
    var inp = root.querySelector('input'), box = document.getElementById(root.getAttribute('data-filter'));
    var rows = [].slice.call(box.querySelectorAll('[data-k]')), groups = [].slice.call(box.querySelectorAll('[data-group]'));
    var cnt = root.querySelector('.lk-count'), none = document.getElementById(root.getAttribute('data-empty'));
    var az = document.querySelector('.az'), total = rows.length, unit = cnt.getAttribute('data-unit');
    rows.forEach(function (r) { r._k = norm(r.getAttribute('data-k')); });
    function first() { return box.querySelector('[data-k]:not([hidden]) a'); }
    function run() {
      var q = norm(inp.value), parts = q ? q.split(' ') : [], n = 0;
      rows.forEach(function (r) { var ok = parts.every(function (p) { return r._k.indexOf(p) > -1; }); r.hidden = !ok; if (ok) n++; });
      if (q && !n) {
        if (!SYN) words().then(run, function () {});
        var w = SYN ? SYN[q] || near(q) : [];
        if (w.length) rows.forEach(function (r) { r.hidden = !hit(r._k, w); if (!r.hidden) n++; });
      }
      groups.forEach(function (g) { g.hidden = !g.querySelector('[data-k]:not([hidden])'); });
      cnt.textContent = q ? n + ' of ' + total.toLocaleString() + ' ' + unit : total.toLocaleString() + ' ' + unit;
      if (none) { none.hidden = n > 0; var w = none.querySelector('[data-q]'); if (w) w.textContent = inp.value.trim(); }
      if (az) az.hidden = !!q;
    }
    /* data-enter="stay" (MedGuide table): a row has no link or several, so the first link can be another drug's page.
       There Enter (Done on a phone keyboard) only closes the keyboard; the list is already filtered. */
    var stay = root.getAttribute('data-enter') === 'stay';
    inp.addEventListener('input', run);
    inp.addEventListener('keydown', function (e) {
      var f = first();
      if (e.key === 'Enter' && stay) { e.preventDefault(); inp.blur(); }
      else if (e.key === 'Enter' && f && inp.value) { e.preventDefault(); location.href = f.href; }
      else if (e.key === 'ArrowDown' && f) { e.preventDefault(); f.focus(); }
      else if (e.key === 'Escape') { inp.value = ''; run(); }
    });
    box.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      var links = [].slice.call(box.querySelectorAll('[data-k]:not([hidden]) a')), i = links.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      if (e.key === 'ArrowUp' && i === 0) { inp.focus(); return; }
      var t = links[i + (e.key === 'ArrowDown' ? 1 : -1)]; if (t) t.focus();
    });
    if (hashQ) { inp.value = hashQ; run(); }
  }

  /* ---------- examiner table ---------- */
  function Table(t) {
    var q = document.getElementById('aq'), boxes = [].slice.call(document.querySelectorAll('.ame-tools input[type=checkbox]'));
    var rows = [].slice.call(t.tBodies[0].rows), cnt = document.getElementById('acount'), none = document.getElementById('anone');
    /* examiners, not listings: one examiner with two offices is two rows with one data-p */
    function people(list) { var s = {}; list.forEach(function (r) { s[r.getAttribute('data-p') || r.getAttribute('data-n')] = 1; }); return Object.keys(s).length; }
    var total = people(rows);
    rows.forEach(function (r) { r._k = norm(r.getAttribute('data-k')); });
    function run() {
      var v = norm(q.value), parts = v ? v.split(' ') : [], need = boxes.filter(function (b) { return b.checked; }).map(function (b) { return b.value; }), shown = [], n;
      rows.forEach(function (r) {
        var ok = parts.every(function (p) { return r._k.indexOf(p) > -1; }) && need.every(function (f) { return r.hasAttribute('data-' + f); });
        r.hidden = !ok; if (ok) shown.push(r);
      });
      n = people(shown);
      cnt.textContent = (n === total ? '' : n + ' of ') + total + (total === 1 ? ' examiner' : ' examiners');
      none.hidden = n > 0; t.hidden = n === 0;
    }
    q.addEventListener('input', run);
    q.addEventListener('keydown', function (e) { if (e.key === 'Escape') { q.value = ''; run(); } });
    boxes.forEach(function (b) { b.addEventListener('change', run); });
    /* a town link under the H1 points at a row, which a filter may be hiding: show every row first */
    document.addEventListener('click', function (e) {
      if (!e.target.closest || !e.target.closest('a[href^="#town-"]')) return;
      q.value = ''; boxes.forEach(function (b) { b.checked = false; }); run();
    });
    var ths = [].slice.call(t.tHead.rows[0].cells);
    ths.forEach(function (th) {
      var b = th.querySelector('button'); if (!b) return;
      b.addEventListener('click', function () {
        var key = b.getAttribute('data-sort'), dir = th.getAttribute('aria-sort') === 'ascending' ? -1 : 1;
        ths.forEach(function (o) { if (o.querySelector('button')) o.setAttribute('aria-sort', 'none'); });
        th.setAttribute('aria-sort', dir > 0 ? 'ascending' : 'descending');
        rows.sort(function (a, c) {
          var x = a.getAttribute('data-' + key), y = c.getAttribute('data-' + key);
          return (x < y ? -1 : x > y ? 1 : (a.getAttribute('data-n') < c.getAttribute('data-n') ? -1 : 1)) * dir;
        });
        rows.forEach(function (r) { t.tBodies[0].appendChild(r); });
      });
    });
    if (hashQ) { q.value = hashQ; run(); }
  }

  /* ---------- near me (AME index and every state page) ----------
     The browser asks for the position only after a tap on the button; a ZIP is used only as typed. Either one is
     kept in this closure and used only to work out straight-line miles here: never sent, never stored, never put
     in the URL. The requests are the two data files themselves, whole and the same for every visitor:
     the examiner file (name, clinic, town, state, phone, Class I, HIMS, lat, lon rounded to 2 decimals or null)
     and, only when a ZIP is typed, the Census ZIP points (deltas of ZIP, lat x100, lon x100).
     Layout shift: the results area is reserved in the tap or keystroke that starts a search (inside the input
     window), and a reservation the results do not fill is let go only at the visitor's next tap or key. */
  function Near(root) {
    var btn = root.querySelector('.nr-go'), zin = root.querySelector('.nr-zip input'), zgo = root.querySelector('.nr-zgo'),
      st = root.querySelector('.nr-status'), out = root.querySelector('.nr-out'), res = root.querySelector('.nr-res'),
      list = root.querySelector('.nr-list'), miss = root.querySelector('.nr-miss'), app = root.querySelector('.nr-app'),
      boxes = [].slice.call(root.querySelectorAll('.nr-tg input')), F = { c1: 5, h: 6 }, MAX = 25, RANGE = 500,
      rows = null, slug = null, zips = null, D = null, Z = null, pos = null, from = '', seq = 0, locating = false,
      held = false, t0 = 0, DOT = ' · ', EV = ['click', 'keydown', 'input'];
    function say(t) { st.textContent = t; }
    function get(u) { return fetch(u, { credentials: 'omit' }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); }
    function examiners() {
      if (!D) { D = get(root.getAttribute('data-near')).then(function (d) { rows = d.r; slug = d.s; }); D.catch(function () { D = null; }); }
      return D;
    }
    function zipTable() {
      if (!Z) {
        Z = get(root.getAttribute('data-zip')).then(function (d) {
          var z = d.z, m = {}, a = 0, b = 0, c = 0;
          for (var i = 0; i + 2 < z.length; i += 3) { a += z[i]; b += z[i + 1]; c += z[i + 2]; m[('0000' + a).slice(-5)] = [b / 100, c / 100]; }
          zips = m;
        });
        Z.catch(function () { Z = null; });
      }
      return Z;
    }
    function hold() {
      release();
      out.hidden = false; t0 = Date.now();
      out.style.minHeight = Math.max(0, Math.round(innerHeight - out.getBoundingClientRect().top)) + 'px';
      out.classList.add('nr-wait'); held = true;
    }
    function release() {
      EV.forEach(function (ev) { document.removeEventListener(ev, release, true); });
      if (!held) return;
      held = false; out.style.minHeight = '';
      if (res.hidden) out.hidden = true;
    }
    function settle() {
      out.classList.remove('nr-wait');
      if (!held) return;
      var top = out.getBoundingClientRect().top, need = parseFloat(out.style.minHeight) || 0, h = 0;
      if (!res.hidden) h = res.getBoundingClientRect().bottom - top;
      if (h >= need || Date.now() - t0 < 400) release();
      else EV.forEach(function (ev) { document.addEventListener(ev, release, true); });
    }
    function clear() { pos = null; res.hidden = true; list.innerHTML = ''; }
    function rad(d) { return d * Math.PI / 180; }
    function miles(p, r) {
      var x = Math.sin(rad(r[7] - p[0]) / 2), y = Math.sin(rad(r[8] - p[1]) / 2);
      return 7917.6 * Math.asin(Math.min(1, Math.sqrt(x * x + Math.cos(rad(p[0])) * Math.cos(rad(r[7])) * y * y)));
    }
    function tel(p) { var d = p.replace(/[^0-9]/g, ''); return d.length === 10 ? '+1' + d : (d ? '+' + d : ''); }
    function town(r) { return '<a href="/aviation-medical-examiners/' + esc(slug[r[3]]) + '.html#q=' + encodeURIComponent(r[2]) + '">' + esc(r[2]) + ', ' + esc(r[3]) + '</a>'; }
    function item(h) {
      var r = h[1], m = Math.round(h[0]), k = [r[5] ? 'Class I' : '', r[6] ? 'HIMS' : ''].filter(Boolean);
      var d = m < 1 ? 'Under 1&nbsp;mi' : m + '&nbsp;mi', ds = m < 1 ? 'Under 1 mile' : m + (m === 1 ? ' mile' : ' miles');
      return '<li><span class="nr-d num"><span aria-hidden="true">' + d + '</span><span class="sr">' + ds + '</span></span>' +
        '<div class="nr-b"><span class="a-nm">' + esc(r[0]) + '</span>' + (r[1] ? '<span class="a-c">' + esc(r[1]) + '</span>' : '') +
        '<span class="nr-t">' + town(r) + (k.length ? '<span class="nr-k">' + DOT + k.join(DOT) + '</span>' : '') + '</span></div>' +
        (r[4] ? '<a class="nr-p num" href="tel:' + tel(r[4]) + '">' + esc(r[4]) + '</a>' : '') + '</li>';
    }
    function render() {
      var on = boxes.filter(function (b) { return b.checked; }), hits = [], seen = {}, gone = [],
        need = on.map(function (b) { return F[b.value]; }), only = on.map(function (b) { return b.parentNode.textContent.trim(); });
      function fits(r) { return need.every(function (i) { return r[i]; }); }
      rows.forEach(function (r) {
        if (r[7] === null || !fits(r)) return;
        var m = miles(pos, r); if (m <= RANGE) hits.push([m, r]);
      });
      hits.sort(function (a, b) { return a[0] - b[0] || (a[1][0] < b[1][0] ? -1 : 1); });
      hits = hits.slice(0, MAX);
      hits.forEach(function (h) { seen[h[1][3]] = 1; });
      rows.forEach(function (r) {
        var k = r[2] + '|' + r[3];
        if (r[7] === null && seen[r[3]] && fits(r) && !seen[k]) { seen[k] = 1; gone.push(town(r)); }
      });
      var n = hits.length, w = n === 1 ? ' examiner listing' : ' examiner listings';
      list.innerHTML = hits.map(item).join('');
      list.hidden = !n; app.hidden = !n; res.hidden = false;
      miss.innerHTML = gone.length ? 'I could not place these listings on a map, so they are not in this list: ' + gone.join(', ') + '.' : '';
      miss.hidden = !gone.length;
      if (!n) say(need.length ? 'No examiner with these filters is listed within ' + RANGE + ' miles of ' + from + '. Clear a filter to see more.'
        : 'No examiner is listed within ' + RANGE + ' miles of ' + from + '.');
      else say((n === MAX ? 'The ' + n + w + ' nearest to ' + from : 'The ' + n + w + ' within ' + RANGE + ' miles of ' + from) +
        ', closest first. Miles are straight-line distance' + (from === 'you' ? '.' : ' from the middle of the ZIP code.') +
        (only.length ? ' Showing only ' + only.join(', ') + '.' : ''));
    }
    function located() { locating = false; btn.removeAttribute('aria-disabled'); }
    btn.addEventListener('click', function () {
      if (locating) return;
      if (!navigator.geolocation) { say('This browser cannot share your location. Type a ZIP code instead.'); return; }
      var n = ++seq; locating = true; btn.setAttribute('aria-disabled', 'true');
      hold(); say('Finding your location…');
      var L = examiners();
      navigator.geolocation.getCurrentPosition(function (p) {
        var here = [p.coords.latitude, p.coords.longitude];
        L.then(function () { if (n === seq) { pos = here; from = 'you'; render(); } },
          function () { if (n === seq) { clear(); say('The examiner list did not load. Check your connection and try again.'); } })
          .then(function () { located(); if (n === seq) settle(); });
      }, function (e) {
        located();
        if (n !== seq) return;
        clear();
        say(e && e.code === 1 ? 'Your browser did not share your location. Type a ZIP code instead, or allow location for this site in your browser settings.'
          : e && e.code === 3 ? 'Finding your location took too long. Try again, or type a ZIP code.'
          : 'Your device could not find your location right now. Try again, or type a ZIP code.');
        settle();
      }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 });
    });
    function zipGo() {
      var z = zin.value.replace(/[^0-9]/g, '');
      if (z.length !== 5) { say('Type a 5-digit ZIP code.'); return; }
      var n = ++seq;
      hold(); say('Finding ZIP code ' + z + '…');
      Promise.all([zipTable(), examiners()]).then(function () {
        if (n !== seq) return;
        if (!zips[z]) { clear(); say('I could not find ZIP code ' + z + '. Try the ZIP code of a nearby town.'); return; }
        pos = zips[z]; from = 'ZIP code ' + z; render();
      }, function () { if (n === seq) { clear(); say('The examiner list did not load. Check your connection and try again.'); } })
        .then(function () { if (n === seq) settle(); });
    }
    zin.addEventListener('input', function () {
      var z = zin.value.replace(/[^0-9]/g, '');
      if (z !== zin.value) zin.value = z;
      if (z.length === 5) zipGo();
    });
    zin.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); zipGo(); } });
    zgo.addEventListener('click', zipGo);
    boxes.forEach(function (b) { b.addEventListener('change', function () { if (pos && rows) render(); }); });
  }

  /* ---------- copy buttons ---------- */
  function Copy(b) {
    b.addEventListener('click', function () {
      var txt = b.getAttribute('data-copy'), lab = b.querySelector('.cp-l');
      function done() { b.classList.add('is-done'); lab.textContent = 'Copied'; setTimeout(function () { b.classList.remove('is-done'); lab.textContent = 'Copy'; }, 1600); }
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(txt).then(done, function () {});
      else { var r = document.createRange(), s = getSelection(), el = b.parentNode.querySelector('.mx-name'); r.selectNodeContents(el); s.removeAllRanges(); s.addRange(r); try { document.execCommand('copy'); done(); } catch (e) {} }
    });
  }

  [].forEach.call(document.querySelectorAll('[data-lookup]'), Lookup);
  [].forEach.call(document.querySelectorAll('[data-filter]'), Filter);
  [].forEach.call(document.querySelectorAll('table.ame-t'), Table);
  [].forEach.call(document.querySelectorAll('[data-copy]'), Copy);
  [].forEach.call(document.querySelectorAll('[data-near]'), Near);
})();

/* Sticky A to Z bar on phones: sit exactly under the sticky lookup band, whatever its real height.
   The same value clears the band when the skip link jumps to <main>. */
(function () {
  var band = document.querySelector(".tool-band");
  if (!band) return;
  function place() {
    var top = (parseFloat(getComputedStyle(band).top) || 0) + band.offsetHeight;
    document.documentElement.style.setProperty("--v-az-top", top + "px");
  }
  place();
  window.addEventListener("resize", place);
})();
