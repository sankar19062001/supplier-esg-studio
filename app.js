'use strict';
/* Supplier ESG Studio - UI. Numbers come from engine.js (rules) and evidence (agent / research seed). AI only writes prose. */
const D = window.SEED, CAT = D.catalogue, CM = Object.fromEntries(CAT.map(c => [c.id, c])), TIERS = D.tiers, E = window.Engine;
window.AGENT = window.AGENT || {};
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmt = (n, d = 0) => n == null || isNaN(n) ? '–' : Number(n).toLocaleString('en-IN', { maximumFractionDigits: d });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const COL = ['#2f5bea', '#e8590c', '#2b8a3e', '#9c36b5', '#0b7285'];
const LS = 'ssg_v1';
const DEF = { view: 'start', buyer: 'al', cat: 'tyres', sup: ['apollo', 'ceat', 'mrf'], rej: {}, manual: [], tierW: { 1: 40, 2: 35, 3: 25 }, W: {}, mode: 'lenient', A: {}, path: {}, award: 'apollo', share: 100, rr: {}, preset: 'balanced', mw: null, hyp: null, key: '', model: '', tpm: 7000, extra: [] };
let S = Object.assign(JSON.parse(JSON.stringify(DEF)), (() => { try { return JSON.parse(localStorage.getItem(LS) || '{}'); } catch { return {}; } })());
const save = () => { try { localStorage.setItem(LS, JSON.stringify(S)); } catch { } };
let SERVER = null; const LIVE = {};
const toast = (m, ms = 3500) => { const t = $('#toast'); if (!m) { t.style.display = 'none'; return; } t.textContent = m; t.style.display = 'block'; clearTimeout(toast.t); toast.t = setTimeout(() => t.style.display = 'none', ms); };

/* ---------------- data access ---------------- */
const companies = () => [...D.companies, ...S.extra.filter(e => !D.companies.some(c => c.id === e.id))];
const co = id => companies().find(c => c.id === id) || { id, name: id, role: 'supplier', docs: [] };
const sups = () => S.sup.map(co);
const buyerProfile = () => D.buyers[S.buyer] || { name: co(S.buyer).name, fy: '', turnover_cr: 0, facts: [], targets: [], process: [], sources: [], assumptions: D.buyers.al.assumptions };
function evidenceRows() { const r = [...D.seed]; Object.values(window.AGENT).forEach(a => (a.evidence?.rows || []).forEach(x => r.push(x))); return r.concat(S.manual); }
const A = () => { const b = buyerProfile(); return Object.assign({}, D.buyers.al.assumptions, b.assumptions, S.A, { revenue_cr: b.turnover_cr || D.buyers.al.turnover_cr, nz_year: 2048, q0: 0.4 }); };
const pathOf = c => Object.assign({ cut: 0, by: 2035, basis: 'none found', note: '' }, c.pathway || {}, S.path[c.id] || {});
let _C = null;
function calc() {
  const rows = evidenceRows(), out = {};
  sups().forEach(c => {
    const res = E.resolve(CAT, rows, c.id, S.rej), sc = E.scoreCompany(CAT, res, { weights: S.W, tierW: S.tierW, mode: S.mode });
    const im0 = E.impact(A(), res, sc.strict, pathOf(c));
    out[c.id] = { c, res, sc, gp: E.gaps(CAT, res), ch: E.chain(D.categories[S.cat], res), im: im0, perf: sc.lenient ?? 0, rowsOf: rows.filter(r => r.co === c.id) };
  });
  return (_C = out);
}
const agentOf = id => window.AGENT[id] || null;
const ago = s => s || '';

/* ---------------- small UI helpers ---------------- */
const scCls = s => s == null ? 'n' : s >= 70 ? 'h' : s >= 40 ? 'm' : 'l';
const scBadge = s => `<span class="sc ${scCls(s)}">${s == null ? '–' : Math.round(s)}</span>`;
const letter = (r, big) => `<div class="letter L-${r.letter}" ${big ? '' : 'style="width:44px;height:44px;font-size:24px"'} title="${esc(r.name)}">${r.letter}</div>`;
const bar = (v, max, col) => `<div class="bar"><i style="width:${Math.max(0, Math.min(100, v / max * 100))}%;background:${col}"></i></div>`;
function valText(c, r) {
  if (!r) return '<span class="muted">not disclosed</span>';
  const v = r.value; if (c.kind === 'enum') return esc(c.enum[v]?.l || v); if (c.kind === 'bool') return v ? 'Yes' : 'No';
  return `${fmt(v, Math.abs(v) < 10 ? 2 : Math.abs(v) < 1000 ? 1 : 0)} ${esc(r.unit || c.unit || '')}`.trim();
}
const reqBadge = c => !c.req ? '' : `<span class="chip ${c.req.kind === 'source' ? 'ok' : c.req.kind === 'derived' ? 'acc' : 'warn'}" title="${esc(c.req.basis + ': ' + c.req.text)}">${c.req.kind}</span>`;
function statusChip(r) {
  if (r.status === 'verified') return '<span class="chip ok" title="The quote was found on the page and the number appears in it">verified quote</span>';
  if (r.status === 'review') return '<span class="chip warn" title="Quote found but the number does not match - check manually">needs review</span>';
  if (r.method === 'manual') return '<span class="chip acc">added by you</span>';
  return '<span class="chip" title="Read during research through a summarising web reader. No verbatim quote captured. The agent replaces it with a verified row.">research seed</span>';
}
function docOf(cid, did) { const d = [...co(cid).docs, ...((agentOf(cid)?.manifest) || [])].find(x => x.id === did); return d; }
function docLink(cid, did) {
  const d = co(cid).docs.find(x => x.id === did); if (!d) return esc(did || '');
  const local = SERVER && !SERVER.serverless ? `/api/file?co=${cid}&doc=${did}` : '';
  return d.url ? `<a href="${esc(d.url)}" target="_blank" rel="noopener" title="${esc(d.title)}">${esc(did)}</a>` : esc(did);
}

/* ---------------- Groq (prose only) ---------------- */
const GROQ = 'https://api.groq.com/openai/v1';
async function ai(system, user, max = 900) {
  const viaServer = SERVER && SERVER.groq_key; if (!viaServer && !S.key) { openKey(); throw new Error('Add your Groq API key first.'); }
  const hdr = { 'Content-Type': 'application/json' }; if (!viaServer) hdr.Authorization = 'Bearer ' + S.key;
  const url = viaServer ? '/api/chat' : GROQ + '/chat/completions';
  let model = S.model; if (!model) { try { const r = await fetch(viaServer ? '/api/models' : GROQ + '/models', { headers: viaServer ? {} : { Authorization: 'Bearer ' + S.key } }); const ids = ((await r.json()).data || []).map(m => m.id).filter(i => !/whisper|guard|orpheus|tts|embed/i.test(i)); const pref = ['openai/gpt-oss-120b', 'llama-3.3-70b-versatile', 'openai/gpt-oss-20b']; model = pref.find(p => ids.includes(p)) || ids[0]; S.model = model; save(); } catch (e) { throw new Error('Could not list Groq models: ' + e.message); } }
  for (let a = 0; a < 3; a++) {
    const body = { model, temperature: 0.2, max_completion_tokens: max, messages: [{ role: 'system', content: system }, { role: 'user', content: user }] }; if (/gpt-oss/.test(model)) body.reasoning_effort = 'low';
    const r = await fetch(url, { method: 'POST', headers: hdr, body: JSON.stringify(body) }); const j = await r.json().catch(() => ({}));
    if (r.ok) return (j.choices?.[0]?.message?.content || '').replace(/<think>[\s\S]*?<\/think>/g, '').trim();
    if (r.status === 429) { const w = Math.min(60, +(r.headers.get('retry-after') || 15)); toast(`Groq rate limit - retrying in ${w}s…`, w * 1000); await sleep(w * 1000); continue; }
    if (r.status === 404 || /model_not_found|decommission/i.test(JSON.stringify(j))) { S.model = ''; save(); throw new Error('That model is gone - press the button again and I will pick another.'); }
    throw new Error(j.error?.message || 'Groq error ' + r.status);
  }
  throw new Error('Groq stayed rate-limited. Wait a minute and retry.');
}
function openKey() {
  const d = $('#dlg'); d.innerHTML = `<h3>Groq API key</h3><p class="muted small">Used only to write the plain-English memo. All numbers come from the rules engine. If you start <code>server.py</code> with GROQ_API_KEY set, you do not need to paste anything here.</p>
  <label>API key</label><input id="k" type="password" value="${esc(S.key)}" placeholder="gsk_..."><label>Model (blank = auto-pick the best available)</label><input id="m" value="${esc(S.model)}" placeholder="openai/gpt-oss-120b">
  <div class="row" style="margin-top:14px"><span class="sp"></span><button class="btn" onclick="$('#dlg').close()">Cancel</button><button class="btn pri" onclick="S.key=$('#k').value.trim();S.model=$('#m').value.trim();save();$('#dlg').close();render()">Save</button></div>`; d.showModal();
}

