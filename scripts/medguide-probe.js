/* medguide-probe.js, the browser half of the MedGuide row check (2026-12-13). Use, method and traps: THE PROBE in
 * scripts/check-medguide-rows.py. Paste this WHOLE file, as it is, on a FRESH load of the FAA viewer
 * (https://explore.dot.gov/t/FAA/views/AAM_MedGuide/MedGuideMain?:embed=y&:toolbar=no). Never read that site any
 * other way. The function hashes its own text (codeHash): keep it ASCII, no backslashes, tabs or trailing spaces.
 */
function medguideProbe() {
  const VERSION = 'medguide-probe/2';
  if (window.__mgProbe && window.__mgProbe.version && !window.__mgProbe.done) return 'already running: poll with await window.__mgProbe.wait(25)';
  const P = window.__mgProbe = { version: VERSION, done: false, error: null, warnings: [], phase: 'starting', batches: 0, batchesTotal: 0, skipped: 0, nullCells: 0, rowsSoFar: 0 };
  const CH = (...c) => String.fromCharCode(...c);
  const NL = CH(10), BS = CH(92), WS = CH(32, 9, 10, 11, 12, 13);
  const K = ['drugs', 'cond', 'freq', 'wait', 'use', 'link', 'link2', 'body'];
  const DOTS = CH(183).repeat(16), TILDES = '~'.repeat(29);   // the FAA's divider lines (gen_faa_pages.py MG_DOTS, MG_TILDE)
  const BATCH = 20, PAGE = 75, FULL_MAX = 3, PAYLOAD_MAX = 40000;
  const BASE = '/vizql/t/FAA/w/AAM_MedGuide/v/MedGuideMain';
  const DRUG_FIELD = '[federated.0ss8zo31a9e8pr11g3q7e0bai3vw].[Drug Selector Set]', COND_TAIL = '[Condition Selector Set]';
  const VISUAL = '{"worksheet":"Medication Table","dashboard":"MedGuide Main"}';
  // Captions read (pane 0, pane 1), and every caption of 12/13: any other is a new FAA column, a warning.
  const PANE0 = { 'Drugs': 'drugs', 'Underlying Condition': 'cond', 'FAA Frequency Use Limits': 'freq', 'Wait Times': 'wait', 'Use': 'use', 'ATTR(BODY SYSTEM)': 'body' };
  const USED1 = new Set(['Link', 'Links', 'Link 2']);
  const KNOWN = new Set(['[system:visual].[tuple_id]', 'Wait Times', 'Drugs', 'True', 'False', 'Use', 'Underlying Condition',
    'FAA Frequency Use Limits', 'SUM(0)', 'ATTR(# of Meds)', 'ATTR(BODY SYSTEM)', 'ATTR(Tooltip - Med Cnt Label)',
    'ATTR(Tooltip - Drug Class Label)', 'Link Shape', 'Link 2', 'Link', 'Links']);
  // The fields captureDigest covers, in order (check-medguide-rows.py DIGEST_KEYS).
  const DIGEST = ['version', 'capturedAt', 'codeHash', 'userSelector', 'domainCount', 'conditionCount', 'useValues', 'useAll',
    'batches', 'skipped', 'nullCells', 'rowCount', 'tableHash', 'rowsDigest', 'warnings', 'error'];

  const warn = (m) => { m = String(m).slice(0, 160); if (P.warnings.length < 30 && !P.warnings.includes(m)) P.warnings.push(m); };
  const findKey = (o, key, out = []) => { if (o && typeof o === 'object') { for (const [k, v] of Object.entries(o)) { if (k === key) out.push(v); else findKey(v, key, out); } } return out; };
  const hex12 = async (s) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)))].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 12);
  const rowJSON = (r) => JSON.stringify(K.map((k) => (r[k] === undefined ? null : r[k])));
  const trimWs = (s) => { let a = 0, b = s.length; while (a < b && WS.includes(s[a])) a++; while (b > a && WS.includes(s[b - 1])) b--; return s.slice(a, b); };
  const firstLine = (d) => { const L = String(d == null ? '' : d).split(NL).map(trimWs).filter(Boolean); const n = L[0] === 'Generic:' ? (L[1] || '') : (L[0] || ''); return Array.from(n).slice(0, 60).join(''); };
  // Output is ASCII: other characters and the backslash become backslash-u escapes (keepCtl keeps newlines).
  const esc = (s, keepCtl) => { if (typeof s !== 'string') return s; let o = ''; for (let i = 0; i < s.length; i++) { const u = s.charCodeAt(i); o += ((u >= 32 || keepCtl) && u <= 126 && u !== 92) ? s[i] : BS + 'u' + u.toString(16).padStart(4, '0'); } return o; };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  let compact = [], byHash = new Map();

  P.wait = async (sec = 25) => {
    const end = Date.now() + Math.min(Number(sec) || 25, 30) * 1000;
    while (!P.done && Date.now() < end) await sleep(500);
    return { done: P.done, phase: P.phase, batches: P.batches, of: P.batchesTotal, rowsSoFar: P.rowsSoFar, error: P.error, warnings: P.warnings.length };
  };
  const fields = () => ({
    version: VERSION, capturedAt: P.capturedAt || null, codeHash: P.codeHash || null, userSelector: P.userSelector || null,
    domainCount: P.domainCount == null ? null : P.domainCount, conditionCount: P.conditionCount == null ? null : P.conditionCount,
    useValues: P.useValues || null, useAll: P.useAll == null ? null : P.useAll, batches: P.batches, skipped: P.skipped,
    nullCells: P.nullCells, rowCount: compact.length, tableHash: P.tableHash || null, rowsDigest: P.rowsDigest || null,
    warnings: P.warnings.slice(), error: P.error,
  });
  P.summary = () => {
    if (!P.done) return { done: false, phase: P.phase, note: 'still running: await window.__mgProbe.wait(25)' };
    return Object.assign(fields(), { captureDigest: P.captureDigest || null, pages: Math.ceil(compact.length / PAGE) });
  };
  // One string per row: "<12-hex row hash> <first drug name>".
  P.page = (i) => {
    i = Number(i) | 0;
    return { page: i, of: Math.ceil(compact.length / PAGE), rows: compact.slice(i * PAGE, (i + 1) * PAGE).map(([h, n]) => h + ' ' + esc(n, false)) };
  };
  // Full rows, at most 3 per call; the divider lines come back as [DOTS16] and [TILDE29].
  const tokens = (v) => (typeof v === 'string' ? esc(v.split(DOTS).join('[DOTS16]').split(TILDES).join('[TILDE29]'), true) : v);
  P.full = (list) => {
    list = (Array.isArray(list) ? list : [list]).map(String);
    if (list.length > FULL_MAX) return { error: 'at most ' + FULL_MAX + ' hashes per call' };
    return list.map((h) => {
      const r = byHash.get(h);
      if (!r) return { hash: h, row: null, note: 'not in this capture' };
      return { hash: h, row: Object.fromEntries(K.map((k) => [k, tokens(r[k])])) };
    });
  };

  (async () => {
    try {
      const e = performance.getEntriesByType('resource').map((r) => r.name).find((n) => n.includes('bootstrapSession'));
      const sid = e && e.split('/sessions/')[1];
      if (!sid) throw new Error('viewer not loaded yet (no bootstrapSession request): wait a few seconds and paste again');

      P.phase = 'bootstrap';
      const fd0 = new URLSearchParams({ worksheetPortSize: '{"w":1200,"h":800}', dashboardPortSize: '{"w":1200,"h":800}', clientDimension: '{"w":1200,"h":800}', renderMapsClientSide: 'true', isBrowserRendering: 'true', browserRenderingThreshold: '100', formatDataValueLocally: 'false', navType: 'Reload', navSrc: 'Top', devicePixelRatio: '1', clientRenderPixelLimit: '25000000', sheet_id: 'MedGuide Main', showParams: '{"checkpoint":false,"refresh":false,"refreshUnmodified":false}', filterTileSize: '200', locale: 'en_US', language: 'en', verboseMode: 'false', keychain_version: '1' });
      const r0 = await fetch(BASE + '/bootstrapSession/sessions/' + sid, { method: 'POST', body: fd0 });
      if (!r0.ok) throw new Error('bootstrap answered HTTP ' + r0.status);
      const bt = await r0.text();
      const semi = bt.indexOf(';'), n1 = parseInt(bt, 10);
      if (!(semi > 0) || !(n1 > 0)) throw new Error('bootstrap reply not in the expected length;json form');
      const first = JSON.parse(bt.slice(semi + 1, semi + 1 + n1));
      const rest = bt.slice(semi + 1 + n1);
      const second = JSON.parse(rest.slice(rest.indexOf(';') + 1));

      // Scope: User Selector must be Pilot, Use must be (All).
      const zones = (((((first || {}).worldUpdate || {}).applicationPresModel || {}).workbookPresModel || {}).dashboardPresModel || {}).zones;
      if (!zones || typeof zones !== 'object') throw new Error('bootstrap has no dashboard zones');
      const drugCounts = [], condCounts = [];
      let condField = null;
      for (const z of Object.values(zones)) {
        const h = z.presModelHolder || {};
        const q = h.quickFilterDisplay && h.quickFilterDisplay.quickFilter;
        if (q) {
          const cf = q.categoricalFilter || {};
          const dt = cf.domainTables || [];
          const name = ((z.zoneCommon || {}).name || '').trim();
          if (q.fn === DRUG_FIELD) drugCounts.push(dt.length);
          if (typeof q.fn === 'string' && q.fn.endsWith(COND_TAIL)) {
            if (condField && condField !== q.fn) warn('two Underlying Condition(s) lists name different fields');
            condField = condField || q.fn; condCounts.push(dt.length);
          }
          if (name === 'Use - Prep') P.useValues = dt.map((d) => d.label);
          if (name === 'Use') P.useAll = !!cf.allSelected;
        }
        if (h.parameterControl && (h.parameterControl.fieldCaption || '').trim() === 'User Selector') {
          try { const pj = JSON.parse(h.parameterControl.parameterCtrlJson); P.userSelector = (pj.value && pj.value.v) || pj.alias || null; } catch (err) { P.userSelector = null; }
        }
      }
      if (!drugCounts.length) throw new Error('no Drug(s) list (Drug Selector Set filter) in the bootstrap');
      if (!condCounts.length) throw new Error('no Underlying Condition(s) list (Condition Selector Set filter) in the bootstrap');
      if (new Set(drugCounts).size > 1) warn('the Drug(s) lists disagree on length: ' + drugCounts.join(', '));
      if (new Set(condCounts).size > 1) warn('the Underlying Condition(s) lists disagree on length: ' + condCounts.join(', '));
      P.domainCount = Math.max(...drugCounts);
      P.conditionCount = Math.max(...condCounts);
      if (!(P.domainCount > 0) || !(P.conditionCount > 0)) throw new Error('the Drug(s) or Underlying Condition(s) list is empty');
      if (P.userSelector !== 'Pilot') throw new Error('the viewer is not on User Selector = Pilot (saw ' + P.userSelector + ')');
      if (P.useAll !== true) warn('the Use filter is not on (All): rows could be hidden');
      if (!P.useValues || !P.useValues.length) warn('could not read the Use - Prep filter values');

      // THE STRING DICTIONARY MUST HAVE NO GAP (see THE PROBE): segments must run 0, 1, 2, ... and no cell we read
      // may point past the end. Either stops the capture. Fix: reload the page, then paste first.
      const dict = {};
      const addSegs = (L) => L.forEach((s) => { if (s) for (const k in s) { if (s[k]) dict[k] = s[k]; } });
      const gapCheck = (where) => {
        const keys = Object.keys(dict).map(Number).sort((x, y) => x - y);
        if (!keys.length || keys[0] !== 0 || keys[keys.length - 1] !== keys.length - 1) {
          warn('string dictionary gap ' + where + ' (segments ' + keys.slice(0, 6).join(',') + (keys.length > 6 ? ',...' : '') + '): reload the viewer and paste this file first');
          return false;
        }
        return true;
      };
      addSegs(findKey(second, 'dataSegments'));
      if (!gapCheck('after the bootstrap')) throw new Error('the bootstrap string dictionary does not start at segment 0');
      const strs = () => { const a = []; for (const k of Object.keys(dict).map(Number).sort((x, y) => x - y)) for (const c of (dict[k].dataColumns || [])) if (c.dataType === 'cstring') a.push(...c.dataValues); return a; };

      const url = BASE + '/sessions/' + sid + '/commands/tabdoc/categorical-filter-by-index';
      const cmdOnce = async (field, idx) => {
        const fd = new FormData();
        fd.append('visualIdPresModel', VISUAL); fd.append('globalFieldName', field); fd.append('membershipTarget', 'set');
        fd.append('filterUpdateType', 'filter-replace'); fd.append('filterIndices', JSON.stringify(idx));
        const r = await fetch(url, { method: 'POST', body: fd, headers: { 'X-Requested-With': 'XMLHttpRequest' } });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return JSON.parse(await r.text());
      };
      const cmd = async (field, idx) => {
        try { return await cmdOnce(field, idx); } catch (err1) {
          await sleep(2000);
          try { return await cmdOnce(field, idx); } catch (err2) { warn('filter call failed twice at index ' + idx[0] + ' (' + String(err2).slice(0, 60) + ')'); return null; }
        }
      };

      // One reply -> decoded rows, or null when it carries no table (about 100 rows or more: the caller splits).
      const decode = (j) => {
        addSegs(findKey(j, 'dataSegments'));
        if (!gapCheck('in a filter reply')) throw new Error('string dictionary gap: reload the viewer page and paste this file before anything else touches it');
        const cs = strs();
        const all = findKey(j, 'paneColumnsData');
        if (!all.length) return null;
        const withDrugs = all.filter((p) => (p.vizDataColumns || []).some((c) => (c.fieldCaption || c.fn || '').trim() === 'Drugs'));
        if (!withDrugs.length) {   // only the viewer's selector sheet came back: no table, split as usual
          if (all.some((p) => (p.vizDataColumns || []).some((c) => (c.fieldCaption || c.fn || '').trim() === 'Wait Times'))) warn('the Medication Table came back without a Drugs column');
          return null;
        }
        const pcd = withDrugs[0];
        if (withDrugs.length > 1) warn('a reply had ' + withDrugs.length + ' tables with a Drugs column');   // the selector sheet may come first
        const caps = new Map();
        for (const c of pcd.vizDataColumns) {
          const cap = (c.fieldCaption || c.fn || '').trim();
          if (!KNOWN.has(cap)) warn('new or renamed FAA column: ' + cap.slice(0, 60));
          caps.set(cap, (c.paneIndices || []).slice());
        }
        for (const cap of Object.keys(PANE0)) if (!(caps.get(cap) || []).includes(0)) warn('column missing: ' + cap);
        if (!(caps.get('Link 2') || []).includes(1)) warn('column missing: Link 2');
        const hasLink = (caps.get('Link') || []).includes(1), hasLinks = (caps.get('Links') || []).includes(1);
        if (!hasLink && !hasLinks) warn('column missing: Link');
        if (hasLink && hasLinks) warn('both Link and Links columns present');
        if ((pcd.paneColumnsList || []).length < 2) warn('the table reply had fewer than 2 panes');
        const panes = (pcd.paneColumnsList || []).map(() => ({}));
        let beyond = 0;
        pcd.vizDataColumns.forEach((c) => {
          const cap = (c.fieldCaption || c.fn || '').trim();
          (c.paneIndices || []).forEach((p, k) => {
            const read = p === 0 ? !!PANE0[cap] : (p === 1 && USED1.has(cap));
            const v = ((pcd.paneColumnsList[p] || {}).vizPaneColumns || [])[(c.columnIndices || [])[k]];
            if (!v) { if (read) warn('column ' + cap + ' has no cells in pane ' + p); return; }
            if (read && c.dataType !== 'cstring') warn('column ' + cap + ' is ' + c.dataType + ', not text');
            const a = (v.aliasIndices && v.aliasIndices.length) ? v.aliasIndices : (v.valueIndices || []);
            if (read) beyond += a.filter((x) => x >= cs.length).length;
            panes[p][cap] = a.map((x) => (x >= 0 ? cs[x] : null));
          });
        });
        if (beyond) throw new Error('string dictionary is missing strings (' + beyond + ' cells point past its end): reload the viewer page and paste this file first');
        // Every column read must hold one cell per row, in both panes.
        const n = Math.max(0, ...Object.values(panes[0] || {}).map((a) => a.length));
        for (const cap of Object.keys(PANE0)) { const m = ((panes[0] || {})[cap] || []).length; if (m !== n) warn('column ' + cap + ' has ' + m + ' cells, not ' + n); }
        for (const cap of USED1) { const col = (panes[1] || {})[cap]; if (col && col.length !== n) warn('column ' + cap + ' has ' + col.length + ' cells, not ' + n); }
        const out = [];
        for (let t = 0; t < n; t++) {
          const r = {};
          panes.forEach((PP, p) => { for (const cap in PP) { if (PP[cap][t] != null) r[(p ? 'p1:' : '') + cap] = PP[cap][t]; } });
          out.push(r);
        }
        return out;
      };

      // Rows kept once per drugs|condition|wait, first seen first; a clash is warned with both hashes later.
      const conflicts = [];
      const take = (decoded, into) => {
        for (const r of decoded) {
          if (!r['Drugs']) { P.skipped++; continue; }
          const o = { drugs: r['Drugs'], cond: r['Underlying Condition'], freq: r['FAA Frequency Use Limits'], wait: r['Wait Times'], use: r['Use'],
            link: (r['p1:Link'] !== undefined ? r['p1:Link'] : r['p1:Links']), link2: r['p1:Link 2'], body: r['ATTR(BODY SYSTEM)'] };
          const key = o.drugs + '|' + o.cond + '|' + o.wait;
          const had = into.get(key);
          if (had && rowJSON(had) !== rowJSON(o)) conflicts.push([had, o]);
          into.set(key, o);
        }
        P.rowsSoFar = into.size;
      };
      const run = async (field, idx, into) => {
        if (P.warnings.length >= 20) throw new Error('stopped early after 20 warnings (see warnings)');
        const j = await cmd(field, idx);
        if (j === null) return;
        const decoded = decode(j);
        if (decoded === null) {
          if (idx.length === 1) { warn('no table in the reply for index ' + idx[0] + (field === DRUG_FIELD ? ' (Drug(s))' : ' (Underlying Condition(s))')); return; }
          const h = idx.length >> 1; await run(field, idx.slice(0, h), into); await run(field, idx.slice(h), into); return;
        }
        if (JSON.stringify(j).includes('Search limit exceeded')) warn('Search limit exceeded at index ' + idx[0]);
        take(decoded, into);
      };
      // Every index of a list, 20 per call, then one past its end, which must select nothing (and empties the list).
      const pass = async (field, count, into, label) => {
        for (let s = 0; s < count; s += BATCH) {
          await run(field, [...Array(Math.min(BATCH, count - s)).keys()].map((x) => x + s), into);
          P.batches++;
        }
        const jEnd = await cmd(field, [count]);
        const dEnd = jEnd && decode(jEnd);
        if (dEnd && dEnd.some((r) => r['Drugs'])) warn('an index past the end of the ' + label + ' list still selects rows: the list may be cut short');
      };

      const N = P.domainCount, C = P.conditionCount;
      P.batchesTotal = Math.ceil(N / BATCH) + Math.ceil(C / BATCH);
      const byDrug = new Map(), byCond = new Map();
      P.phase = 'Drug(s) pass';
      await pass(DRUG_FIELD, N, byDrug, 'Drug(s)');
      // Second, independent way in: the two passes must give the same rows.
      P.phase = 'Underlying Condition(s) pass';
      await pass(condField, C, byCond, 'Underlying Condition(s)');

      P.phase = 'hashing';
      const rows = [...byDrug.values()];
      if (!rows.length) throw new Error('no rows decoded');
      if (P.skipped) warn(P.skipped + ' decoded rows had no Drugs value (alignment lost): reload the viewer page and paste again');
      for (const r of rows) for (const k of K) if (r[k] === undefined || r[k] === null) P.nullCells++;
      if (P.nullCells) warn(P.nullCells + ' empty cells in the decoded rows (the FAA sends an empty cell as text): decoder fault');
      for (const [a, b] of conflicts.slice(0, 5)) warn('two different rows share drug, condition and wait: ' + (await hex12(rowJSON(a))) + ' and ' + (await hex12(rowJSON(b))) + ' (' + firstLine(a.drugs) + ')');
      const dj = new Set(rows.map(rowJSON)), cj = new Set([...byCond.values()].map(rowJSON));
      const onlyD = rows.filter((r) => !cj.has(rowJSON(r))), onlyC = [...byCond.values()].filter((r) => !dj.has(rowJSON(r)));
      for (const r of onlyD.slice(0, 5)) warn('row only in the Drug(s) pass: ' + (await hex12(rowJSON(r))) + ' ' + firstLine(r.drugs));
      for (const r of onlyC.slice(0, 5)) warn('row only in the Underlying Condition(s) pass: ' + (await hex12(rowJSON(r))) + ' ' + firstLine(r.drugs));
      if (onlyD.length + onlyC.length > 10) warn((onlyD.length + onlyC.length) + ' rows differ between the two passes in all');
      const hashes = [];
      for (const r of rows) hashes.push(await hex12(rowJSON(r)));
      P.tableHash = await hex12(JSON.stringify(rows.map((r) => K.map((k) => (r[k] === undefined ? null : r[k])))));
      compact = rows.map((r, i) => [hashes[i], firstLine(r.drugs)]);
      P.rowsDigest = await hex12(JSON.stringify(compact));
      byHash = new Map(rows.map((r, i) => [hashes[i], Object.fromEntries(K.map((k) => [k, r[k] === undefined ? null : r[k]]))]));
      if (byHash.size !== rows.length) warn('two rows have the same hash');
      const size = JSON.stringify({ rows: compact.map(([h, n]) => h + ' ' + esc(n, false)) }).length + 700;
      if (size > PAYLOAD_MAX) warn('capture is ' + size + ' characters, over the ' + PAYLOAD_MAX + ' kept under the GitHub input cap');
      P.phase = 'done';
    } catch (err) {
      P.error = String((err && err.message) || err).slice(0, 200);
      P.phase = 'failed';
    } finally {
      // Seal every summary field (and, via codeHash, the code that ran) into captureDigest.
      try {
        P.capturedAt = new Date().toISOString();
        P.codeHash = await hex12(medguideProbe.toString());
        const f = fields();
        P.captureDigest = await hex12(JSON.stringify(DIGEST.map((k) => f[k])));
      } catch (err3) {
        P.error = P.error || ('could not seal the capture: ' + String(err3).slice(0, 100));
      }
      P.done = true;
    }
  })();
  return 'started ' + VERSION;
}
medguideProbe();
