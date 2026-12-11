#!/usr/bin/env python3
"""
Supplier ESG Studio - evidence agent.

    discover  ->  download  ->  read  ->  extract (Groq)  ->  verify  ->  gaps  ->  write

* discover : official-document directory (data/companies.json) + crawl of the company's sustainability
             pages for PDF links + optional web search. Files you drop into data/reports/<company>/ are
             picked up too (this is the "I could not download it, please add it" path).
* download : fetches PDFs, checks they really are PDFs, stores them with a SHA-256.
* read     : pypdf (falls back to pdftotext) -> page texts, cached.
* extract  : Groq model (default openai/gpt-oss-120b, auto-fallback) pulls indicator values + a VERBATIM quote.
* verify   : rules - the quote must exist on the page and the number must appear in the quote. Anything
             else is rejected. This is what stops a language model from inventing figures.
* gaps     : every catalogue indicator with no verified evidence becomes a gap with where-to-look advice.

Pure standard library except pypdf (pip install pypdf). Set GROQ_API_KEY.
"""
import os, sys, re, json, time, hashlib, threading, subprocess, html, argparse, urllib.request, urllib.parse, urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('STUDIO_DATA') or os.path.join(ROOT, 'data')
REPORTS, OUT, CACHE = (os.path.join(DATA, d) for d in ('reports', 'agent_output', 'cache'))
GROQ_BASE = os.environ.get('GROQ_BASE', 'https://api.groq.com/openai/v1').rstrip('/')
TPM = int(os.environ.get('GROQ_TPM', '7000'))
MODEL_PREF = ['openai/gpt-oss-120b', 'llama-3.3-70b-versatile', 'openai/gpt-oss-20b', 'qwen/qwen3.8-27b', 'llama-3.1-8b-instant']
NOT_TEXT = re.compile(r'whisper|guard|safeguard|orpheus|tts|embed|playai', re.I)
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
MAX_PDF = 150 * 1024 * 1024

# ------------------------------------------------------------------ data helpers
def load_bundle():
    b = json.load(open(os.path.join(ROOT, 'data', 'bundle.json')))
    up = os.path.join(DATA, 'companies.user.json')
    if os.path.exists(up):
        b['companies'] += [c for c in json.load(open(up)) if c['id'] not in {x['id'] for x in b['companies']}]
    return b

def get_company(b, cid):
    for c in b['companies']:
        if c['id'] == cid: return c
    raise KeyError('unknown company ' + cid)

def mkdir(*p):
    d = os.path.join(*p); os.makedirs(d, exist_ok=True); return d

class Run:
    """Collects a human-readable log + stage status so the UI can replay it."""
    def __init__(self, cid):
        self.cid, self.log_, self.stages, self.state, self.t0 = cid, [], {}, 'running', time.time()
        self.lock = threading.Lock()
    def log(self, msg, level='info', stage=None):
        with self.lock:
            self.log_.append({'t': round(time.time() - self.t0, 1), 'level': level, 'stage': stage, 'msg': msg})
        print(f'[{self.cid}] {msg}', flush=True)
    def stage(self, name, status):
        with self.lock: self.stages[name] = status