/* ---------------- navigation ---------------- */
const VIEWS = [['start', 'Brief', 'Who buys, who supplies'], ['agent', 'Evidence agent', 'Collect the reports'], ['evidence', 'Evidence & gaps', 'What we can prove'], ['chain', 'Tier 1-2-3 map', 'Where the blind spots are'], ['score', 'ESG scorecard', 'Rating per supplier'], ['impact', 'Impact on buyer', 'Targets, Scope 3, ratings'], ['decide', 'Decision', 'Multi-criteria choice'], ['sources', 'Framework & sources', 'How it is built']];
function renderNav() {
  $('#nav').innerHTML = `<h1>Supplier ESG Studio</h1><div class="sub">${esc(buyerProfile().name)} · ${esc(D.categories[S.cat].name)} suppliers</div>` +
    VIEWS.map(([id, t, s], i) => `<a href="#/${id}" class="${S.view === id ? 'on' : ''}"><span class="n">${i + 1}</span><span>${t}<br><span style="font-size:11px;opacity:.7;font-weight:400">${s}</span></span></a>`).join('') +
    `<div class="foot"><div>Agent server: ${SERVER ? '<span class="pill ok">connected</span>' : '<span class="pill warn">not running</span>'}</div><div style="margin-top:6px">Groq: ${(SERVER && SERVER.groq_key) || S.key ? '<span class="pill ok">ready</span>' : '<span class="pill warn">no key</span>'} <a href="#" style="color:#8fb0ff" onclick="openKey();return false">set</a></div><div style="margin-top:10px">Academic prototype. Figures read from public company reports; assumptions are labelled.</div></div>`;
}
function go() { const v = (location.hash.match(/#\/(\w+)/) || [])[1]; S.view = VIEWS.some(x => x[0] === v) ? v : S.view; save(); render(); window.scrollTo(0, 0); }
window.addEventListener('hashchange', go);
function render() {
  _C = null; renderNav(); const C = calc(); const f = { start: vStart, agent: vAgent, evidence: vEvidence, chain: vChain, score: vScore, impact: vImpact, decide: vDecide, sources: vSources }[S.view] || vStart;
  $('#main').innerHTML = f(C); if (S.view === 'agent') Object.keys(LIVE).forEach(updateLog);
}
const set = (k, v) => { S[k] = v; save(); render(); };

/* =====================================================================================
   1. BRIEF
   ===================================================================================== */
function vStart(C) {
  const b = buyerProfile(), cs = Object.values(C), im = cs[0]?.im;
  const allSup = companies().filter(c => c.role === 'supplier' && (c.category || 'tyres') === S.cat);
  const aRows = Object.values(window.AGENT).flatMap(a => (a.evidence?.rows || [])).filter(r => r.co === S.buyer && /^b_/.test(r.ind));
  const meanCat1 = cs.length ? cs.reduce((a, x) => a + x.im.cat1, 0) / cs.length : 0;
  return `<h2>Pick the buyer, pick the suppliers, let the evidence decide</h2>
<p class="lead">A buyer such as Ashok Leyland has thousands of suppliers. This product takes one category (here: tyres), reads each supplier's own public reports, follows the chain down to Tier 2 and Tier 3, scores it against the buyer's own sustainability requirements, shows what the choice does to the buyer's targets, and ranks the options with cost and quality included.</p>
<div class="flow"><div><b>1 Evidence</b>Agent finds and reads each company's reports</div><div><b>2 Rules</b>Every figure needs a verbatim quote on a real page</div><div><b>3 Rating</b>A-E score per supplier and per tier</div><div><b>4 Impact</b>Scope 3, targets and rating effect on the buyer</div><div><b>5 Decision</b>TOPSIS with ESG, cost, quality</div></div>
<div class="grid g2">
 <div class="card"><h3>Buyer</h3><div class="row"><select id="bsel" onchange="set('buyer',this.value)">${companies().filter(c => c.role === 'buyer').map(c => `<option value="${c.id}" ${c.id === S.buyer ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select><button class="btn sm" onclick="openAdd('buyer')">+ Add another company</button></div>
 <p class="small muted" style="margin-top:8px">Tomorrow's buyer? Add the company, press <b>Run agent</b> on the next screen and it collects that company's reports and targets the same way.</p>
 <h4>Category</h4><select onchange="set('cat',this.value)">${Object.entries(D.categories).map(([k, v]) => `<option value="${k}">${esc(v.name)}</option>`).join('')}</select> <span class="small muted">One category at a time keeps the demo focused.</span>
 <h4>Suppliers to evaluate</h4><div class="row">${allSup.map((c, i) => `<label class="chip ${S.sup.includes(c.id) ? 'acc' : ''}" style="cursor:pointer;padding:5px 12px"><input type="checkbox" ${S.sup.includes(c.id) ? 'checked' : ''} onchange="toggleSup('${c.id}',this.checked)"> ${esc(c.name)}</label>`).join('')} <button class="btn sm" onclick="openAdd('supplier')">+ Add supplier</button></div></div>
 <div class="card"><h3>Why tyres? (the business case)</h3>${im ? `<div class="grid g3"><div><div class="kpi">₹${fmt(im.spendCr)} cr</div><div class="kpil">Estimated yearly tyre spend (assumption)</div></div><div><div class="kpi">${(im.spendShareProc * 100).toFixed(1)}%</div><div class="kpil">of Ashok Leyland's bought-in spend</div></div><div><div class="kpi">${fmt(meanCat1 / 1000)}k t</div><div class="kpil">CO₂e a year inside tyres bought (Cat 1)</div></div></div>
 <p class="small" style="margin-top:10px">For comparison, Ashok Leyland reports <b>${fmt(82477)} t</b> of Scope 1+2 and <b>${fmt(161437)} t</b> of Scope 3, but its reported Scope 3 categories <b>leave out purchased goods (Cat 1) and use of sold products (Cat 11)</b>. Tyres alone are a Cat 1 item of about the same size as everything it does report. About ${Math.round(A().rm_share * 100)}% of a tyre's footprint sits in Tier 2/3 (rubber, carbon black, steel) - which is exactly where supplier reports are thinnest.</p>` : ''}</div></div>
<div class="grid g2">
 <div class="card"><h3>${esc(b.name)} - what it expects of suppliers</h3>${b.process.length ? `<ol class="small" style="padding-left:18px;margin:0">${b.process.filter(p => !/^Gap/.test(p)).map(p => `<li>${esc(p.replace(/^Step \d - /, ''))}</li>`).join('')}</ol>${b.process.filter(p => /^Gap/.test(p)).map(p => `<div class="callout warn" style="margin:10px 0 0"><b>Gap in the buyer's own process</b>${esc(p.replace(/^Gap in AL's own process: /, ''))}</div>`).join('')}` : '<p class="muted small">No supplier process captured yet - run the agent for this company.</p>'}
 <h4>Own targets the supplier choice must serve</h4><table>${b.targets.map(t => `<tr><td>${esc(t.name)}</td><td class="num">${esc(t.year)}</td><td class="small muted">${esc(t.status || '')}</td></tr>`).join('') || '<tr><td class="muted">Run the agent to extract targets.</td></tr>'}</table></div>
 <div class="card"><h3>${esc(b.name)} - baseline</h3><table>${b.facts.map(f => `<tr><td>${esc(f.k)}</td><td class="num"><b>${typeof f.v === 'number' ? fmt(f.v, 2) : esc(f.v)}</b> ${esc(f.u)}</td></tr><tr><td colspan="2" class="tiny muted" style="border:0;padding-top:0">${esc(f.s)}</td></tr>`).join('')}
 ${aRows.map(r => `<tr><td>${esc(CM[r.ind]?.label || r.ind)} <span class="chip ok">agent</span></td><td class="num"><b>${esc(r.value)}</b> ${esc(r.unit)}</td></tr>`).join('')}</table>
 <h4>Sources</h4>${b.sources.map(s => `<div class="small"><a href="${esc(s.u)}" target="_blank" rel="noopener">${esc(s.t)}</a></div>`).join('') || '<span class="muted small">none yet</span>'}</div></div>
<div class="row"><span class="sp"></span><a class="btn pri" href="#/agent">Next: collect the evidence →</a></div>`;
}
function toggleSup(id, on) { S.sup = on ? [...new Set([...S.sup, id])] : S.sup.filter(x => x !== id); if (S.sup.length === 0) S.sup = [id]; save(); render(); }
function openAdd(role) {
  const d = $('#dlg'); d.innerHTML = `<h3>Add a ${role}</h3><label>Company name</label><input id="an" placeholder="e.g. JK Tyre"><label>Registered name (used for searching filings)</label><input id="al" placeholder="JK Tyre & Industries Limited"><label>NSE ticker (optional)</label><input id="at"><label>Sustainability page(s) to crawl, one per line (optional)</label><textarea id="ap" rows="2" placeholder="https://..."></textarea><label>Direct report URLs, one per line (optional)</label><textarea id="au" rows="3" placeholder="https://.../BRSR.pdf"></textarea>
  <p class="small muted">The agent also looks for PDFs you drop into <code>data/reports/&lt;name&gt;/</code>. If the server is not running the company is added to this browser only, and you can attach evidence by hand.</p>
  <div class="row" style="margin-top:12px"><span class="sp"></span><button class="btn" onclick="$('#dlg').close()">Cancel</button><button class="btn pri" onclick="addCompany('${role}')">Add</button></div>`; d.showModal();
}
async function addCompany(role) {
  const name = $('#an').value.trim(); if (!name) return;
  const body = { name, legal: $('#al').value.trim() || name, ticker: $('#at').value.trim(), role, category: S.cat, pages: $('#ap').value.split(/\s+/).filter(Boolean), urls: $('#au').value.split(/\s+/).filter(Boolean) };
  let c;
  if (SERVER && !SERVER.serverless) { const r = await fetch('/api/company', { method: 'POST', body: JSON.stringify(body) }).then(r => r.json()); c = r.company; }
  else { const id = name.toLowerCase().replace(/[^a-z0-9]+/g, '').slice(0, 16); c = { id, name, legal: body.legal, role, category: S.cat, pages: body.pages, docs: body.urls.map((u, i) => ({ id: id + '_u' + i, title: u.split('/').pop(), type: 'sr', fy: '', url: u, expect: [1, 2, 3], status: 'user-url' })) }; }
  S.extra = [...S.extra.filter(e => e.id !== c.id), c]; if (role === 'supplier') S.sup = [...new Set([...S.sup, c.id])]; else S.buyer = c.id; save(); $('#dlg').close(); toast(`${name} added. Next: run the agent.`); location.hash = '#/agent'; render();
}

/* =====================================================================================
   2. AGENT
   ===================================================================================== */
function runSummary(id) {
  const a = agentOf(id); if (!a || !a.run?.generated) return null;
  const rows = a.evidence?.rows || [];
  return { when: a.run.generated, v: rows.filter(r => r.status === 'verified').length, rv: rows.filter(r => r.status === 'review').length, rj: (a.evidence?.rejected || []).length, g: (a.gaps || []).length, model: a.run.groq?.model, calls: a.run.groq?.calls, tokens: a.run.groq?.tokens };
}
function vAgent() {
  const list = [co(S.buyer), ...sups()];
  return `<h2>Evidence agent</h2><p class="lead">For each company the agent (1) finds the official reports, (2) downloads them, (3) reads every page, (4) asks a Groq model to pull out each indicator with a <b>verbatim quote</b>, (5) checks that the quote and the number really are on that page, and (6) writes a gap document for everything it could not find or fetch. Anything it cannot download comes back as a checklist for you to download by hand.</p>
${SERVER ? '' : `<div class="callout warn"><b>Agent server not running</b>Start it from the project folder: <code>pip install pypdf</code>, set <code>GROQ_API_KEY</code>, then <code>python server.py</code> and open <code>http://localhost:8000</code>. Until then this app shows the research-seed evidence and any previous agent run saved in <code>data/agent_output/</code>.</div>`}
<div class="row" style="margin-bottom:12px"><button class="btn pri" ${SERVER ? '' : 'disabled'} onclick="runAll(false)">Run agent for all</button><button class="btn" ${SERVER ? '' : 'disabled'} onclick="runAll(true)" title="Download every file again">Force re-download</button><span class="small muted">Free Groq tier = about 8,000 tokens a minute, so a full run takes several minutes per company. Run it once beforehand; the demo replays the log.</span></div>
${list.map(c => agentCard(c)).join('')}`;
}
function agentCard(c) {
  const sm = runSummary(c.id), a = agentOf(c.id), man = a?.manifest || [], docs = c.docs || [];
  const stat = d => { const m = man.find(x => x.id === d.id); if (m) return m.status === 'failed' ? ['bad', 'could not download'] : m.status === 'cached' ? ['ok', 'stored'] : ['ok', 'downloaded']; return d.url ? ['', 'not fetched yet'] : ['warn', 'needs manual download']; };
  const need = docs.filter(d => { const m = man.find(x => x.id === d.id); return m ? m.status === 'failed' : !d.url; });
  return `<div class="card" id="ag-${c.id}"><div class="row"><h3 style="margin:0">${esc(c.name)}</h3><span class="chip ${c.role === 'buyer' ? 'acc' : ''}">${c.role}</span>
  ${sm ? `<span class="chip ok">last run ${esc(sm.when)}</span><span class="small muted">${sm.v} verified · ${sm.rv} to review · ${sm.rj} rejected · ${sm.g} gaps · ${esc(sm.model || '')}</span>` : '<span class="chip warn">agent not run yet - using research seed</span>'}<span class="sp"></span>
  <button class="btn sm" ${a?.run?.log?.length ? '' : 'disabled'} onclick="replay('${c.id}')">▶ Replay last run</button><button class="btn sm pri" ${SERVER ? '' : 'disabled'} onclick="runAgent('${c.id}',false)">Run agent</button></div>
  <div class="stage" id="st-${c.id}">${['discover', 'download', 'extract', 'verify', 'gaps'].map(s => `<span class="chip" data-s="${s}">${s}</span>`).join('')}</div>
  <div class="grid g2"><div><table><tr><th>Document</th><th>Type</th><th>FY</th><th>Status</th></tr>${docs.map(d => { const [k, t] = stat(d); return `<tr><td>${d.url ? `<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.title)}</a>` : esc(d.title)}<div class="tiny muted">${esc(d.id)}${d.note ? ' · ' + esc(d.note) : ''}</div></td><td>${esc(d.type)}</td><td>${esc(d.fy)}</td><td><span class="chip ${k}">${t}</span></td></tr>`; }).join('') || '<tr><td colspan="4" class="muted">No documents known yet. Add URLs or press Run agent to search.</td></tr>'}</table></div>
  <div><div class="log" id="log-${c.id}">${logHtml(LIVE[c.id]?.lines || (a?.run?.log || []).slice(-60))}${(LIVE[c.id]?.lines || a?.run?.log || []).length ? '' : '<span class="t">Log will appear here when the agent runs.</span>'}</div></div></div>
  ${need.length ? `<div class="callout warn" style="margin-top:12px"><b>I need your help to get ${need.length} file${need.length > 1 ? 's' : ''}</b>${need.map(d => `<div class="small">• <b>${esc(d.title)}</b> (${esc(d.fy)}) - ${d.url ? `<a href="${esc(d.url)}" target="_blank" rel="noopener">open link</a> and save the PDF` : esc(d.note || 'search the company website or NSE / BSE filings')}</div>`).join('')}
  <div class="small" style="margin-top:6px">Save into <code>data/reports/${c.id}/</code> (any file name), or upload here: <input type="file" accept="application/pdf" ${SERVER && !SERVER.serverless ? '' : 'disabled'} onchange="uploadPdf('${c.id}',this.files[0])"> then press <b>Run agent</b>.</div></div>` : ''}
  ${a?.gap_md ? `<div class="row" style="margin-top:8px"><a href="#" onclick="downloadGap('${c.id}');return false" class="small">⬇ Download gap report (.md)</a></div>` : ''}</div>`;
}
const logHtml = ls => (ls || []).map(l => `<div class="${l.level}"><span class="t">${String(l.t).padStart(5)}s</span> ${esc(l.msg)}</div>`).join('');
function updateLog(id) {
  const L = LIVE[id]; if (!L) return; const el = $('#log-' + id); if (el) { el.innerHTML = logHtml(L.lines); el.scrollTop = el.scrollHeight; }
  const st = $('#st-' + id); if (st) $$('.chip', st).forEach(ch => { const s = L.stages?.[ch.dataset.s]; ch.className = 'chip ' + (s === 'done' ? 'ok' : s === 'running' ? 'acc' : ''); });
}
const stepCall = async body => { try { const r = await fetch('/api/step', { method: 'POST', body: JSON.stringify(body) }); const j = await r.json().catch(() => ({ error: 'Server answered HTTP ' + r.status + ' (the step crashed or timed out)' })); if (!r.ok && !j.error) j.error = 'HTTP ' + r.status; return j; } catch (e) { return { error: e.message }; } };
async function runAgent(id, force) {
  if (LIVE[id]) return toast('Agent is already running for ' + co(id).name);
  if (SERVER && SERVER.serverless) return runAgentSteps(id, force);
  try {
    const r = await fetch('/api/run', { method: 'POST', body: JSON.stringify({ company: id, force }) }).then(r => r.json()); if (r.error) throw new Error(r.error);
    LIVE[id] = { lines: [], stages: {}, job: r.job, next: 0 }; toast('Agent started for ' + co(id).name); poll(id);
  } catch (e) { toast('Could not start the agent: ' + e.message, 6000); }
}
/* Vercel mode: the browser drives the run one short step at a time (discover -> per document -> per indicator group -> finalize). Keep this tab open. */
async function runAgentSteps(id, force) {
  const c = co(id), t0 = Date.now(), L = LIVE[id] = { lines: [], stages: {} }, base = { company: id, co: c };
  const add = ls => { (ls || []).forEach(l => L.lines.push({ ...l, t: +((Date.now() - t0) / 1000).toFixed(1) })); updateLog(id); };
  const say = (msg, level = 'info', stage) => add([{ level, stage, msg }]);
  const stage = (k, v) => { L.stages[k] = v; updateLog(id); };
  const fail = m => { say('Run stopped: ' + m, 'error'); delete LIVE[id]; toast(c.name + ': ' + m, 8000); render(); };
  const tokLog = []; let model = '', lastTok = 5500;
  const pace = async () => { for (;;) { const now = Date.now(); while (tokLog.length && now - tokLog[0][0] > 61000) tokLog.shift(); const used = tokLog.reduce((a, e) => a + e[1], 0); if (used + lastTok <= 7000) return; const w = Math.ceil((tokLog[0][0] + 61000 - now) / 1000); say(`Pausing ${w}s to stay inside the per-minute token limit.`, 'info', 'extract'); await sleep(Math.max(1, w) * 1000); } };
  try {
    toast('Agent started for ' + c.name); stage('discover', 'running');
    const d = await stepCall({ ...base, op: 'discover' }); if (d.error) return fail(d.error); add(d.log); stage('discover', 'done');
    stage('download', 'running'); const manifest = [], todo = [];
    for (const doc of d.docs) { const p = await stepCall({ ...base, op: 'prepare', doc, force }); if (p.error) { say(`${doc.id}: ${p.error}`, 'warn', 'download'); manifest.push({ id: doc.id, title: doc.title, type: doc.type, fy: doc.fy, url: doc.url, status: 'failed', reason: p.error, bytes: 0, sha256: '' }); continue; } add(p.log); manifest.push(p.rec); if (p.groups) todo.push({ doc, n: p.groups }); }
    const ok = manifest.filter(m => m.status !== 'failed').length; say(`${ok} document(s) available, ${manifest.length - ok} could not be retrieved.`, ok === manifest.length ? 'ok' : 'warn', 'download'); stage('download', 'done');
    const rows = [], rejected = [];
    if (!SERVER.groq_key) say('GROQ_API_KEY is not set on the server - skipping AI extraction.', 'warn', 'extract');
    else {
      stage('extract', 'running');
      for (const t of todo) for (let g = 0; g < t.n; g++) {
        for (let attempt = 0; attempt < 6; attempt++) {
          await pace(); const r = await stepCall({ ...base, op: 'extract', doc: t.doc, g, model });
          if (r.model) model = r.model;
          if (r.rate_limited) { say(`Groq rate limit - waiting ${Math.ceil(r.wait)}s.`, 'warn', 'extract'); await sleep(r.wait * 1000); continue; }
          if (r.error) { say(`Extraction call failed: ${r.error}`, 'error', 'extract'); break; }
          add(r.log); tokLog.push([Date.now(), r.tokens || lastTok]); if (r.tokens) lastTok = r.tokens; rows.push(...r.rows); rejected.push(...r.rejected); break;
        }
      }
      stage('extract', 'done'); stage('verify', 'done');
      say(`Verification: ${rows.filter(r => r.status === 'verified').length} verified, ${rows.filter(r => r.status === 'review').length} need review, ${rejected.length} rejected because the quote or number was not in the document.`, 'ok', 'verify');
    }
    const f = await stepCall({ ...base, op: 'finalize', manifest, rows, rejected, stages: L.stages, log: L.lines, groq: { model, calls: tokLog.length, tokens: tokLog.reduce((a, e) => a + e[1], 0) } }); if (f.error) return fail(f.error);
    stage('gaps', 'done'); say(`${f.gaps.length} indicator gap(s) written to the gap report.`, f.gaps.length ? 'warn' : 'ok', 'gaps'); say('Run finished.', 'ok');
    f.run.log = L.lines; f.run.stages = L.stages; window.AGENT[id] = f; try { localStorage.setItem('esg_agent_' + id, JSON.stringify(f)); } catch { }
    toast(c.name + ': agent done.'); delete LIVE[id]; render();
  } catch (e) { fail(e.message); }
}
async function replay(id) {
  const a = agentOf(id); if (!a) return; LIVE[id] = { lines: [], stages: {} }; const lines = a.run.log || [];
  for (const l of lines) { LIVE[id].lines.push(l); if (l.stage) { LIVE[id].stages[l.stage] = 'running'; } updateLog(id); await sleep(110); }
  Object.keys(a.run.stages || {}).forEach(k => LIVE[id].stages[k] = 'done'); updateLog(id); delete LIVE[id];
}
async function uploadPdf(id, f) {
  if (!f) return; const r = await fetch(`/api/upload?co=${id}&name=${encodeURIComponent(f.name)}`, { method: 'POST', body: await f.arrayBuffer() }).then(r => r.json());
  toast(r.error ? 'Upload failed: ' + r.error : `Saved ${r.saved}. Press Run agent to read it.`, 5000);
}
function gapMd(id) {
  const a = agentOf(id); if (a?.gap_md) return a.gap_md;
  const C = _C || calc(), x = C[id]; const c = co(id); if (!x) return '';
  const L = [`# Evidence gaps - ${c.name}`, '', '_Computed from the evidence currently loaded (agent has not run for this company)._', '', '## Documents to fetch', ''];
  (c.docs || []).filter(d => !d.url).forEach(d => L.push(`- ${d.title} (${d.fy}) - ${d.note}`));
  L.push('- Everything with a URL is read automatically when the agent runs.', '', '## Indicators with no evidence', '', '| Tier | Indicator | Weight | Where to look |', '|---|---|---|---|');
  x.gp.forEach(g => L.push(`| ${g.c.tier} | ${g.c.label} | ${g.c.w || '-'} | ${g.c.where} |`)); return L.join('\n');
}
function downloadGap(id) { const b = new Blob([gapMd(id)], { type: 'text/markdown' }), a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `gap_report_${id}.md`; a.click(); }

