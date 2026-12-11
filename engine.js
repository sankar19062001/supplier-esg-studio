/* Supplier ESG Studio - calculation engine. Pure functions, no DOM. Works in the browser and in Node (tests).
   Principle: AI extracts evidence, THESE RULES calculate, a human approves. */
(function (root) {
  'use strict';
  const fyNum = (fy) => { const m = /(\d{2,4})/.exec(fy || ''); return m ? (+m[1] % 100) : 0; };
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const BANDS = [[80, 'A', 'Leader'], [65, 'B', 'Strong'], [50, 'C', 'Adequate'], [35, 'D', 'Weak'], [-1, 'E', 'High risk']];
  const band = (s) => { for (const [lo, l, n] of BANDS) if (s >= lo) return { letter: l, name: n }; return { letter: 'E', name: 'High risk' }; };

  /* ---------- evidence resolution ---------- */
  const rank = (r) => (r.verified ? 2 : r.method === 'manual' ? 1.5 : r.status === 'review' ? 0.5 : 1);
  function resolve(cat, rows, co, rejected) {
    const rej = rejected || {};
    const mine = rows.filter(r => r.co === co && r.status !== 'rejected' && !rej[r.id] && r.value !== null && r.value !== undefined);
    const by = {};
    mine.forEach(r => (by[r.ind] = by[r.ind] || []).push(r));
    const out = {}; const cmap = Object.fromEntries(cat.map(c => [c.id, c]));
    for (const id in by) {
      const c = cmap[id]; if (!c) continue;
      const list = by[id].slice().sort((a, b) => rank(b) - rank(a) || fyNum(b.fy) - fyNum(a.fy) || (a.alt ? 1 : 0) - (b.alt ? 1 : 0));
      const top = list[0], same = list.filter(r => rank(r) === rank(top) && r.fy === top.fy);
      let pick = top, conflict = null;
      const vals = [...new Set(same.map(r => String(r.value)))];
      if (vals.length > 1) { // conservative pick on conflict
        conflict = same.map(r => ({ v: r.value, doc: r.doc, loc: r.loc }));
        if (c.kind === 'enum') pick = same.slice().sort((a, b) => (c.enum[a.value]?.s ?? 0) - (c.enum[b.value]?.s ?? 0))[0];
        else pick = same.slice().sort((a, b) => c.better === 'lower' ? b.value - a.value : a.value - b.value)[0];
      }
      out[id] = { c, value: pick.value, unit: pick.unit, fy: pick.fy, ev: pick, all: list, conflict, derived: false };
    }
    // derivations (rules calculate): ratios and counts from raw inputs
    for (const c of cat) {
      if (!c.derive || out[c.id]) continue;
      const d = c.derive;
      if (d.count) {
        const n = d.count.filter(k => out[k] && out[k].value === true).length;
        out[c.id] = { c, value: n, unit: c.unit, fy: 'derived', ev: null, all: [], conflict: null, derived: true, how: `${n} of ${d.count.length} materials have a disclosed supplier chain`, inputs: d.count.filter(k => out[k]) };
      } else if (out[d.num] && out[d.den] && +out[d.den].value) {
        const v = out[d.num].value / out[d.den].value * (d.mult || 1);
        out[c.id] = { c, value: Math.round(v * 100) / 100, unit: c.unit, fy: out[d.num].fy, ev: null, all: [], conflict: null, derived: true, how: `${d.num} / ${d.den}${d.mult ? ' x ' + d.mult : ''} = ${out[d.num].value} / ${out[d.den].value}`, inputs: [d.num, d.den] };
      }
    }
    return out;
  }

  /* ---------- scoring ---------- */
  function scoreInd(c, r) {
    if (!r) return null;
    const v = r.value;
    if (c.kind === 'enum') { const e = c.enum[v]; return e ? e.s : null; }
    if (c.kind === 'bool') return v ? 100 : 0;
    if (!c.scale || typeof v !== 'number') return null;
    const { best, worst } = c.scale; let s = (v - worst) / (best - worst) * 100; s = clamp(s, 0, 100);
    return s;
  }
  function scoreCompany(cat, res, opts) {
    opts = opts || {}; const W = opts.weights || {}, TW = opts.tierW || { 1: 40, 2: 35, 3: 25 };
    const tiers = {};
    [1, 2, 3].forEach(t => tiers[t] = { rows: [], wAll: 0, wHave: 0, sumStrict: 0, sumHave: 0 });
    cat.filter(c => c.scored).forEach(c => {
      const w = W[c.id] ?? c.w, r = res[c.id]; let s = scoreInd(c, r);
      if (c.id === 't3_trace' && s !== null && res.t3_trace_pct) s = s * clamp(res.t3_trace_pct.value / 100, 0, 1);
      const T = tiers[c.tier]; T.wAll += w;
      if (s !== null) { T.wHave += w; T.sumHave += w * s; T.sumStrict += w * s; }
      T.rows.push({ c, w, s, r });
    });
    let oS = 0, oL = 0, tw = 0, twHave = 0, cov = 0;
    [1, 2, 3].forEach(t => {
      const T = tiers[t]; T.strict = T.wAll ? T.sumStrict / T.wAll : 0; T.lenient = T.wHave ? T.sumHave / T.wHave : null; T.cov = T.wAll ? T.wHave / T.wAll : 0;
      const w = TW[t] ?? 0; tw += w; oS += w * T.strict; cov += w * T.cov;
      if (T.lenient !== null) { oL += w * T.lenient; twHave += w; }
    });
    const strict = tw ? oS / tw : 0, lenient = twHave ? oL / twHave : null, coverage = tw ? cov / tw : 0;
    const used = opts.mode === 'lenient' && lenient !== null ? lenient : strict;
    return { tiers, strict, lenient, coverage, score: used, rating: band(used), confidence: coverage >= 0.75 ? 'High' : coverage >= 0.5 ? 'Medium' : 'Low' };
  }

  /* ---------- gaps ---------- */
  function gaps(cat, res) {
    const feeds = new Set(); cat.forEach(c => { if (c.derive && res[c.id]) [c.derive.num, c.derive.den, ...(c.derive.count || [])].forEach(k => k && feeds.add(k)); });
    return cat.filter(c => !res[c.id] && !feeds.has(c.id)).map(c => {
      const sev = (c.scored ? c.w : 3) * (c.tier === 1 ? 1 : 1.15);
      return { c, severity: Math.round(sev * 10) / 10, level: c.scored ? (c.w >= 15 ? 'Critical' : 'Important') : 'Context' };
    }).sort((a, b) => b.severity - a.severity);
  }

  /* ---------- chain map: disclosure per material per tier ---------- */
  function chain(catCat, res) {
    const mats = catCat.materials, out = [];
    const tierDisc = (id) => { // 0, .5, 1
      const r = res[id]; if (!r) return 0; return 1;
    };
    mats.forEach(m => {
      const key = 't2_src_' + m.id.toLowerCase();
      const t2 = res[key] ? 1 : (m.id === 'NR' && (res.t2_nrpol || res.t2_map) ? 1 : 0);
      let t3 = 0, t3why = 'Nothing disclosed on origin of this material.';
      if (m.id === 'NR') {
        const s = res.t3_trace ? scoreInd(res.t3_trace.c, res.t3_trace) : null;
        t3 = s === null ? 0 : s >= 85 ? 1 : s >= 20 ? 0.5 : 0;
        t3why = res.t3_trace ? res.t3_trace.c.enum[res.t3_trace.value].l : 'No traceability depth disclosed.';
      } else if (res.t3_feedstock && (res.t3_feedstock.value === 'disclosed' || res.t3_feedstock.value === 'partial')) { t3 = res.t3_feedstock.value === 'disclosed' ? 1 : 0.5; t3why = res.t3_feedstock.c.enum[res.t3_feedstock.value].l; }
      const importance = (m.mass + m.co2) / 2;
      out.push({ m, t2, t3, t3why, importance, blind: importance * (1 - (t2 + t3) / 2) });
    });
    return out;
  }

  /* ---------- impact on the buyer ---------- */
  function impact(A, res, ratingScore, path) {
    const tyres = A.vehicles * A.tyres_per_vehicle, tonnes = tyres * A.kg_per_tyre / 1000;
    const spendCr = tyres * A.price_per_tyre / 1e7;
    const revCr = A.revenue_cr, procCr = revCr * A.procurement_share_rev;
    const sust = res.t2_sust ? res.t2_sust.value : 0, re = res.t1_re ? res.t1_re.value : 0;
    const other = 1 - A.rm_share - A.mfg_share;
    const factor = A.rm_share * (1 - A.sust_k * sust / 100) + A.mfg_share * (1 - A.mfg_elec * re / 100) + other;
    const ef = A.ef_base * factor;
    const cat1 = tonnes * ef; // tCO2e per year (tonnes x kg/kg = t)
    const flags = []; if (!res.t2_sust) flags.push('sustainable-material share not disclosed -> 0% assumed'); if (!res.t1_re) flags.push('renewable share not disclosed -> 0% assumed');
    const cut = path ? path.cut : 0, by = path ? path.by : 2035;
    const rem = (y) => 1 - cut * clamp((y - 2026) / Math.max(1, by - 2026), 0, 1);
    const req = (y) => clamp(1 - (y - 2026) / (A.nz_year - 2026), 0, 1);
    const years = []; for (let y = 2026; y <= 2048; y++) years.push(y);
    const series = years.map(y => ({ y, supplier: cat1 * rem(y), required: cat1 * req(y) }));
    const gap35 = cat1 * (rem(2035) - req(2035));
    const delivered = (1 - rem(2035)) / Math.max(1e-9, 1 - req(2035));
    // rating bridge (teaching model)
    const scRisk = A.sust_risk_total * A.sc_share_of_risk, slice = Math.min(1, spendCr / procCr * A.tyre_risk_mult), tyreRisk = scRisk * slice;
    const q0 = A.q0 ?? 0.4, q = ratingScore / 100, delta = -tyreRisk * A.mgmt_gain * (q - q0) / (1 - q0), maxSwing = tyreRisk * A.mgmt_gain;
    // use phase (Cat 11) sensitivity
    const cat11 = A.vehicles * A.veh_life_tco2, per1pct = cat11 * 0.01;
    return { tyres, tonnes, spendCr, spendShareRev: spendCr / revCr, spendShareProc: spendCr / procCr, factor, ef, cat1, flags, series, gap35, delivered, rem35: rem(2035), scRisk, slice, tyreRisk, delta, maxSwing, cat11, per1pct, rrFuelPerRR: 1 / A.rr_ratio };
  }

  /* ---------- MCDM ---------- */
  function topsis(vals, w, types) { // vals[a][c]; types 'b' benefit / 'c' cost
    const n = vals.length, m = w.length; const sw = w.reduce((a, b) => a + b, 0) || 1; const ww = w.map(x => x / sw);
    const norm = Array.from({ length: m }, (_, j) => Math.sqrt(vals.reduce((a, r) => a + r[j] * r[j], 0)) || 1);
    const V = vals.map(r => r.map((x, j) => x / norm[j] * ww[j]));
    const best = [], worst = [];
    for (let j = 0; j < m; j++) { const col = V.map(r => r[j]); const mx = Math.max(...col), mn = Math.min(...col); best[j] = types[j] === 'b' ? mx : mn; worst[j] = types[j] === 'b' ? mn : mx; }
    return V.map(r => { const dp = Math.sqrt(r.reduce((a, x, j) => a + (x - best[j]) ** 2, 0)), dn = Math.sqrt(r.reduce((a, x, j) => a + (x - worst[j]) ** 2, 0)); return dp + dn ? dn / (dp + dn) : 0; });
  }
  function wsum(vals, w, types) { // min-max normalised weighted sum
    const sw = w.reduce((a, b) => a + b, 0) || 1; const m = w.length;
    const nz = vals.map(r => r.slice());
    for (let j = 0; j < m; j++) { const col = vals.map(r => r[j]); const mx = Math.max(...col), mn = Math.min(...col); vals.forEach((r, i) => { nz[i][j] = mx === mn ? 1 : types[j] === 'b' ? (r[j] - mn) / (mx - mn) : (mx - r[j]) / (mx - mn); }); }
    return nz.map(r => r.reduce((a, x, j) => a + x * w[j] / sw, 0));
  }
  function rng(seed) { let s = seed >>> 0; return () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ t >>> 15, t | 1); t ^= t + Math.imul(t ^ t >>> 7, t | 61); return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  function robustness(vals, w, types, n, spread) { // how often each alternative ranks first when weights wobble
    const r = rng(42), wins = vals.map(() => 0); spread = spread ?? 0.5;
    for (let i = 0; i < n; i++) { const ww = w.map(x => x * (1 + (r() * 2 - 1) * spread)); const s = topsis(vals, ww, types); let b = 0; s.forEach((x, k) => { if (x > s[b]) b = k; }); wins[b]++; }
    return wins.map(x => x / n);
  }
  function flipPrice(vals, w, types, costCol, alt, step) { // price index at which `alt` stops being first
    const base = vals.map(r => r.slice()); step = step || 0.25; let v = base[alt][costCol];
    for (let k = 0; k < 400; k++) { base[alt][costCol] = v; const s = topsis(base, w, types); let b = 0; s.forEach((x, i) => { if (x > s[b]) b = i; }); if (b !== alt) return v; v += step; }
    return null;
  }

  const api = { fyNum, clamp, band, BANDS, resolve, scoreInd, scoreCompany, gaps, chain, impact, topsis, wsum, robustness, flipPrice };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Engine = api;
})(typeof window !== 'undefined' ? window : globalThis);