# ------------------------------------------------------------------ HTTP
def fetch(url, timeout=60, maxbytes=MAX_PDF, headers=None):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'en-IN,en;q=0.9', **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(maxbytes + 1)
            if len(body) > maxbytes: return r.status, r.headers.get('Content-Type', ''), None, 'file larger than %d MB' % (maxbytes // 1048576)
            return r.status, r.headers.get('Content-Type', ''), body, ''
    except urllib.error.HTTPError as e:
        return e.code, '', None, f'HTTP {e.code} {e.reason}'
    except Exception as e:
        return 0, '', None, f'{type(e).__name__}: {e}'

# ------------------------------------------------------------------ discover
KW = re.compile(r'sustainab|brsr|esg|integrated|annual.?report|cdp|policy|code.?of.?conduct|supplier|rubber|assurance|databook|materiality|responsib', re.I)
NOISE = re.compile(r'quarter|result|presentation|newspaper|notice|agm|proxy|dividend|shareholding|transcript|press|earnings|intimation|schedule|form\s?\d', re.I)

def guess_type(s):
    s = s.lower()
    if 'brsr' in s and 'assur' not in s: return 'brsr'
    if 'assur' in s: return 'assurance'
    if 'cdp' in s: return 'cdp'
    if re.search(r'polic|code.?of.?conduct|process', s): return 'policy'
    return 'sr'

def doc_id(cid, name):
    return cid + '_' + re.sub(r'[^a-z0-9]+', '_', name.lower())[:28].strip('_')

def discover(b, co, run, search=True):
    docs = [dict(d) for d in co.get('docs', [])]; known = {d['url'] for d in docs if d.get('url')}
    # 1) files already on disk (manual drops)
    folder = mkdir(REPORTS, co['id']); ids = {d['id'] for d in docs}
    for f in sorted(os.listdir(folder)):
        if f.lower().endswith('.pdf') and os.path.splitext(f)[0] not in ids:
            did = os.path.splitext(f)[0]
            docs.append({'id': did, 'title': f, 'type': guess_type(f), 'fy': (re.search(r'(?:FY|20)(\d{2})', f) and 'FY' + re.search(r'(?:FY|20)(\d{2})', f).group(1)) or '', 'url': '', 'expect': [1, 2, 3], 'status': 'manual-file', 'note': 'Found in the reports folder'})
            run.log(f'Found a manually added file: {f}', stage='discover')
    # 2) crawl the sustainability pages for PDFs
    added = 0
    for page in co.get('pages', []):
        st, ct, body, err = fetch(page, timeout=30, maxbytes=4_000_000)
        if body is None: run.log(f'Could not open {page} ({err}) - continuing with the directory.', 'warn', 'discover'); continue
        txt = body.decode('utf-8', 'ignore')
        for m in re.finditer(r'href=["\']([^"\']+\.pdf[^"\']*)["\'][^>]*>(.*?)</a>', txt, re.I | re.S):
            u = urllib.parse.urljoin(page, html.unescape(m.group(1))); label = re.sub(r'<[^>]+>|\s+', ' ', m.group(2)).strip()
            if u in known or NOISE.search(u + ' ' + label) or not KW.search(u + ' ' + label): continue
            known.add(u); added += 1
            if added > 8: break
            docs.append({'id': doc_id(co['id'], os.path.basename(urllib.parse.urlparse(u).path)), 'title': label or os.path.basename(u), 'type': guess_type(u + ' ' + label), 'fy': '', 'url': u, 'expect': [1, 2, 3], 'status': 'crawled', 'note': 'Found by crawling ' + page})
    if added: run.log(f'Crawl found {added} extra PDF link(s).', stage='discover')
    # 3) web search fallback if the directory is thin (best effort; many networks block it)
    live = [d for d in docs if d['url'] or d['status'] == 'manual-file']
    if search and len(live) < 3:
        for q in (f"{co['legal']} BRSR sustainability report pdf", f"{co['name']} supplier code of conduct pdf"):
            try:
                req = urllib.request.Request('https://html.duckduckgo.com/html/', data=urllib.parse.urlencode({'q': q}).encode(), headers={'User-Agent': UA})
                res = urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'ignore')
                for m in re.finditer(r'uddg=([^"&]+)', res):
                    u = urllib.parse.unquote(m.group(1))
                    if u.lower().split('?')[0].endswith('.pdf') and u not in known and not NOISE.search(u):
                        known.add(u); docs.append({'id': doc_id(co['id'], os.path.basename(u.split('?')[0])), 'title': os.path.basename(u.split('?')[0]), 'type': guess_type(u), 'fy': '', 'url': u, 'expect': [1, 2, 3], 'status': 'searched', 'note': 'Found by web search: ' + q})
                        run.log(f'Search found {u}', stage='discover')
            except Exception as e:
                run.log(f'Web search unavailable ({type(e).__name__}) - skipping.', 'warn', 'discover'); break
    run.log(f"{len(docs)} candidate document(s) for {co['name']}: " + ', '.join(f"{d['id']}" for d in docs), stage='discover')
    return docs