/* =====================================================================================
   3. EVIDENCE & GAPS
   ===================================================================================== */
let EF = { co: 'all', tier: 'all', st: 'all' };
function vEvidence(C) {
  const rows = Object.values(C).flatMap(x => x.rowsOf).filter(r => CM[r.ind]).filter(r => (EF.co === 'all' || r.co === EF.co) && (EF.tier === 'all' || CM[r.ind].tier == EF.tier) && (EF.st === 'all' || (EF.st === 'seed' ? r.method === 'research-seed' : r.status === EF.st || r.method === EF.st)));
  rows.sort((a, b) => CM[a.ind].tier - CM[b.ind].tier || a.co.localeCompare(b.co));
  const nSeed = Object.values(C).reduce((a, x) => a + x.rowsOf.filter(r => r.method === 'research-seed').length, 0), nV = Object.values(C).reduce((a, x) => a + x.rowsOf.filter(r => r.status === 'verified').length, 0);
  return `<h2>Evidence & gap register</h2><p class="lead">Every number the scorecard uses comes from a row below, with its source document and location. <b>${nV}</b> rows are agent-verified (quote and number found on the page); <b>${nSeed}</b> are research-seed rows read through a summarising reader - treat them as provisional until the agent verifies them. Reject a row to remove it from scoring.</p>
<div class="card"><div class="row"><select onchange="EF.co=this.value;render()"><option value="all">All suppliers</option>${sups().map(c => `<option value="${c.id}" ${EF.co === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select>
<select onchange="EF.tier=this.value;render()"><option value="all">All tiers</option>${[1, 2, 3].map(t => `<option value="${t}" ${EF.tier == t ? 'selected' : ''}>${TIERS[t].short}</option>`).join('')}</select>
<select onchange="EF.st=this.value;render()">${[['all', 'All evidence'], ['verified', 'Verified quote'], ['review', 'Needs review'], ['seed', 'Research seed'], ['manual', 'Added by you']].map(([v, t]) => `<option value="${v}" ${EF.st === v ? 'selected' : ''}>${t}</option>`).join('')}</select><span class="sp"></span><button class="btn sm" onclick="openManual()">+ Add evidence by hand</button></div>
<div style="max-height:520px;overflow:auto;margin-top:10px"><table><tr><th>Supplier</th><th>Tier</th><th>Indicator</th><th class="num">Value</th><th>FY</th><th>Source</th><th>Status</th><th></th></tr>
${rows.map(r => { const c = CM[r.ind]; const isRej = S.rej[r.id]; return `<tr style="${isRej ? 'opacity:.4' : ''}"><td>${esc(co(r.co).name)}</td><td>${c.tier}</td><td>${esc(c.label)}</td><td class="num"><b>${c.kind === 'enum' ? esc(c.enum[r.value]?.l || r.value) : c.kind === 'bool' ? 'Yes' : fmt(r.value, 2)}</b> ${c.kind === 'enum' || c.kind === 'bool' ? '' : esc(r.unit || c.unit)}</td><td>${esc(r.fy)}</td><td>${docLink(r.co, r.doc)}<div class="tiny muted">${esc(r.loc || '')}</div></td><td>${statusChip(r)}</td><td><button class="btn sm" onclick="rejectRow('${esc(r.id)}')">${isRej ? 'Restore' : 'Reject'}</button></td></tr>
${r.quote || r.note ? `<tr><td colspan="8" style="border:0;padding:0 9px 8px">${r.quote ? `<div class="q">“${esc(r.quote)}”</div>` : ''}${r.note ? `<div class="tiny muted" style="margin-top:2px">${esc(r.note)}</div>` : ''}</td></tr>` : ''}`; }).join('')}</table></div></div>
<h2 style="margin-top:26px">Gap register</h2><p class="lead">Indicators AL expects but the supplier's public documents do not show. A gap is not a zero in the disclosed-only score, but it lowers the confidence and is penalised in the strict score. Critical = weight of 15 or more in the scorecard.</p>
<div class="grid g3">${Object.values(C).map((x, i) => `<div class="card"><div class="row"><h3 style="margin:0;color:${COL[i]}">${esc(x.c.name)}</h3><span class="sp"></span><span class="chip ${x.sc.coverage >= .7 ? 'ok' : x.sc.coverage >= .5 ? 'warn' : 'bad'}">${Math.round(x.sc.coverage * 100)}% covered</span></div>
 ${[1, 2, 3].map(t => { const g = x.gp.filter(z => z.c.tier === t && z.c.kind !== 'bool'); return `<h4>${TIERS[t].short} - ${g.length} gap${g.length === 1 ? '' : 's'}</h4>` + g.map(z => `<div class="small" title="${esc(z.c.where)}"><span class="chip ${z.level === 'Critical' ? 'bad' : z.level === 'Important' ? 'warn' : ''}">${z.level}</span> ${esc(z.c.label)}</div>`).join(''); }).join('')}
 <div class="row" style="margin-top:10px"><button class="btn sm" onclick="downloadGap('${x.c.id}')">⬇ Gap report</button><button class="btn sm" onclick="dataRequest('${x.c.id}')">Draft data request</button></div></div>`).join('')}</div>`;
}
const rejectRow = id => { if (S.rej[id]) delete S.rej[id]; else S.rej[id] = true; save(); render(); };
function dataRequest(id) {
  const x = (_C || calc())[id], crit = x.gp.filter(g => g.level !== 'Context').slice(0, 8);
  const t = `Subject: Supplier ESG disclosure request - ${buyerProfile().name}\n\nDear ${x.c.name} team,\n\nAs part of ${buyerProfile().name}'s sustainable supply chain programme (Supplier Code of Conduct s5 and the Supplier ESG Assessment process), we reviewed your public disclosures. We could not find the following. Please share the latest figures and the source document or page:\n\n${crit.map((g, i) => `${i + 1}. ${g.c.label}  [Tier ${g.c.tier}]`).join('\n')}\n\nWe would also welcome your BRSR Core value-chain assurance statement and any supplier-level traceability data for natural rubber, carbon black and steel cord.\n\nRegards,\nSustainable Supply Chain team`;
  const d = $('#dlg'); d.innerHTML = `<h3>Data request to ${esc(x.c.name)}</h3><textarea id="dr" rows="14" style="width:100%">${esc(t)}</textarea><div class="row" style="margin-top:10px"><span class="sp"></span><button class="btn" onclick="$('#dlg').close()">Close</button><button class="btn pri" onclick="navigator.clipboard.writeText($('#dr').value);toast('Copied')">Copy</button></div>`; d.showModal();
}
function openManual() {
  const d = $('#dlg'); d.innerHTML = `<h3>Add evidence by hand</h3><p class="small muted">Use this for a figure you read yourself from a downloaded report. It outranks research-seed rows.</p><label>Supplier</label><select id="mc">${sups().map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select><label>Indicator</label><select id="mi" onchange="manualEnum()">${CAT.filter(c => c.kind !== 'bool').map(c => `<option value="${c.id}">T${c.tier} · ${esc(c.label)}</option>`).join('')}</select><label>Value</label><span id="mv"></span><label>Fiscal year</label><input id="mf" value="FY26"><label>Source (document + page)</label><input id="ms" placeholder="Apollo SR FY26 p.58"><label>Quote (optional)</label><textarea id="mq" rows="2"></textarea>
  <div class="row" style="margin-top:12px"><span class="sp"></span><button class="btn" onclick="$('#dlg').close()">Cancel</button><button class="btn pri" onclick="saveManual()">Add</button></div>`; d.showModal(); manualEnum();
}
function manualEnum() { const c = CM[$('#mi').value]; $('#mv').innerHTML = c.kind === 'enum' ? `<select id="mval">${Object.entries(c.enum).map(([k, v]) => `<option value="${k}">${esc(v.l)}</option>`).join('')}</select>` : `<input id="mval" type="number" step="any"> <span class="muted small">${esc(c.unit)}</span>`; }
function saveManual() {
  const c = CM[$('#mi').value], v = $('#mval').value; if (v === '') return; const co_ = $('#mc').value;
  S.manual.push({ id: `${co_}:${c.id}:manual:${Date.now()}`, co: co_, ind: c.id, value: c.kind === 'enum' ? v : +v, unit: c.unit, fy: $('#mf').value, doc: '', loc: $('#ms').value, note: 'Entered by hand', quote: $('#mq').value || null, verified: false, method: 'manual', status: 'manual', alt: false }); save(); $('#dlg').close(); render();
}

/* =====================================================================================
   4. CHAIN MAP
   ===================================================================================== */
function vChain(C) {
  const cs = Object.values(C), mats = D.categories[S.cat].materials;
  const cell = (v, txt) => `<div class="cell ${v === 1 ? 'ok' : v === 0.5 ? 'warn' : 'bad'}">${v === 1 ? '●' : v === 0.5 ? '◐' : '○'} ${esc(txt)}</div>`;
  const blind = mats.map((m, i) => ({ m, b: cs.reduce((a, x) => a + x.ch[i].blind, 0) / Math.max(1, cs.length), imp: x0(i) })).sort((a, b) => b.b - a.b);
  function x0(i) { return cs[0]?.ch[i].importance || 0; }
  return `<h2>Tier 1 → Tier 2 → Tier 3 map</h2><p class="lead">A tyre is mostly bought-in material. <b>Tier 1</b> is the tyre maker you contract. <b>Tier 2</b> are its direct suppliers (rubber processors, carbon-black makers, steel-cord makers…). <b>Tier 3</b> is where the material starts (rubber smallholders, oil and coal-tar feedstock, iron-ore mills). The grid shows, for each material, whether each supplier's reports say anything about the next two tiers.</p>
<div class="card"><div class="legend small"><span>● disclosed</span><span>◐ partial</span><span>○ nothing found in the reports read</span></div>
<table class="mat"><tr><th>Material (assumed share of tyre mass / emissions)</th>${cs.map((x, i) => `<th colspan="2" style="color:${COL[i]}">${esc(x.c.name)}</th>`).join('')}</tr><tr><th></th>${cs.map(() => '<th>Tier 2 (supplier\'s suppliers)</th><th>Tier 3 (origin)</th>').join('')}</tr>
${mats.map((m, i) => `<tr><td><b>${esc(m.name)}</b><div class="tiny muted">${Math.round(m.mass * 100)}% of mass · ${Math.round(m.co2 * 100)}% of raw-material CO₂e</div><div class="tiny muted">T2: ${esc(m.tier2)}<br>T3: ${esc(m.tier3)}</div></td>${cs.map(x => `<td>${cell(x.ch[i].t2, x.ch[i].t2 ? 'supplier chain described' : 'not disclosed')}</td><td>${cell(x.ch[i].t3, x.ch[i].t3why)}</td>`).join('')}</tr>`).join('')}</table>
<p class="tiny muted">Material shares are assumptions for a heavy-duty truck tyre (editable in <code>tools/make_data.py</code>) - replace them with the supplier's bill of materials or product LCA. Sustainalytics notes tyres hold roughly 20-40% natural rubber and that over 85% of natural rubber comes from smallholders.</p></div>
<div class="grid g2"><div class="card"><h3>Biggest blind spots (importance × not disclosed)</h3>${blind.map(b => `<div style="margin:8px 0"><div class="row"><b>${esc(b.m.name)}</b><span class="sp"></span><span class="small muted">blind-spot index ${b.b.toFixed(2)}</span></div>${bar(b.b, 0.3, b.b > .15 ? '#c0392b' : b.b > .08 ? '#e8710a' : '#1f8a4c')}</div>`).join('')}<p class="small muted">A material is a blind spot when it matters a lot to the tyre's footprint and none of the suppliers explains where it comes from.</p></div>
<div class="card"><h3>What this means for ${esc(buyerProfile().name)}</h3><ul class="small" style="padding-left:18px"><li>Only <b>natural rubber</b> gets any Tier 2/3 disclosure from these suppliers. Carbon black, synthetic rubber and steel - together <b>${Math.round(mats.filter(m => ['SR', 'CB', 'STEEL'].includes(m.id)).reduce((a, m) => a + m.co2, 0) * 100)}%</b> of the assumed raw-material footprint - are invisible beyond the tyre maker's own gate.</li><li>${esc(buyerProfile().name)}'s own Supplier ESG process stops at Tier 1 (it only 'encourages' cascading). The Code does ask suppliers to map the chain back to origin on request - this is the lever to use.</li><li>Practical ask for the award letter: supplier-specific product carbon footprints and a traceability roadmap for carbon black, synthetic rubber and steel cord.</li></ul></div></div>`;
}

/* =====================================================================================
   5. SCORECARD
   ===================================================================================== */
function vScore(C) {
  const cs = Object.values(C), tw = S.tierW, rank = [...cs].sort((a, b) => b.sc.score - a.sc.score);
  const rows = [1, 2, 3].map(t => CAT.filter(c => c.tier === t && c.scored).map(c => ({ c, w: S.W[c.id] ?? c.w })));
  return `<h2>ESG scorecard</h2><p class="lead">Each indicator is turned into a 0-100 score by a fixed rule (basis shown), then weighted by tier. The headline rating uses <b>${S.mode === 'lenient' ? 'performance on what is disclosed' : 'the strict view: anything not disclosed scores 0'}</b>. Coverage tells you how much of the framework the evidence actually reached.</p>
<div class="row" style="margin-bottom:12px"><label class="small"><input type="radio" name="md" ${S.mode === 'lenient' ? 'checked' : ''} onchange="set('mode','lenient')"> Performance on disclosed data</label><label class="small"><input type="radio" name="md" ${S.mode === 'strict' ? 'checked' : ''} onchange="set('mode','strict')"> Strict: missing = 0</label><span class="sp"></span><button class="btn sm" onclick="S.W={};S.tierW={1:40,2:35,3:25};save();render()">Reset weights</button></div>
<div class="grid g3">${cs.map((x, i) => `<div class="card" style="border-top:4px solid ${COL[i]}"><div class="row">${letter(x.sc.rating, true)}<div><div style="font-size:17px;font-weight:700">${esc(x.c.name)}</div><div class="kpil">${esc(x.sc.rating.name)} · rank ${rank.indexOf(x) + 1} of ${cs.length}</div></div><span class="sp"></span><div class="right"><div class="kpi">${Math.round(x.sc.score)}</div><div class="kpil">/ 100</div></div></div>
 <div class="row small" style="margin:8px 0 2px"><span>Disclosed-only <b>${x.sc.lenient == null ? '–' : Math.round(x.sc.lenient)}</b></span><span>Strict <b>${Math.round(x.sc.strict)}</b></span><span class="sp"></span><span class="chip ${x.sc.confidence === 'High' ? 'ok' : x.sc.confidence === 'Medium' ? 'warn' : 'bad'}">${x.sc.confidence} confidence · ${Math.round(x.sc.coverage * 100)}% covered</span></div>
 ${[1, 2, 3].map(t => { const T = x.sc.tiers[t], v = S.mode === 'lenient' ? (T.lenient ?? 0) : T.strict; return `<div style="margin:7px 0"><div class="row small"><span>${TIERS[t].short} <span class="muted">· ${Math.round(T.cov * 100)}% covered</span></span><span class="sp"></span><b>${Math.round(v)}</b></div>${bar(v, 100, COL[i])}</div>`; }).join('')}</div>`).join('')}</div>
<div class="card"><h3>Tier weights</h3><div class="grid g3">${[1, 2, 3].map(t => `<div><div class="row small"><span>${TIERS[t].name}</span><span class="sp"></span><b id="tw${t}">${tw[t]}</b></div><input type="range" min="0" max="80" value="${tw[t]}" oninput="$('#tw${t}').textContent=this.value" onchange="S.tierW[${t}]=+this.value;save();render()"><div class="tiny muted">${TIERS[t].blurb}</div></div>`).join('')}</div><p class="tiny muted">Tier 2 and 3 carry about 60% of a tyre's footprint but are least disclosed, so the default gives them 60% of the weight. Lower it to see the suppliers on Tier 1 alone.</p></div>
<div class="card"><h3>Indicator matrix</h3><table><tr><th>Tier</th><th>Indicator</th><th class="num">Weight</th><th>Why AL wants it</th>${cs.map((x, i) => `<th style="color:${COL[i]}">${esc(x.c.name)}</th>`).join('')}</tr>
${rows.flat().map(({ c, w }) => `<tr><td>${c.tier}</td><td>${esc(c.label)}<div class="tiny muted">${esc(c.group)}</div></td><td class="num"><input type="number" style="width:60px" value="${w}" onchange="S.W['${c.id}']=+this.value;save();render()"></td><td class="small">${reqBadge(c)} <span class="muted">${esc(c.req?.basis || '')}</span></td>
${cs.map(x => { const r = x.res[c.id]; let s = E.scoreInd(c, r); if (c.id === 't3_trace' && s != null && x.res.t3_trace_pct) s = s * Math.min(1, x.res.t3_trace_pct.value / 100); return `<td title="${esc(r?.ev?.note || r?.how || '')}">${scBadge(s)} <span class="small">${valText(c, r)}</span>${r?.conflict ? ' <span class="chip warn" title="Two figures in the same report disagree - the lower one is used">conflict</span>' : ''}${r?.derived ? ' <span class="chip acc" title="' + esc(r.how) + '">calculated</span>' : ''}</td>`; }).join('')}</tr>`).join('')}</table>
<p class="tiny muted">Basis: <span class="chip ok">source</span> stated in AL's own documents · <span class="chip acc">derived</span> derived from an AL target · <span class="chip warn">assumed</span> a scoring band we chose. Hover a value for the evidence note.</p></div>`;
}

/* =====================================================================================
   6. IMPACT ON THE BUYER
   ===================================================================================== */
const assumeFields = [['vehicles', 'Vehicles built a year', 'units'], ['tyres_per_vehicle', 'Tyres per vehicle', 'incl. spare'], ['kg_per_tyre', 'Average tyre weight', 'kg'], ['price_per_tyre', 'Average OEM price per tyre', '₹'], ['procurement_share_rev', 'Bought-in spend as share of revenue', 'fraction'], ['ef_base', 'Cradle-to-gate emission factor', 'kgCO₂e per kg tyre'], ['rm_share', 'Raw-material share of footprint', 'fraction'], ['mfg_share', 'Tyre-plant share of footprint', 'fraction'], ['sust_k', 'CO₂ cut per 1% sustainable material', 'fraction'], ['mfg_elec', 'Electricity share of plant energy', 'fraction'], ['veh_life_tco2', 'Lifetime use-phase CO₂e per vehicle', 'tCO₂e'], ['rr_ratio', 'Rolling-resistance cut needed for 1% fuel saving', 'x']];
function vImpact(C) {
  const cs = Object.values(C), a = A(), b = buyerProfile(), aw = C[S.award] || cs[0], share = S.share / 100, im = aw.im, p = pathOf(aw.c);
  const maxY = Math.max(...cs.map(x => x.im.cat1)) * 1.05, W = 720, H = 270, px = 46, py = 18, X = y => px + (y - 2026) / 22 * (W - px - 16), Y = v => H - 34 - v / maxY * (H - 34 - py);
  const line = (key, x) => x.im.series.map((s, i) => `${i ? 'L' : 'M'}${X(s.y).toFixed(1)},${Y(s[key]).toFixed(1)}`).join(' ');
  const chart = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:${W}px"><g stroke="#e3e8ee">${[0, .25, .5, .75, 1].map(f => `<line x1="${px}" x2="${W - 16}" y1="${Y(maxY * f)}" y2="${Y(maxY * f)}"/>`).join('')}</g>
  ${[2026, 2030, 2035, 2040, 2048].map(y => `<text x="${X(y)}" y="${H - 14}" font-size="11" text-anchor="middle" fill="#5b6b7a">FY${String(y).slice(2)}</text>`).join('')}${[0, .5, 1].map(f => `<text x="${px - 6}" y="${Y(maxY * f) + 4}" font-size="11" text-anchor="end" fill="#5b6b7a">${fmt(maxY * f / 1000)}k</text>`).join('')}
  <path d="${line('required', cs[0])}" fill="none" stroke="#17212b" stroke-width="2" stroke-dasharray="6 4"/>${cs.map((x, i) => `<path d="${line('supplier', x)}" fill="none" stroke="${COL[i]}" stroke-width="2.5"/>`).join('')}</svg>`;
  const rrOf = id => S.rr[id] || 0;
  return `<h2>What happens to ${esc(b.name)} if we choose each supplier</h2><p class="lead">Numbers below combine ${esc(b.name)}'s published baseline, each supplier's disclosed performance, and <b>illustrative purchase assumptions</b> (editable). Treat sizes as orders of magnitude; the differences between suppliers come from the evidence.</p>
<div class="callout warn"><b>Assumptions, not data</b>Vehicles, tyres per vehicle, tyre weight, price and emission factors are illustrative - no supplier or buyer publishes them. Anchors: a retreading LCA implies about 210 kg CO₂e per new truck tyre (≈3.7 kg per kg); an SAE study finds 1% fuel saving per 3.1% rolling-resistance cut. Change any value below and everything recalculates.</div>
<div class="grid g2"><div class="card"><h3>How important is the tyre category?</h3>
 <div class="grid g3"><div><div class="kpi">₹${fmt(im.spendCr)} cr</div><div class="kpil">tyre spend a year</div></div><div><div class="kpi">${(im.spendShareProc * 100).toFixed(1)}%</div><div class="kpil">of bought-in spend</div></div><div><div class="kpi">${fmt(im.tonnes)} t</div><div class="kpil">tyre mass a year</div></div></div>
 <h4>Does it pass Ashok Leyland's own "significant supplier" test?</h4><table class="small"><tr><td>Spend</td><td>${(im.spendShareProc * 100).toFixed(1)}% of bought-in spend - a top-10 category is plausible but needs AL's real spend ranking</td></tr><tr><td>Criticality</td><td><span class="chip ok">yes</span> safety-critical component, homologated</td></tr><tr><td>Non-substitutable</td><td><span class="chip warn">partly</span> few OEM-approved makers; switching needs validation</td></tr></table>
 <p class="small"><b>Focus level: ${im.spendShareProc > 0.04 ? 'High' : 'Medium'}</b>. Because tyres are significant, AL's own process requires a BRSR Core self-assessment and, for high-risk suppliers, an audit - and Tier 2/3 questions as above.</p></div>
 <div class="card"><h3>Award scenario</h3><div class="row"><label class="small">Award to <select onchange="set('award',this.value)">${cs.map(x => `<option value="${x.c.id}" ${x.c.id === aw.c.id ? 'selected' : ''}>${esc(x.c.name)}</option>`).join('')}</select></label><label class="small">Share of AL tyre volume <b id="shl">${S.share}%</b><input type="range" min="10" max="100" step="10" value="${S.share}" oninput="$('#shl').textContent=this.value+'%'" onchange="set('share',+this.value)"></label></div>
 <div class="grid g3" style="margin-top:10px"><div><div class="kpi">${fmt(im.cat1 * share)} t</div><div class="kpil">CO₂e a year (Cat 1) from this award</div></div><div><div class="kpi">${im.ef.toFixed(2)}</div><div class="kpil">kg CO₂e per kg tyre (base ${a.ef_base})</div></div><div><div class="kpi">${(im.cat1 * share / 161437 * 100).toFixed(0)}%</div><div class="kpil">of AL's currently reported Scope 3</div></div></div>
 ${im.flags.length ? `<p class="small" style="color:var(--warn)">⚠ ${im.flags.join('; ')}.</p>` : ''}</div></div>
<div class="grid g2"><div class="card"><h3>Does the supplier's pathway keep AL's net-zero ${a.nz_year} on track?</h3>${chart}<div class="legend small"><span><i style="background:#17212b"></i>AL required path (straight line to zero)</span>${cs.map((x, i) => `<span><i style="background:${COL[i]}"></i>${esc(x.c.name)}</span>`).join('')}</div>
 <table style="margin-top:8px"><tr><th>Supplier</th><th>Stated reduction</th><th class="num">Share of required FY35 cut delivered</th><th class="num">FY35 gap (t/yr)</th></tr>${cs.map((x, i) => { const pp = pathOf(x.c); return `<tr><td style="color:${COL[i]}"><b>${esc(x.c.name)}</b></td><td class="small"><input type="number" style="width:64px" value="${(pp.cut * 100).toFixed(1)}" step="0.5" onchange="S.path['${x.c.id}']=Object.assign(S.path['${x.c.id}']||{},{cut:+this.value/100});save();render()">% by FY<input type="number" style="width:84px" value="${pp.by}" onchange="S.path['${x.c.id}']=Object.assign(S.path['${x.c.id}']||{},{by:+this.value});save();render()"><div class="tiny muted">${esc(pp.basis)} - ${esc(pp.note)}</div></td><td class="num">${(x.im.delivered * 100).toFixed(0)}%</td><td class="num">${fmt(x.im.gap35 * share)}</td></tr>`; }).join('')}</table></div>
 <div class="card"><h3>Effect on AL's own targets (rules applied to evidence)</h3>${targetTable(cs, b)}</div></div>
<div class="grid g2"><div class="card"><h3>What happens to AL's ratings</h3><div class="grid g2"><div><div class="kpi">${(a.sust_risk_total).toFixed(1)}</div><div class="kpil">Sustainalytics ESG Risk today (low risk)</div></div><div><div class="kpi" style="color:${im.delta <= 0 ? 'var(--ok)' : 'var(--bad)'}">${im.delta > 0 ? '+' : ''}${im.delta.toFixed(3)}</div><div class="kpil">change if ${esc(aw.c.name)} is chosen (teaching model)</div></div></div>
 <table class="small" style="margin-top:8px"><tr><td>Share of AL's risk linked to supply chain (assumed ${(a.sc_share_of_risk * 100).toFixed(0)}%)</td><td class="num">${im.scRisk.toFixed(2)} pts</td></tr><tr><td>Tyre slice of that (spend share × ${a.tyre_risk_mult} for safety + nature exposure)</td><td class="num">${(im.slice * 100).toFixed(1)}% → ${im.tyreRisk.toFixed(2)} pts</td></tr><tr><td>Most the supplier's management quality could move it (±)</td><td class="num">${im.maxSwing.toFixed(2)} pts</td></tr></table>
 <p class="small"><b>Honest reading:</b> one category out of thousands of suppliers cannot move a headline rating. What changes is the <i>evidence AL can show</i>: Scope 3 Cat 1 coverage, value-chain assessment, deforestation due diligence. Those feed:</p>
 <ul class="small" style="padding-left:18px"><li><b>Sustainalytics</b> - supply-chain management and carbon (products and services) issues; tyres are a named deforestation exposure for the industry.</li><li><b>S&P CSA / MSCI / LSEG</b> - supply-chain and raw-material sourcing criteria; they reward supplier assessment coverage and traceability evidence.</li><li><b>CDP and BRSR Core</b> - Scope 3 Cat 1 completeness and value-chain assessment disclosure (AL: ${buyerProfile().facts.find(f => /Value-chain/.test(f.k))?.v ?? '–'}% assessed today).</li></ul></div>
 <div class="card"><h3>The bigger lever: use-phase (Cat 11)</h3><p class="small">AL's reported Scope 3 omits use of sold vehicles. At ${fmt(a.vehicles)} vehicles × ${a.veh_life_tco2} t each, one year's sales cause about <b>${fmt(im.cat11 / 1e6, 1)} Mt</b> CO₂e over their lives - so <b>every 1% of fuel saved is ${fmt(im.per1pct)} t</b>, several times the whole tyre Cat 1. Rolling resistance drives it: ${a.rr_ratio}% lower rolling resistance saves 1% fuel (SAE study).</p>
 <table><tr><th>Supplier</th><th>Rolling-resistance gain vs current tyre (%)</th><th class="num">Fuel saved</th><th class="num">CO₂e avoided / yr</th></tr>${cs.map((x, i) => `<tr><td style="color:${COL[i]}"><b>${esc(x.c.name)}</b></td><td><input type="number" value="${rrOf(x.c.id)}" step="1" onchange="S.rr['${x.c.id}']=+this.value;save();render()"></td><td class="num">${(rrOf(x.c.id) / a.rr_ratio).toFixed(1)}%</td><td class="num">${fmt(x.im.per1pct * rrOf(x.c.id) / a.rr_ratio * share)} t</td></tr>`).join('')}</table>
 <p class="small muted">None of the three suppliers' documents we read gives a comparable rolling-resistance figure, so the default is 0. Ask each for the EU tyre-label rolling-resistance class of the AL-fitted tyre size - it is the single most valuable data request.</p></div></div>
<details class="card"><summary>Edit assumptions</summary><div class="grid g3" style="margin-top:10px">${assumeFields.map(([k, l, u]) => `<div><label class="small">${l} <span class="muted">(${u})</span></label><br><input type="number" step="any" value="${a[k]}" onchange="S.A['${k}']=+this.value;save();render()"></div>`).join('')}</div><button class="btn sm" style="margin-top:10px" onclick="S.A={};S.path={};save();render()">Reset</button></details>`;
}
function targetTable(cs, b) {
  const st = (k, t) => `<div class="cell ${k}">${t}</div>`; const g = (x, id) => x.res[id];
  const rowsT = [
    ['Net zero 2048 - Cat 1 pathway', x => { const d = x.im.delivered; return st(d >= .8 ? 'ok' : d >= .4 ? 'warn' : 'bad', `${(d * 100).toFixed(0)}% of the FY35 cut AL needs`); }],
    ['100% significant suppliers assessed', x => { const r = g(x, 't1_rating'), a = g(x, 't2_assess'); return st(r && a ? 'ok' : r || a ? 'warn' : 'bad', r || a ? `Independent score${r ? ' ' + Math.round(r.value) : ''}${a ? ', ' + Math.round(a.value) + '% of its spend audited' : ''}. AL still runs its own BRSR Core self-assessment` : 'No independent evidence - AL must assess directly'); }],
    ['No deforestation in the chain', x => { const t = g(x, 't3_trace'), e = g(x, 't3_eudr'), s = t ? E.scoreInd(t.c, t) : 0; return st(s >= 60 && e && E.scoreInd(e.c, e) >= 60 ? 'ok' : t || e ? 'warn' : 'bad', `${t ? t.c.enum[t.value].l : 'No traceability depth stated'}${e ? '; ' + e.c.enum[e.value].l : ''}`); }],
    ['Scope 3 Cat 1 data AL can use', x => { const r = g(x, 't2_s3c1'); return st(r?.value === 'reported' ? 'ok' : r ? 'warn' : 'bad', r ? r.c.enum[r.value].l : 'Nothing - AL would use industry averages'); }],
    ['Zero waste to landfill (supplier plants)', x => { const r = g(x, 't1_landfill'); return st(!r ? 'gry' : r.value <= 2 ? 'ok' : r.value <= 10 ? 'warn' : 'bad', r ? `${r.value}% of its waste to landfill` : 'Not derivable'); }],
    ['Renewable energy (CoC s2; not RE100)', x => { const r = g(x, 't1_re'); return st(!r ? 'gry' : r.value >= 50 ? 'ok' : r.value >= 25 ? 'warn' : 'bad', r ? `${r.value}% renewable share of energy` : 'Not disclosed'); }],
  ];
  return `<table><tr><th>AL target / requirement</th>${cs.map((x, i) => `<th style="color:${COL[i]}">${esc(x.c.name)}</th>`).join('')}</tr>${rowsT.map(([n, f]) => `<tr><td class="small"><b>${n}</b></td>${cs.map(x => `<td>${f(x)}</td>`).join('')}</tr>`).join('')}</table><p class="tiny muted">Supplier renewable energy does not count towards AL's RE100 (that covers AL's own electricity); it counts towards AL's Scope 3 and supplier requirements.</p>`;
}

