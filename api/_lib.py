"""Stateless, step-wise version of the evidence agent for Vercel serverless functions.
The browser drives the run: discover -> prepare(doc) -> extract(doc, group) -> finalize.
Each call is short (well inside the function time limit) and keeps no memory between calls."""
import os, sys, re, json, time, urllib.request, urllib.error
os.environ.setdefault('STUDIO_DATA', '/tmp/studio')          # only /tmp is writable on Vercel
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import agent
from http.server import BaseHTTPRequestHandler

SAFE = re.compile(r'^[A-Za-z0-9_.\-]{1,80}$')

# ---------------------------------------------------------------- helpers
def _url_ok(u): return isinstance(u, str) and (u == '' or u.lower().startswith(('http://', 'https://')))

def get_co(d, b):
    try: return agent.get_company(b, d.get('company', ''))
    except KeyError: pass
    c = d.get('co')                                           # user-added company lives in the browser
    if not (isinstance(c, dict) and SAFE.match(str(c.get('id', '')))): raise ValueError('unknown company')
    c = dict(c); c['pages'] = [u for u in c.get('pages', []) if _url_ok(u)]
    c['docs'] = [x for x in c.get('docs', []) if isinstance(x, dict) and SAFE.match(str(x.get('id', ''))) and _url_ok(x.get('url', ''))]
    c.setdefault('role', 'supplier'); c.setdefault('legal', c.get('name', c['id'])); c.setdefault('site', ''); c.setdefault('name', c['id'])
    return c

def clean_doc(x):
    if not (isinstance(x, dict) and SAFE.match(str(x.get('id', ''))) and _url_ok(x.get('url', ''))): raise ValueError('bad document')
    return x

def catmap_of(b):
    m = {c['id']: c for c in b['catalogue']}
    for c in b['buyer_catalogue']: m[c['id']] = {'id': c['id'], 'kind': 'num' if c['unit'] not in ('', 'year') else 'text', 'unit': c['unit'], 'label': c['label'], 'w': 0, 'scored': False}
    return m

def strip(rec): return {k: v for k, v in rec.items() if k != 'path'}