# ------------------------------------------------------------------ download
def download(co, d, run, force=False):
    folder = mkdir(REPORTS, co['id']); path = os.path.join(folder, d['id'] + '.pdf')
    rec = {'id': d['id'], 'title': d['title'], 'type': d['type'], 'fy': d['fy'], 'url': d['url'], 'path': path, 'status': 'failed', 'reason': '', 'bytes': 0, 'sha256': ''}
    if os.path.exists(path) and os.path.getsize(path) > 5000 and not force:
        rec.update(status='cached', bytes=os.path.getsize(path)); run.log(f"Using stored copy of {d['id']} ({rec['bytes'] // 1024} KB).", stage='download')
    elif not d['url']:
        rec['reason'] = d.get('note') or 'No URL known - please add the PDF manually.'; run.log(f"{d['id']}: {rec['reason']}", 'warn', 'download'); return rec
    else:
        run.log(f"Downloading {d['url']}", stage='download')
        st, ct, body, err = fetch(d['url'], headers={'Referer': co.get('site', '')})
        if body is None: rec['reason'] = err; run.log(f"FAILED {d['id']}: {err}", 'warn', 'download'); return rec
        if not body[:1024].lstrip().startswith(b'%PDF'):
            rec['reason'] = 'Server returned a web page, not a PDF (probably a bot block or login wall).'; run.log(f"FAILED {d['id']}: {rec['reason']}", 'warn', 'download'); return rec
        open(path, 'wb').write(body); rec.update(status='downloaded', bytes=len(body)); run.log(f"Saved {d['id']} ({len(body) // 1024} KB).", 'ok', 'download')
    rec['sha256'] = hashlib.sha256(open(path, 'rb').read()).hexdigest()
    return rec

# ------------------------------------------------------------------ read
def read_pages(rec, run):
    key = os.path.join(mkdir(CACHE, os.path.basename(os.path.dirname(rec['path']))), rec['sha256'][:16] + '.json')
    if os.path.exists(key): return json.load(open(key))
    pages = []
    try:
        from pypdf import PdfReader
        rd = PdfReader(rec['path']); pages = [(p.extract_text() or '') for p in rd.pages]
    except Exception as e:
        run.log(f"pypdf could not read {rec['id']} ({type(e).__name__}); trying pdftotext.", 'warn', 'read')
    if sum(len(p) for p in pages) < 300 * max(1, len(pages)) * 0.05:
        try:
            out = subprocess.run(['pdftotext', '-layout', rec['path'], '-'], capture_output=True, timeout=300).stdout.decode('utf-8', 'ignore')
            alt = out.split('\f'); pages = alt if sum(len(p) for p in alt) > sum(len(p) for p in pages) else pages
        except Exception: pass
    if sum(len(p) for p in pages) < 200: run.log(f"{rec['id']}: almost no text found - probably a scanned PDF (OCR needed).", 'warn', 'read')
    json.dump(pages, open(key, 'w')); return pages

# ------------------------------------------------------------------ page selection
def kw_of(inds):
    ws = set()
    for c in inds: ws |= {w for w in re.findall(r'[a-z0-9]{4,}', (c.get('find', '') + ' ' + c.get('label', '')).lower())}
    return ws - {'total', 'percentage', 'number', 'share', 'with', 'from', 'that', 'this'}