/* =====================================================================================
   7. DECISION (MCDM)
   ===================================================================================== */
const CRIT = [
  { id: 'esg', name: 'ESG performance', unit: '/100', type: 'b', note: 'Scorecard, disclosed-only basis' },
  { id: 'trans', name: 'Chain transparency', unit: '% covered', type: 'b', note: 'Share of the framework the reports evidence' },
  { id: 'path', name: 'Climate pathway fit', unit: '%', type: 'b', note: "Share of AL's FY35 Cat 1 cut the supplier's targets deliver" },
  { id: 'cat1', name: 'Embodied emissions', unit: 't CO₂e/yr', type: 'c', note: 'Cat 1 of the tyres bought' },
  { id: 'cost', name: 'Landed cost index', unit: 'index', type: 'c', note: 'HYPOTHETICAL - replace with quotes', hyp: true },
  { id: 'qual', name: 'Quality & delivery', unit: '1-5', type: 'b', note: 'HYPOTHETICAL - replace with AL vendor rating', hyp: true },
  { id: 'cap', name: 'Capacity & continuity', unit: '1-5', type: 'b', note: 'HYPOTHETICAL - replace with plant data', hyp: true },
];
const PRESETS = { balanced: { esg: 22, trans: 13, path: 15, cat1: 10, cost: 25, qual: 10, cap: 5 }, cost: { esg: 10, trans: 5, path: 5, cat1: 5, cost: 50, qual: 20, cap: 5 }, esg: { esg: 30, trans: 20, path: 20, cat1: 10, cost: 10, qual: 5, cap: 5 } };
const HYP_DEF = { cost: [100, 98, 95], qual: [4, 4, 4], cap: [4, 4, 4] };
function mcdmInputs(C) {
  const cs = Object.values(C), w = S.mw || PRESETS[S.preset], hyp = S.hyp || HYP_DEF;
  const vals = cs.map((x, i) => [x.perf, x.sc.coverage * 100, x.im.delivered * 100, x.im.cat1, hyp.cost[i] ?? 100, hyp.qual[i] ?? 3, hyp.cap[i] ?? 3]);
  return { cs, w: CRIT.map(c => w[c.id]), types: CRIT.map(c => c.type), vals, hyp };
}
function vDecide(C) {
  const { cs, w, types, vals, hyp } = mcdmInputs(C), ts = E.topsis(vals, w, types), ws = E.wsum(vals, w, types), rob = E.robustness(vals, w, types, 2000, 0.5);
  const order = cs.map((x, i) => i).sort((a, b) => ts[b] - ts[a]), lead = order[0], second = order[1];
  const flip = E.flipPrice(vals, w, types, 4, lead, 0.25), sw = w.reduce((a, b) => a + b, 0) || 1;
  const L = cs[lead], gapsC = L.gp.filter(g => g.level === 'Critical').slice(0, 4);
  const rankW = [...ws.keys()].sort((a, b) => ws[b] - ws[a]);
  return `<h2>Decision: multi-criteria ranking</h2><p class="lead">The ESG work becomes three criteria (performance, transparency, climate fit) next to emissions, cost, quality and capacity. TOPSIS ranks each supplier by how close it sits to the best possible and how far from the worst, after weighting. Weights are yours to set - the point is to make the trade-off visible, not hide it.</p>
<div class="callout warn"><b>Cost, quality and capacity are hypothetical</b>No public source gives what AL pays each tyre maker. The three hatched rows below are placeholders to be replaced with AL's quotes and vendor ratings. They change the result - which is the lesson.</div>
<div class="grid g2"><div class="card"><h3>Weights</h3><div class="row" style="margin-bottom:8px">${[['balanced', 'Balanced'], ['cost', 'Cost-led'], ['esg', 'ESG-led']].map(([k, t]) => `<button class="btn sm ${S.preset === k && !S.mw ? 'pri' : ''}" onclick="S.preset='${k}';S.mw=null;save();render()">${t}</button>`).join('')}</div>
 ${CRIT.map((c, i) => `<div style="margin:6px 0"><div class="row small"><span>${c.name} <span class="muted">(${c.type === 'b' ? 'higher is better' : 'lower is better'})</span></span><span class="sp"></span><b id="cw${c.id}">${w[i]}</b></div><input type="range" min="0" max="60" value="${w[i]}" oninput="$('#cw${c.id}').textContent=this.value" onchange="S.mw=Object.assign({},S.mw||PRESETS[S.preset],{${c.id}:+this.value});save();render()"></div>`).join('')}<div class="tiny muted">Weights are normalised, total now ${sw}. ESG-related criteria carry ${Math.round((w[0] + w[1] + w[2] + w[3]) / sw * 100)}% of the decision.</div></div>
 <div class="card"><h3>Inputs per supplier</h3><table><tr><th>Criterion</th>${cs.map((x, i) => `<th style="color:${COL[i]}">${esc(x.c.name)}</th>`).join('')}</tr>
 ${CRIT.map((c, ci) => `<tr class="${c.hyp ? 'hyp' : ''}"><td class="small"><b>${c.name}</b><div class="tiny muted">${c.note}</div></td>${cs.map((x, i) => `<td class="num">${c.hyp ? `<input type="number" step="any" style="width:70px" value="${vals[i][ci]}" onchange="setHyp('${c.id}',${i},+this.value)">` : fmt(vals[i][ci], ci === 3 ? 0 : 0)}</td>`).join('')}</tr>`).join('')}</table></div></div>
<div class="grid g2"><div class="card"><h3>Ranking</h3>${order.map((i, r) => `<div style="margin:10px 0"><div class="row"><span class="chip ${r === 0 ? 'ok' : ''}">#${r + 1}</span><b style="color:${COL[i]}">${esc(cs[i].c.name)}</b>${letter(cs[i].sc.rating)}<span class="sp"></span><span class="small muted">weighted-sum rank #${rankW.indexOf(i) + 1}</span><b>${ts[i].toFixed(3)}</b></div>${bar(ts[i], 1, COL[i])}</div>`).join('')}
 <h4>How stable is it? (2,000 random ±50% wobbles of the weights)</h4>${cs.map((x, i) => `<div class="row small"><span style="width:120px;color:${COL[i]}">${esc(x.c.name)}</span><div style="flex:1">${bar(rob[i], 1, COL[i])}</div><b style="width:44px;text-align:right">${Math.round(rob[i] * 100)}%</b></div>`).join('')}<div class="tiny muted">Share of draws in which the supplier ranks first.</div></div>
 <div class="card ${''}"><h3>Recommendation</h3><div class="row">${letter(L.sc.rating, true)}<div><div style="font-size:19px;font-weight:700">${esc(L.c.name)}</div><div class="kpil">ESG ${L.sc.rating.letter} · ${Math.round(L.perf)}/100 on disclosed data · ${Math.round(L.sc.coverage * 100)}% of the framework evidenced</div></div></div>
 <p class="small">It ranks first in ${Math.round(rob[lead] * 100)}% of weight scenarios${rob[lead] < 0.6 ? ' - a <b>close call</b>' : ''}; runner-up <b>${esc(cs[second].c.name)}</b>. ${flip ? `The lead holds until ${esc(L.c.name)}'s price index rises from ${vals[lead][4]} to about <b>${flip.toFixed(1)}</b> (${((flip / vals[lead][4] - 1) * 100).toFixed(1)}% more) - that is the premium AL would pay for its ESG position before switching.` : 'It stays first at any price tested.'}</p>
 <h4>Conditions to put in the award</h4><ul class="small" style="padding-left:18px">${gapsC.map(g => `<li>Disclose: ${esc(g.c.label)} (Tier ${g.c.tier})</li>`).join('') || '<li>No critical gaps.</li>'}<li>Supplier-specific product carbon footprint for AL-fitted tyres and rolling-resistance class</li><li>Annual BRSR Core value-chain data and a traceability roadmap for carbon black, synthetic rubber and steel cord</li></ul>
 <div class="row" style="margin-top:8px"><button class="btn sm" onclick="S.award='${L.c.id}';save();location.hash='#/impact'">See consequences →</button><button class="btn sm pri" onclick="memo()">Write decision memo (Groq)</button></div><div id="memo" class="small" style="white-space:pre-wrap;margin-top:10px"></div></div></div>`;
}
function setHyp(k, i, v) { S.hyp = S.hyp || JSON.parse(JSON.stringify(HYP_DEF)); S.hyp[k][i] = v; save(); render(); }
async function memo() {
  const { cs, w, types, vals } = mcdmInputs(_C || calc()), ts = E.topsis(vals, w, types); const el = $('#memo'); el.textContent = 'Writing…';
  const pack = cs.map((x, i) => ({ supplier: x.c.name, topsis: +ts[i].toFixed(3), esg_rating: x.sc.rating.letter, esg_score_disclosed_only: Math.round(x.perf), strict_score: Math.round(x.sc.strict), coverage_pct: Math.round(x.sc.coverage * 100), tier_scores_strict: [1, 2, 3].map(t => Math.round(x.sc.tiers[t].strict)), cat1_t_per_year: Math.round(x.im.cat1), net_zero_path_delivered_pct: Math.round(x.im.delivered * 100), critical_gaps: x.gp.filter(g => g.level === 'Critical').map(g => g.c.label), cost_index_hypothetical: vals[i][4] }));
  try { el.textContent = await ai(`You are a sustainable-procurement analyst writing for ${buyerProfile().name}'s sourcing committee. Use ONLY the JSON supplied. Write about 220 words in plain business English: recommendation, why, the biggest evidence gaps, what to demand in the award, and one caution. State that cost, quality and capacity inputs are hypothetical. Do not invent numbers.`, JSON.stringify(pack), 700); }
  catch (e) { el.textContent = e.message; }
}

