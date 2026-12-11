#!/usr/bin/env python3
"""
Supplier ESG Studio - local server.  Serves the app and runs the evidence agent.

    pip install pypdf
    export GROQ_API_KEY=gsk_...        (Windows PowerShell:  $env:GROQ_API_KEY="gsk_...")
    python server.py                    ->  http://localhost:8000

The key stays on your machine: the browser never sees it when it is set here.
Endpoints:  GET /api/health  /api/companies  /api/evidence?co=  /api/jobs/<id>  /api/file?co=&doc=
            POST /api/run {company, force, read_only}   /api/company {name,...}   /api/upload?co=&name=   /api/chat
"""
import os, sys, json, re, threading, uuid, mimetypes, urllib.parse, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import agent

ROOT = agent.ROOT; PORT = int(os.environ.get('PORT', '8000')); JOBS = {}; LOCK = threading.Lock()
SAFE = re.compile(r'^[A-Za-z0-9_.\- ]+$')

def read_out(cid):
    d = os.path.join(agent.OUT, cid); g = lambda n, df: json.load(open(os.path.join(d, n))) if os.path.exists(os.path.join(d, n)) else df
    return {'evidence': g('evidence.json', {}), 'gaps': g('gaps.json', []), 'manifest': g('manifest.json', []), 'run': g('run_log.json', {}),
            'gap_md': open(os.path.join(d, 'gap_report.md')).read() if os.path.exists(os.path.join(d, 'gap_report.md')) else ''}

def start_job(cid, force=False, read_only=False, search=True):
    with LOCK:
        for j in JOBS.values():
            if j['company'] == cid and j['run'].state == 'running': return j['id']
        run = agent.Run(cid); jid = uuid.uuid4().hex[:10]; JOBS[jid] = {'id': jid, 'company': cid, 'run': run}
    threading.Thread(target=agent.run_company, kwargs=dict(cid=cid, force=force, search=search, run=run, only_read=read_only), daemon=True).start()
    return jid

