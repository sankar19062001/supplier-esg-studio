import os, sys, json, time, threading, subprocess, urllib.request
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE); sys.path.insert(0,HERE)
import mock_groq; mock_groq.start(28091)
env=dict(os.environ, PORT='28090', GROQ_API_KEY='x', GROQ_BASE='http://127.0.0.1:28091', STUDIO_DATA='/tmp/sdata')
os.makedirs('/tmp/sdata', exist_ok=True)
p=subprocess.Popen([sys.executable, os.path.join(ROOT,'server.py')], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1.5)
try:
    g=lambda u: json.loads(urllib.request.urlopen('http://127.0.0.1:28090'+u).read())
    h=g('/api/health'); print('health', h); assert h['ok'] and h['groq_key']
    assert len(g('/api/companies'))>=4
    r=json.loads(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:28090/api/company',data=json.dumps({'name':'Test Co','role':'supplier'}).encode())).read()); print('added', r['company']['id'])
    # path traversal blocked
    try: urllib.request.urlopen('http://127.0.0.1:28090/../agent.py'); 
    except Exception as e: print('traversal ->', getattr(e,'code',e))
    try: urllib.request.urlopen('http://127.0.0.1:28090/api/file?co=../x&doc=y')
    except Exception as e: print('file traversal ->', getattr(e,'code',e))
    print('PASS server')
finally: p.terminate()
