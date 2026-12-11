import sys, os, json
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
url = sys.argv[1] if len(sys.argv) > 1 else 'file://' + ROOT + '/index.html'
shots = '/tmp/shots'; os.makedirs(shots, exist_ok=True)
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1360, 'height': 900})
    pg.on('pageerror', lambda e: errs.append('PAGEERR ' + str(e))); pg.on('console', lambda m: errs.append('CONSOLE ' + m.text) if m.type == 'error' else None)
    pg.goto(url); pg.wait_for_timeout(600)
    for v in ['start', 'agent', 'evidence', 'chain', 'score', 'impact', 'decide', 'sources']:
        pg.evaluate(f"location.hash='#/{v}'"); pg.wait_for_timeout(250)
        txt = pg.inner_text('#main'); assert len(txt) > 300, f'{v} looks empty'
        pg.screenshot(path=f'{shots}/{v}.png', full_page=True); print('ok', v, len(txt))
    # interaction checks
    pg.evaluate("location.hash='#/score'"); pg.wait_for_timeout(200)
    letters = pg.eval_on_selector_all('.letter', 'els=>els.map(e=>e.textContent)'); print('letters', letters)
    pg.click('text=Strict: missing = 0'); pg.wait_for_timeout(200); letters2 = pg.eval_on_selector_all('.letter', 'els=>els.map(e=>e.textContent)'); print('strict letters', letters2)
    pg.evaluate("location.hash='#/decide'"); pg.wait_for_timeout(200)
    print('rank text:', pg.inner_text('.card:has-text("Ranking")')[:300].replace('\n', ' | '))
    pg.evaluate("location.hash='#/evidence'"); pg.wait_for_timeout(200)
    n0 = pg.eval_on_selector_all('tr', 'e=>e.length'); pg.click('button:has-text("Reject") >> nth=0'); pg.wait_for_timeout(200)
    print('reject ok', pg.evaluate("Object.keys(S.rej).length"))
    b.close()
print('errors:', errs[:8] if errs else 'none')
sys.exit(1 if errs else 0)