def select_pages(pages, inds, budget):
    kws = kw_of(inds); scored = []
    for i, t in enumerate(pages):
        low = t.lower(); hits = sum(1 for w in kws if w in low); nums = len(re.findall(r'\d[\d,\.]{2,}', t))
        scored.append((hits * 2 + min(nums, 40) / 10.0, i))
    chosen, used = [], 0
    for sc, i in sorted(scored, reverse=True):
        if sc < 3: break
        L = min(len(pages[i]), 4200)
        if used + L > budget: continue
        chosen.append(i); used += L
    chosen.sort()
    return chosen, '\n'.join(f'[[PAGE {i + 1}]]\n{pages[i][:4200]}' for i in chosen)

# ------------------------------------------------------------------ Groq
_G = {'model': os.environ.get('GROQ_MODEL', ''), 'log': [], 'lock': threading.Lock(), 'calls': 0, 'tokens': 0}

def _post(path, body, key):
    req = urllib.request.Request(GROQ_BASE + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key, 'User-Agent': 'supplier-esg-studio/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=180) as r: return r.status, json.loads(r.read()), r.headers
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read())
        except Exception: j = {}
        return e.code, j, e.headers

def pick_model(key, bad=None):
    req = urllib.request.Request(GROQ_BASE + '/models', headers={'Authorization': 'Bearer ' + key, 'User-Agent': 'supplier-esg-studio/1.0'})
    ids = [m['id'] for m in json.loads(urllib.request.urlopen(req, timeout=30).read()).get('data', []) if m.get('active', True) and not NOT_TEXT.search(m['id']) and m['id'] != bad]
    for p in MODEL_PREF:
        if p in ids: return p
    if ids: return sorted(ids)[0]
    raise RuntimeError('No text model available to this API key.')

