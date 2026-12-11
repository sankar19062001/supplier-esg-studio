import os, sys, json, shutil, tempfile, threading, http.server, functools, socketserver
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
tmp = tempfile.mkdtemp(); os.environ['STUDIO_DATA'] = tmp; os.environ['GROQ_API_KEY'] = 'test'; os.environ['GROQ_BASE'] = 'http://127.0.0.1:28081'; os.environ['GROQ_TPM'] = '100000'
sys.path.insert(0, HERE); sys.path.insert(0, ROOT)
socketserver.TCPServer.allow_reuse_address = True
import make_pdf, mock_groq
web = os.path.join(tmp, 'web'); os.makedirs(web); make_pdf.make(os.path.join(web, 'brsr.pdf')); open(os.path.join(web, 'blocked.pdf'), 'w').write('<html>Access denied</html>')
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(('127.0.0.1', 28082), functools.partial(Q, directory=web)); threading.Thread(target=srv.serve_forever, daemon=True).start()
mock_groq.start(28081); mock_groq.H.rate_limit_once = True
json.dump([{'id': 'testco', 'name': 'Test Tyres', 'legal': 'Test Tyres Limited', 'role': 'supplier', 'category': 'tyres', 'site': '', 'pages': [], 'docs': [
  {'id': 'tc_brsr', 'title': 'BRSR FY26', 'type': 'brsr', 'fy': 'FY26', 'url': 'http://127.0.0.1:28082/brsr.pdf', 'expect': [1, 2], 'status': 'directory'},
  {'id': 'tc_blocked', 'title': 'Blocked report', 'type': 'sr', 'fy': 'FY26', 'url': 'http://127.0.0.1:28082/blocked.pdf', 'expect': [1], 'status': 'directory'},
  {'id': 'tc_missing', 'title': 'Missing report', 'type': 'cdp', 'fy': 'FY25', 'url': 'http://127.0.0.1:28082/nope.pdf', 'expect': [1], 'status': 'directory'}]}], open(os.path.join(tmp, 'companies.user.json'), 'w'))
import agent
agent.time.sleep = lambda s: None  # don't wait for retry back-off in tests
run = agent.run_company('testco', search=False)
out = os.path.join(tmp, 'agent_output', 'testco'); ev = json.load(open(os.path.join(out, 'evidence.json'))); gaps = json.load(open(os.path.join(out, 'gaps.json'))); man = json.load(open(os.path.join(out, 'manifest.json')))
rows = {r['ind']: r for r in ev['rows']}; rej = {r['ind'] for r in ev['rejected']}
ok = lambda c, m: print(('PASS ' if c else 'FAIL ') + m) or c
res = [
 ok(run.state == 'done', 'run completes'),
 ok(rows['t1_re']['value'] == 21.3 and rows['t1_re']['status'] == 'verified' and rows['t1_re']['page'] == 2, 'renewable share verified on page 2'),
 ok(rows['t1_s12']['value'] == 477049 and rows['t1_s12']['status'] == 'verified', 'Scope 1+2 verified'),
 ok(rows['t2_code']['value'] == 78 and rows['t2_code']['page'] == 3, 'supplier-code % verified on page 3'),
 ok(rows['t1_sbt']['value'] == 'validated' and rows['t1_sbt']['status'] == 'verified', 'enum finding verified'),
 ok('t2_assess' in rej and 't2_assess' not in rows, 'hallucinated finding rejected'),
 ok(rows['t1_waste']['status'] == 'review', 'wrong number goes to review, not verified'),
 ok(sorted(m['status'] for m in man) == ['downloaded', 'failed', 'failed'], 'manifest: 1 downloaded, 2 failed'),
 ok(any('web page' in m['reason'] for m in man) and any('404' in m['reason'] for m in man), 'failure reasons recorded'),
 ok(any(g['ind'] == 't3_trace' for g in gaps) and not any(g['ind'] == 't1_re' for g in gaps), 'gaps list missing indicators only'),
 ok('could not download' in open(os.path.join(out, 'gap_report.md')).read().lower() or 'could not be downloaded' in json.dumps(gaps), 'gap report mentions undownloaded docs'),
 ok(os.path.exists(os.path.join(tmp, 'agent_output.js')), 'agent_output.js exported'),
 ok(any('rate limit' in l['msg'].lower() for l in run.log_), 'rate-limit retry handled'),
]
print('\n%d/%d passed' % (sum(res), len(res))); shutil.rmtree(tmp, ignore_errors=True); sys.exit(0 if all(res) else 1)