class H(BaseHTTPRequestHandler):
    server_version = 'SupplierESG/1.0'
    def log_message(self, *a): pass
    def j(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(b)
    def body(self): return self.rfile.read(int(self.headers.get('Content-Length', 0) or 0))
    def q(self): return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path; q = self.q()
        if p == '/api/health': return self.j({'ok': True, 'groq_key': bool(os.environ.get('GROQ_API_KEY')), 'pypdf': _has('pypdf'), 'model': agent._G['model'] or None, 'calls': agent._G['calls'], 'tokens': agent._G['tokens']})
        if p == '/api/companies': return self.j(agent.load_bundle()['companies'])
        if p == '/api/evidence': return self.j(read_out(q.get('co', '')) if SAFE.match(q.get('co', '!')) else {})
        if p.startswith('/api/jobs/'):
            job = JOBS.get(p.split('/')[-1])
            if not job: return self.j({'error': 'unknown job'}, 404)
            r = job['run']; since = int(q.get('since', 0)); return self.j({'state': r.state, 'stages': r.stages, 'log': r.log_[since:], 'next': len(r.log_)})
        if p == '/api/file':
            co, doc = q.get('co', ''), q.get('doc', '')
            if SAFE.match(co) and SAFE.match(doc):
                f = os.path.join(agent.REPORTS, co, doc + '.pdf')
                if os.path.exists(f): return self.file(f, 'application/pdf')
            return self.j({'error': 'not found'}, 404)
        if p == '/api/models':
            try: return self.j(json.loads(urllib.request.urlopen(urllib.request.Request(agent.GROQ_BASE + '/models', headers={'Authorization': 'Bearer ' + os.environ.get('GROQ_API_KEY', ''), 'User-Agent': 'supplier-esg-studio'}), timeout=30).read()))
            except Exception as e: return self.j({'error': {'message': str(e)}}, 502)
        return self.static(p)

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path; q = self.q()
        if p == '/api/run':
            d = json.loads(self.body() or '{}'); cid = d.get('company', '')
            if not SAFE.match(cid): return self.j({'error': 'bad company'}, 400)
            try: agent.get_company(agent.load_bundle(), cid)
            except KeyError: return self.j({'error': 'unknown company'}, 404)
            return self.j({'job': start_job(cid, bool(d.get('force')), bool(d.get('read_only')), d.get('search', True))})
        if p == '/api/company':
            d = json.loads(self.body() or '{}'); name = (d.get('name') or '').strip()
            if not name: return self.j({'error': 'name required'}, 400)
            cid = re.sub(r'[^a-z0-9]+', '', name.lower())[:16] or uuid.uuid4().hex[:6]
            co = {'id': cid, 'name': name, 'legal': d.get('legal') or name, 'role': d.get('role', 'supplier'), 'category': d.get('category', 'tyres'), 'ticker': d.get('ticker', ''), 'site': d.get('site', ''),
                  'pages': [u for u in (d.get('pages') or []) if u.startswith('http')], 'docs': [{'id': f'{cid}_u{i}', 'title': u.split('/')[-1] or u, 'type': agent.guess_type(u), 'fy': '', 'url': u, 'expect': [1, 2, 3], 'status': 'user-url'} for i, u in enumerate(d.get('urls') or []) if u.startswith('http')]}
            f = os.path.join(agent.DATA, 'companies.user.json'); cur = json.load(open(f)) if os.path.exists(f) else []
            cur = [c for c in cur if c['id'] != cid] + [co]; os.makedirs(agent.DATA, exist_ok=True); json.dump(cur, open(f, 'w'), indent=1)
            return self.j({'company': co})
        if p == '/api/upload':
            co, name = q.get('co', ''), os.path.basename(q.get('name', 'upload.pdf'))
            if not (SAFE.match(co) and SAFE.match(name) and name.lower().endswith('.pdf')): return self.j({'error': 'bad name'}, 400)
            data = self.body()
            if not data[:1024].lstrip().startswith(b'%PDF'): return self.j({'error': 'not a PDF'}, 400)
            os.makedirs(os.path.join(agent.REPORTS, co), exist_ok=True); open(os.path.join(agent.REPORTS, co, name), 'wb').write(data)
            return self.j({'saved': name, 'bytes': len(data)})
        if p == '/api/chat':
            key = os.environ.get('GROQ_API_KEY')
            if not key: return self.j({'error': {'message': 'GROQ_API_KEY is not set on the server.'}}, 400)
            req = urllib.request.Request(agent.GROQ_BASE + '/chat/completions', data=self.body(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key, 'User-Agent': 'supplier-esg-studio'})
            try:
                with urllib.request.urlopen(req, timeout=180) as r: b = r.read(); self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            except urllib.error.HTTPError as e:
                b = e.read(); self.send_response(e.code); self.send_header('Content-Type', 'application/json'); ra = e.headers.get('retry-after')
                if ra: self.send_header('retry-after', ra)
                self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            return
        self.j({'error': 'not found'}, 404)

    def file(self, path, ctype):
        b = open(path, 'rb').read(); self.send_response(200); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def static(self, p):
        p = '/index.html' if p in ('', '/') else p
        f = os.path.normpath(os.path.join(ROOT, p.lstrip('/')))
        if not f.startswith(ROOT) or '/reports/' in f.replace('\\', '/') or not os.path.isfile(f): return self.j({'error': 'not found'}, 404)
        return self.file(f, mimetypes.guess_type(f)[0] or 'application/octet-stream')

def _has(m):
    try: __import__(m); return True
    except Exception: return False

if __name__ == '__main__':
    print(f'Supplier ESG Studio  ->  http://localhost:{PORT}')
    print('  Groq key :', 'found' if os.environ.get('GROQ_API_KEY') else 'NOT SET - the agent will download and index documents but cannot extract')
    print('  pypdf    :', 'found' if _has('pypdf') else 'missing -> run: pip install pypdf')
    ThreadingHTTPServer((os.environ.get('HOST', '127.0.0.1'), PORT), H).serve_forever()