def groq_json(system, user, run, max_tokens=2500, key=None):
    key = key or os.environ.get('GROQ_API_KEY')
    if not key: raise RuntimeError('GROQ_API_KEY is not set.')
    if not _G['model']: _G['model'] = pick_model(key); run.log(f"Using Groq model {_G['model']}.", stage='extract')
    est = (len(system) + len(user)) // 3 + max_tokens; opts = {'json': True, 'reason': True}; switched = False
    for attempt in range(6):
        while True:  # rolling-minute token pacing
            with _G['lock']:
                now = time.time(); _G['log'] = [e for e in _G['log'] if now - e[0] < 60]
                used = sum(e[1] for e in _G['log'])
                if not _G['log'] or used + est <= TPM: ent = [now, est]; _G['log'].append(ent); break
                wait = _G['log'][0][0] + 61 - now
            run.log(f'Pausing {int(wait)}s to stay inside the per-minute token limit.', stage='extract'); time.sleep(max(1, wait))
        body = {'model': _G['model'], 'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}], 'temperature': 0, 'max_completion_tokens': max_tokens}
        if opts['json']: body['response_format'] = {'type': 'json_object'}
        if 'gpt-oss' in _G['model'] and opts['reason']: body['reasoning_effort'] = 'low'
        st, j, hd = _post('/chat/completions', body, key)
        if st == 200:
            ent[1] = (j.get('usage') or {}).get('total_tokens', est); _G['calls'] += 1; _G['tokens'] += ent[1]
            txt = re.sub(r'<think>[\s\S]*?</think>', '', j['choices'][0]['message'].get('content') or '').strip()
            return parse_json(txt)
        with _G['lock']: _G['log'].remove(ent)
        msg = (j.get('error') or {}).get('message', f'HTTP {st}')
        if st == 429:
            ra = float(hd.get('retry-after') or 0)
            if ra > 90: raise RuntimeError(msg + ' (daily limit - try again later)')
            run.log(f'Groq rate limit - waiting {max(ra, 12 * (attempt + 1)):.0f}s.', 'warn', 'extract'); time.sleep(max(ra, 12 * (attempt + 1))); continue
        if st in (401, 403): raise RuntimeError(f'Groq rejected the key ({st}). {msg}')
        if st == 404 or re.search(r'model_not_found|decommission|no longer|does not exist', msg, re.I):
            if switched: raise RuntimeError(msg)
            old = _G['model']; _G['model'] = pick_model(key, old); switched = True; run.log(f'Model {old} unavailable - switched to {_G["model"]}.', 'warn', 'extract'); continue
        if st == 400 and re.search(r'json_validate|response_format|reasoning', msg, re.I):
            if 'reasoning' in msg.lower(): opts['reason'] = False
            else: opts['json'] = False
            continue
        raise RuntimeError(msg)
    raise RuntimeError('Groq kept failing after several attempts.')

def parse_json(t):
    t = re.sub(r'^```(?:json)?|```\s*$', '', t.strip(), flags=re.M).strip()
    try: return json.loads(t)
    except Exception:
        a, z = t.find('{'), t.rfind('}')
        if a >= 0 and z > a: return json.loads(t[a:z + 1])
        raise ValueError('model did not return JSON')

SYSTEM = ("You are an ESG data extraction engine. You read excerpts of a company report and return ONLY JSON. "
          "Rules: use only the supplied TEXT; never calculate, estimate or infer; if an indicator is not stated, leave it out. "
          "For every finding copy a short VERBATIM quote (max 220 characters) that contains the figure or statement, exactly as printed. "
          "Give the page from the nearest [[PAGE n]] marker above the quote. Percentages: number only (21.3 not '21.3%'). "
          "Numbers: as printed, without thousands separators. For 'enum' indicators choose exactly one allowed key. For 'bool' indicators return true only if the text clearly discloses it. "
          "fy: fiscal year the figure belongs to, e.g. FY26 for 2025-26. Prefer the latest year in the document. Do not report targets as current values. "
          'Return {"findings":[{"id":"...","value":...,"unit":"...","fy":"FY26","page":12,"quote":"...","confidence":0.0-1.0}]}.')

def spec_line(c):
    extra = ''
    if c.get('enum'): extra = ' allowed: ' + '; '.join(f"{k} = {v['l']}" for k, v in c['enum'].items())
    return f"- id={c['id']} | {c['label']} | kind={c['kind']} | unit={c.get('unit', '')} |{extra} hint: {c.get('find', '')}"

# ------------------------------------------------------------------ verify
def nstr(s): return re.sub(r'[^a-z0-9.%]+', '', (s or '').lower())

def numbers_in(s):
    out = []
    for m in re.findall(r'-?\d[\d,]*\.?\d*', s or ''):
        try: out.append(float(m.replace(',', '')))
        except ValueError: pass
    return out

def verify(f, c, pages):
    """Returns (status, page, reason). status: verified | review | unverified"""
    q = (f.get('quote') or '').strip()
    if len(q) < 8: return 'unverified', f.get('page'), 'no quote supplied'
    nq = nstr(q); page = None
    p0 = f.get('page')
    if isinstance(p0, int) and 1 <= p0 <= len(pages) and nq in nstr(pages[p0 - 1]): page = p0
    else:
        for i, t in enumerate(pages):
            if nq in nstr(t): page = i + 1; break
    if page is None: return 'unverified', p0, 'quote not found in the document'
    v = f.get('value')
    if c['kind'] in ('num', 'pct'):
        try: v = float(re.sub(r'[^0-9.\-]', '', str(v)))
        except Exception: return 'unverified', page, 'value is not a number'
        if not any(abs(n - v) <= max(1e-6, abs(v) * 1e-6) for n in numbers_in(q)): return 'review', page, 'number not found inside the quote'
    elif c['kind'] == 'enum' and v not in c.get('enum', {}): return 'unverified', page, 'value not an allowed option'
    conf = f.get('confidence'); conf = conf if isinstance(conf, (int, float)) else 0.6
    return ('verified' if conf >= 0.5 else 'review'), page, ''

# ------------------------------------------------------------------ extraction per document
def route(d, cat, role):
    """Which indicators to look for in which kind of document."""
    if role == 'buyer': return []
    t = d['type']
    if t == 'assurance': return [c for c in cat if c['id'] in ('t1_assur', 't1_s12', 't1_s3')]
    if t == 'policy': return [c for c in cat if c['tier'] == 3 or c['id'] in ('t2_nrpol', 't2_code', 't2_map', 't2_src_nr')]
    if t == 'brsr': return [c for c in cat if c['tier'] in (1, 2) and not c['id'].startswith('t2_src_sr')]
    return list(cat)

def indicator_groups(d, cat, role, bundle):
    """Indicators to look for in one document, split into groups of 12 (one model call each)."""
    if role == 'buyer':
        inds = [{'id': c['id'], 'label': c['label'], 'kind': 'num' if c['unit'] and c['unit'] not in ('', 'year') else 'text', 'unit': c['unit'], 'find': c['find']} for c in bundle['buyer_catalogue']]
    else: inds = [c for c in route(d, cat, role) if c['kind'] != 'bool' or c['id'].startswith('t2_src_')]
    return [inds[i:i + 12] for i in range(0, len(inds), 12)]

def extract_doc(co, rec, cat, role, bundle, run, key):
    pages = read_pages(rec, run)
    if not pages or sum(len(p) for p in pages) < 200: return [], pages
    run.log(f"Read {rec['id']}: {len(pages)} pages, {sum(len(p) for p in pages) // 1000}K characters.", stage='read')
    groups = indicator_groups(rec, cat, role, bundle)
    findings = []
    budget = max(4000, min(24000, int((TPM - 3500) * 2.8)))
    for grp in groups:
        idx, text = select_pages(pages, grp, budget)
        if not text: continue
        user = f"Company: {co['legal']}. Document: {rec['title']} ({rec['fy']}).\nINDICATORS TO FIND:\n" + '\n'.join(spec_line(c) for c in grp) + f"\n\nTEXT:\n{text}"
        run.log(f"Asking the model about {len(grp)} indicators in {rec['id']} (pages {', '.join(str(i + 1) for i in idx[:12])}{'…' if len(idx) > 12 else ''}).", stage='extract')
        try: res = groq_json(SYSTEM, user, run, key=key)
        except Exception as e:
            run.log(f"Extraction call failed: {e}", 'error', 'extract'); continue
        cm = {c['id']: c for c in grp}
        for f in (res.get('findings') or []):
            if f.get('id') in cm: f['_doc'] = rec['id']; f['_fy_doc'] = rec['fy']; findings.append(f)
    return findings, pages

def to_rows(co, findings, pages_by_doc, catmap, run, model):
    rows, rej = [], []
    for f in findings:
        c = catmap.get(f['id']); pages = pages_by_doc.get(f['_doc'], [])
        st, page, why = verify(f, c, pages) if c['kind'] != 'text' else (('verified' if len((f.get('quote') or '')) > 8 and nstr(f['quote']) in nstr(' '.join(pages)) else 'unverified'), f.get('page'), '')
        row = {'id': f"{co['id']}:{f['id']}:{f['_doc']}", 'co': co['id'], 'ind': f['id'], 'value': f.get('value'), 'unit': f.get('unit') or c.get('unit', ''), 'fy': f.get('fy') or f['_fy_doc'], 'doc': f['_doc'],
               'loc': f'p.{page}' if page else '', 'page': page, 'note': why, 'quote': f.get('quote'), 'verified': st == 'verified', 'method': 'agent', 'status': st, 'conf': f.get('confidence'), 'model': model, 'alt': False}
        (rej if st == 'unverified' else rows).append(row)
    return rows, rej

# ------------------------------------------------------------------ gaps + report
def make_gaps(cat, role, rows, manifest, rejected):
    have = {r['ind'] for r in rows if r['status'] in ('verified', 'review')}
    rej = {}
    for r in rejected: rej.setdefault(r['ind'], []).append(r)
    unread = [m for m in manifest if m['status'] == 'failed']
    gaps = []
    for c in cat:
        if role == 'buyer' or c['id'] in have: continue
        if c.get('derive') and not c['id'] in have: pass
        why = []
        if rej.get(c['id']): why.append(f"model suggested {len(rej[c['id']])} value(s) but none could be verified against the page text")
        read = [m for m in manifest if m['status'] in ('downloaded', 'cached')]
        why.append(f"not found in the {len(read)} document(s) read")
        if unread: why.append(f"{len(unread)} document(s) could not be downloaded")
        gaps.append({'ind': c['id'], 'label': c['label'], 'tier': c['tier'], 'scored': c['scored'], 'weight': c['w'], 'reason': '; '.join(why), 'where': c.get('where', ''), 'ask': f"Please share the supplier's latest disclosure on: {c['label']}."})
    return gaps

def gap_markdown(co, manifest, gaps):
    L = [f"# Evidence gaps - {co['name']}", '', f"Generated {time.strftime('%d %b %Y %H:%M')}.", '', '## 1. Documents the agent could not download',
         'Download these in your browser and save them into `data/reports/%s/`, then press **Re-read** in the Agent tab.' % co['id'], '']
    bad = [m for m in manifest if m['status'] == 'failed']
    if not bad: L.append('_None - every known document was retrieved._')
    for m in bad: L.append(f"- **{m['title']}** ({m['fy']}) - {m['reason']}  \n  {m['url'] or '_no URL known; search the company website / NSE / BSE_'}")
    L += ['', '## 2. Indicators still missing after reading all documents', '', 'Critical = high weight in the scorecard. For each, either find the figure in a document not yet read, or ask the supplier (suggested wording below).', '']
    for t in (1, 2, 3):
        g = [x for x in gaps if x['tier'] == t]
        if not g: continue
        L += [f"### Tier {t}", '', '| Indicator | Weight | Why missing | Where to look |', '|---|---|---|---|']
        for x in sorted(g, key=lambda z: -z['weight']): L.append(f"| {x['label']} | {x['weight'] or '-'} | {x['reason']} | {x['where']} |")
        L.append('')
    return '\n'.join(L)

# ------------------------------------------------------------------ orchestration
def run_company(cid, force=False, search=True, run=None, only_read=False, max_docs=12):
    b = load_bundle(); co = get_company(b, cid); run = run or Run(cid); cat = b['catalogue']; catmap = {c['id']: c for c in cat}
    for c in b['buyer_catalogue']: catmap[c['id']] = {'id': c['id'], 'kind': 'num' if c['unit'] not in ('', 'year') else 'text', 'unit': c['unit'], 'label': c['label'], 'w': 0, 'scored': False}
    key = os.environ.get('GROQ_API_KEY'); outd = mkdir(OUT, cid)
    try:
        run.stage('discover', 'running'); run.log(f"Starting evidence run for {co['name']} ({co['role']}).", stage='discover')
        docs = discover(b, co, run, search)[:max_docs]; run.stage('discover', 'done')
        run.stage('download', 'running'); manifest = [download(co, d, run, force) for d in docs]; run.stage('download', 'done')
        ok = [m for m in manifest if m['status'] in ('downloaded', 'cached')]
        bad = [m for m in manifest if m['status'] == 'failed']
        run.log(f"{len(ok)} document(s) available, {len(bad)} could not be retrieved.", 'ok' if not bad else 'warn', 'download')
        rows, rejected, pages_by = [], [], {}
        if only_read or not key:
            if not key: run.log('GROQ_API_KEY is not set - skipping AI extraction (documents are still downloaded and indexed).', 'warn', 'extract')
        else:
            run.stage('extract', 'running'); allf = []
            for m in ok:
                f, pg = extract_doc(co, m, cat, co['role'], b, run, key); pages_by[m['id']] = pg; allf += f
            model = _G['model']; rows, rejected = to_rows(co, allf, pages_by, catmap, run, model)
            run.stage('extract', 'done'); run.stage('verify', 'done')
            run.log(f"Verification: {sum(1 for r in rows if r['status'] == 'verified')} verified, {sum(1 for r in rows if r['status'] == 'review')} need review, {len(rejected)} rejected because the quote or number was not in the document.", 'ok', 'verify')
        # merge: best row per (indicator, fy)
        best = {}
        for r in sorted(rows, key=lambda r: (r['status'] != 'verified', -(r['conf'] or 0))):
            best.setdefault((r['ind'], r['fy'], str(r['value'])), r)
        rows = list(best.values())
        gaps = make_gaps(cat, co['role'], rows, manifest, rejected)
        run.stage('gaps', 'done'); run.log(f"{len(gaps)} indicator gap(s) written to the gap report.", 'ok' if not gaps else 'warn', 'gaps')
        write_out(outd, co, rows, rejected, gaps, manifest, run)
        run.state = 'done'; run.log('Run finished.', 'ok')
    except Exception as e:
        run.state = 'error'; run.log(f'Run stopped: {type(e).__name__}: {e}', 'error')
        try: write_out(outd, co, [], [], [], [], run)
        except Exception: pass
    return run

def write_out(outd, co, rows, rejected, gaps, manifest, run):
    now = time.strftime('%Y-%m-%d %H:%M')
    json.dump({'company': co['id'], 'generated': now, 'rows': rows, 'rejected': rejected}, open(os.path.join(outd, 'evidence.json'), 'w'), indent=1)
    json.dump(gaps, open(os.path.join(outd, 'gaps.json'), 'w'), indent=1)
    json.dump(manifest, open(os.path.join(outd, 'manifest.json'), 'w'), indent=1)
    json.dump({'generated': now, 'state': run.state, 'stages': run.stages, 'log': run.log_, 'groq': {'model': _G['model'], 'calls': _G['calls'], 'tokens': _G['tokens']}}, open(os.path.join(outd, 'run_log.json'), 'w'), indent=1)
    open(os.path.join(outd, 'gap_report.md'), 'w').write(gap_markdown(co, manifest, gaps))
    export_js()

def export_js():
    """data/agent_output.js lets the app show agent results when opened straight from disk (file://)."""
    out = {}
    if os.path.isdir(OUT):
        for cid in sorted(os.listdir(OUT)):
            d = os.path.join(OUT, cid)
            if not os.path.isdir(d): continue
            g = lambda n, dflt: json.load(open(os.path.join(d, n))) if os.path.exists(os.path.join(d, n)) else dflt
            out[cid] = {'evidence': g('evidence.json', {}), 'gaps': g('gaps.json', []), 'manifest': g('manifest.json', []), 'run': g('run_log.json', {}), 'gap_md': open(os.path.join(d, 'gap_report.md')).read() if os.path.exists(os.path.join(d, 'gap_report.md')) else ''}
    open(os.path.join(DATA, 'agent_output.js'), 'w').write('window.AGENT = ' + json.dumps(out) + ';\n')

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['run', 'export']); ap.add_argument('companies', nargs='*'); ap.add_argument('--force', action='store_true', help='re-download files')
    ap.add_argument('--no-search', action='store_true'); ap.add_argument('--read-only', action='store_true', help='download + index, skip AI')
    a = ap.parse_args()
    if a.cmd == 'export': export_js(); print('wrote data/agent_output.js'); sys.exit()
    for cid in a.companies or [c['id'] for c in load_bundle()['companies']]:
        run_company(cid, force=a.force, search=not a.no_search, only_read=a.read_only)
