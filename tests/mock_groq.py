"""Tiny fake Groq server for tests: reads the TEXT it is sent and returns findings with real quotes,
plus one hallucinated finding and one wrong number so verification can be exercised."""
import json, re, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
PAT = {
 't1_re': (r'([^.\n]*Renewable energy accounted for\s*(\d+(?:\.\d+)?)\s*%[^.\n]*)', 'num'),
 't1_s12': (r'([^.\n]*Total Scope 1 and Scope 2 emissions were\s*([\d,]+)\s*tCO2e[^.\n]*)', 'num'),
 't1_ltifr': (r'([^.\n]*LTIFR for workers was\s*(\d+\.\d+)[^.\n]*)', 'num'),
 't2_code': (r'([^.\n]*?(\d+)%\s+of upstream suppliers signed[^.\n]*)', 'num'),
}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, j, code=200):
        b = json.dumps(j).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.endswith('/models'): return self._send({'data': [{'id': 'openai/gpt-oss-120b', 'active': True}, {'id': 'whisper-large-v3', 'active': True}]})
        self._send({}, 404)
    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0)); body = json.loads(self.rfile.read(n)); H.calls = getattr(H, 'calls', 0) + 1
        user = body['messages'][-1]['content']; ids = re.findall(r'- id=(\w+)', user); text = user.split('TEXT:', 1)[-1]
        out = []
        for i in ids:
            if i in PAT:
                m = re.search(PAT[i][0], text)
                if m:
                    page = int((re.findall(r'\[\[PAGE (\d+)\]\]', text[:m.start()]) or [1])[-1])
                    out.append({'id': i, 'value': float(m.group(2).replace(',', '')), 'unit': '', 'fy': 'FY26', 'page': page, 'quote': m.group(1).strip()[:220], 'confidence': 0.9})
            if i == 't1_sbt' and re.search(r'validated by SBTi', text): out.append({'id': 't1_sbt', 'value': 'validated', 'fy': 'FY26', 'page': 3, 'quote': 'Our targets were validated by SBTi.', 'confidence': 0.8})
            if i == 't2_assess': out.append({'id': 't2_assess', 'value': 88, 'unit': '%', 'fy': 'FY26', 'page': 2, 'quote': '88% of procurement value was audited for ESG', 'confidence': 0.95})  # hallucination
            if i == 't1_waste': out.append({'id': 't1_waste', 'value': 9999, 'unit': 'MT', 'fy': 'FY26', 'page': 2, 'quote': 'Total waste generated was 1,234 MT in the year', 'confidence': 0.9})  # wrong number, real-ish quote
        if H.calls == 1 and getattr(H, 'rate_limit_once', False): H.rate_limit_once = False; return self._send({'error': {'message': 'rate limit'}}, 429)
        self._send({'choices': [{'message': {'content': json.dumps({'findings': out})}}], 'usage': {'total_tokens': 300}})
def start(port):
    s = ThreadingHTTPServer(('127.0.0.1', port), H); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