/* =====================================================================================
   8. FRAMEWORK & SOURCES
   ===================================================================================== */
function vSources() {
  return `<h2>Framework & sources</h2><p class="lead">What the scorecard measures, why, and where each number or rule comes from.</p>
<div class="card"><h3>Requirement catalogue (${CAT.filter(c => c.scored).length} scored indicators)</h3><table><tr><th>Tier</th><th>Indicator</th><th class="num">Weight</th><th>Basis</th><th>Where to find it in a report</th></tr>${CAT.filter(c => c.scored).map(c => `<tr><td>${c.tier}</td><td>${esc(c.label)}</td><td class="num">${c.w}</td><td class="small">${reqBadge(c)} <b>${esc(c.req?.basis || '')}</b><div class="muted">${esc(c.req?.text || '')}</div></td><td class="small muted">${esc(c.where)}</td></tr>`).join('')}</table></div>
<div class="grid g2"><div class="card"><h3>Reference points for the assumptions</h3>${D.categories[S.cat].refs.map(r => `<p class="small"><a href="${esc(r.u)}" target="_blank" rel="noopener">${esc(r.t)}</a></p>`).join('')}</div>
<div class="card"><h3>Document library</h3>${companies().filter(c => [S.buyer, ...S.sup].includes(c.id)).map(c => `<h4>${esc(c.name)}</h4>${(c.docs || []).map(d => `<div class="small">${d.url ? `<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.title)}</a>` : esc(d.title)} <span class="muted">· ${esc(d.type)} · ${esc(d.fy)}</span></div>`).join('')}`).join('')}</div></div>
<div class="card"><h3>Limits to state in class</h3><ul class="small" style="padding-left:18px"><li>Supplier figures marked <i>research seed</i> were read through a summarising reader, partly, and are provisional until the agent verifies each against the PDF. Several enum values (assurance level, SBTi wording) are conservative where the text was incomplete.</li><li>CEAT's latest figures are FY24-25 (its FY26 report could not be retrieved) and one CDP value conflicts with another; the app uses the lower one and flags it.</li><li>Different boundaries and intensity bases across companies (global vs standalone, per tonne vs per ₹ crore) limit like-for-like comparison.</li><li>Cost, quality, capacity, purchase volumes and emission factors are illustrative. The rating bridge is a teaching model, not Sustainalytics' method.</li><li>Absence of disclosure is not proof of absence of practice - the gap list is a data request, not an accusation.</li></ul></div>`;
}

/* ---------------- boot ---------------- */
Object.assign(window, { S, set, save, render, openKey, toggleSup, openAdd, addCompany, runAgent, runAll, replay, uploadPdf, downloadGap, dataRequest, openManual, manualEnum, saveManual, rejectRow, setHyp, memo, toast, EF, PRESETS, $ });
(async function boot() {
  try { if (location.protocol === 'file:') throw 0; const r = await fetch('/api/health', { cache: 'no-store' }); if (r.ok) { SERVER = await r.json(); for (const c of companies()) { try { const ev = await fetch('/api/evidence?co=' + c.id).then(r => r.json()); if (ev && ev.evidence && ev.evidence.rows) window.AGENT[c.id] = ev; } catch { } } try { const cs = await fetch('/api/companies').then(r => r.json()); cs.filter(c => !D.companies.some(d => d.id === c.id)).forEach(c => { if (!S.extra.some(e => e.id === c.id)) S.extra.push(c); }); } catch { } } } catch { }
  try { for (const c of companies()) { const x = localStorage.getItem('esg_agent_' + c.id); if (x) window.AGENT[c.id] = JSON.parse(x); } } catch { }
  const v = (location.hash.match(/#\/(\w+)/) || [])[1]; if (v) S.view = v; render();
})();