def groq_call(system, user, key, model, max_tokens=2500):
    """One Groq call, no sleeping. Returns (json_or_None, tokens, model, error, wait)."""
    opts = {'json': True, 'reason': True}; switched = False
    for _ in range(5):
        body = {'model': model, 'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}], 'temperature': 0, 'max_completion_tokens': max_tokens}
        if opts['json']: body['response_format'] = {'type': 'json_object'}
        if 'gpt-oss' in model and opts['reason']: body['reasoning_effort'] = 'low'
        st, j, hd = agent._post('/chat/completions', body, key)
        if st == 200:
            txt = re.sub(r'<think>[\s\S]*?</think>', '', j['choices'][0]['message'].get('content') or '').strip()
            return agent.parse_json(txt), (j.get('usage') or {}).get('total_tokens', 5000), model, None, 0
        msg = (j.get('error') or {}).get('message', f'HTTP {st}')
        if st == 429:
            ra = float(hd.get('retry-after') or 0)
            if ra > 90: return None, 0, model, msg + ' (daily limit - try again later)', 0
            return None, 0, model, None, max(ra, 15)
        if st in (401, 403): return None, 0, model, f'Groq rejected the key ({st}). {msg}', 0
        if st == 404 or re.search(r'model_not_found|decommission|no longer|does not exist', msg, re.I):
            if switched: return None, 0, model, msg, 0
            model = agent.pick_model(key, model); switched = True; continue
        if st == 400 and re.search(r'json_validate|response_format|reasoning', msg, re.I):
            if 'reasoning' in msg.lower(): opts['reason'] = False
            else: opts['json'] = False
            continue
        return None, 0, model, msg, 0
    return None, 0, model, 'Groq kept failing after several attempts.', 0

# ---------------------------------------------------------------- steps
def op_discover(d):
    b = agent.load_bundle(); co = get_co(d, b); run = agent.Run(co['id'])
    run.log(f"Starting evidence run for {co['name']} ({co['role']}).", stage='discover')
    docs = agent.discover(b, co, run, bool(d.get('search', True)))[:12]
    return {'docs': docs, 'log': run.log_}

def op_prepare(d):
    b = agent.load_bundle(); co = get_co(d, b); doc = clean_doc(d['doc']); run = agent.Run(co['id'])
    rec = agent.download(co, doc, run, bool(d.get('force')))
    if rec['status'] == 'failed': return {'rec': strip(rec), 'groups': 0, 'log': run.log_}
    pages = agent.read_pages(rec, run); chars = sum(len(p) for p in pages)
    groups = 0
    if pages and chars >= 200:
        run.log(f"Read {rec['id']}: {len(pages)} pages, {chars // 1000}K characters.", stage='read')
        groups = len(agent.indicator_groups(rec, b['catalogue'], co['role'], b))
    return {'rec': strip(rec), 'groups': groups, 'log': run.log_}

def op_extract(d):
    key = os.environ.get('GROQ_API_KEY')
    if not key: return {'error': 'GROQ_API_KEY is not set in the Vercel project (Settings > Environment Variables).'}
    b = agent.load_bundle(); co = get_co(d, b); doc = clean_doc(d['doc']); run = agent.Run(co['id'])
    rec = agent.download(co, doc, run, False)
    if rec['status'] == 'failed': return {'error': 'download failed: ' + rec['reason']}
    pages = agent.read_pages(rec, run)
    grp = agent.indicator_groups(rec, b['catalogue'], co['role'], b)[int(d['g'])]
    idx, text = agent.select_pages(pages, grp, max(4000, min(24000, int((agent.TPM - 3500) * 2.8))))
    model = d.get('model') or agent.pick_model(key)
    if not text: return {'rows': [], 'rejected': [], 'tokens': 0, 'model': model, 'log': run.log_}
    user = f"Company: {co['legal']}. Document: {rec['title']} ({rec['fy']}).\nINDICATORS TO FIND:\n" + '\n'.join(agent.spec_line(c) for c in grp) + f"\n\nTEXT:\n{text}"
    run.log(f"Asking the model about {len(grp)} indicators in {rec['id']} (pages {', '.join(str(i + 1) for i in idx[:12])}{'…' if len(idx) > 12 else ''}).", stage='extract')
    res, tokens, model, err, wait = groq_call(agent.SYSTEM, user, key, model)
    if wait: return {'rate_limited': True, 'wait': wait, 'model': model}
    if err: return {'error': err, 'model': model}
    cm = {c['id']: c for c in grp}; finds = []
    for f in (res.get('findings') or []):
        if isinstance(f, dict) and f.get('id') in cm: f['_doc'] = rec['id']; f['_fy_doc'] = rec['fy']; finds.append(f)
    rows, rej = agent.to_rows(co, finds, {rec['id']: pages}, catmap_of(b), run, model)
    return {'rows': rows, 'rejected': rej, 'tokens': tokens, 'model': model, 'log': run.log_}

def op_finalize(d):
    b = agent.load_bundle(); co = get_co(d, b); run = agent.Run(co['id']); cat = b['catalogue']
    rows, rejected, manifest = d.get('rows', []), d.get('rejected', []), d.get('manifest', [])
    best = {}
    for r in sorted(rows, key=lambda r: (r['status'] != 'verified', -(r.get('conf') or 0))): best.setdefault((r['ind'], r['fy'], str(r['value'])), r)
    rows = list(best.values()); gaps = agent.make_gaps(cat, co['role'], rows, manifest, rejected); now = time.strftime('%Y-%m-%d %H:%M')
    return {'evidence': {'company': co['id'], 'generated': now, 'rows': rows, 'rejected': rejected}, 'gaps': gaps, 'manifest': manifest,
            'run': {'generated': now, 'state': 'done', 'stages': d.get('stages', {}), 'log': d.get('log', []), 'groq': d.get('groq', {})}, 'gap_md': agent.gap_markdown(co, manifest, gaps)}

OPS = {'discover': op_discover, 'prepare': op_prepare, 'extract': op_extract, 'finalize': op_finalize}

# ---------------------------------------------------------------- HTTP handlers
def make(get=None, post=None):
    class handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def out(self, obj, code=200, raw=None, extra=None):
            b = raw if raw is not None else json.dumps(obj).encode()
            self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.send_header('Cache-Control', 'no-store')
            for k, v in (extra or {}).items(): self.send_header(k, v)
            self.end_headers(); self.wfile.write(b)
        def body(self): return self.rfile.read(int(self.headers.get('Content-Length', 0) or 0))
        def do_GET(self): (get or (lambda h: h.out({'error': 'not found'}, 404)))(self)
        def do_POST(self): (post or (lambda h: h.out({'error': 'not found'}, 404)))(self)
    return handler

def health(h): h.out({'ok': True, 'serverless': True, 'groq_key': bool(os.environ.get('GROQ_API_KEY')), 'pypdf': agent_has('pypdf'), 'model': None})
def agent_has(m):
    try: __import__(m); return True
    except Exception: return False

def step(h):
    try:
        d = json.loads(h.body() or b'{}'); op = OPS.get(d.get('op'))
        if not op: return h.out({'error': 'unknown op'}, 400)
        h.out(op(d))
    except Exception as e: h.out({'error': f'{type(e).__name__}: {e}'}, 500)

def chat(h):
    key = os.environ.get('GROQ_API_KEY')
    if not key: return h.out({'error': {'message': 'GROQ_API_KEY is not set on the server.'}}, 400)
    req = urllib.request.Request(agent.GROQ_BASE + '/chat/completions', data=h.body(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key, 'User-Agent': 'supplier-esg-studio'})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: h.out(None, 200, raw=r.read())
    except urllib.error.HTTPError as e:
        ra = e.headers.get('retry-after'); h.out(None, e.code, raw=e.read(), extra={'retry-after': ra} if ra else None)

def models(h):
    try:
        req = urllib.request.Request(agent.GROQ_BASE + '/models', headers={'Authorization': 'Bearer ' + os.environ.get('GROQ_API_KEY', ''), 'User-Agent': 'supplier-esg-studio'})
        h.out(None, 200, raw=urllib.request.urlopen(req, timeout=30).read())
    except Exception as e: h.out({'error': {'message': str(e)}}, 502)
