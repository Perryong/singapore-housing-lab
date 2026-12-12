# Link-preview pictures (og:image): the 3D view of each project at 3 pm, 1200x630, -> projects/<id>/og.jpg.
# web/og.jpg (the app's own pages) is a copy of the first launched project's. Rerun after adding a project, then
# node tools/build_seo.js.   Usage: python3 tools/og_images.py [project-id ...]
import functools, http.server, json, shutil, socketserver, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory='.'))
threading.Thread(target=srv.serve_forever, daemon=True).start()
INDEX = json.loads(Path('projects/index.json').read_text())
ids = sys.argv[1:] or [p['id'] for p in INDEX]

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    page = b.new_page(viewport={'width': 1200, 'height': 630})
    for pid in ids:
        page.goto(f'http://127.0.0.1:{srv.server_address[1]}/web/?p={pid}')
        page.wait_for_selector('#loading', state='detached', timeout=120000)
        page.add_style_tag(content='body>*:not(#stage),#tip{display:none!important}')   # just the 3D view and its map credit
        page.eval_on_selector('#time', 'e => { e.value = 900; e.dispatchEvent(new Event("input")); }')
        page.wait_for_load_state('networkidle'); page.wait_for_timeout(1500)            # map tiles and surroundings
        page.screenshot(path=f'projects/{pid}/og.jpg', type='jpeg', quality=70)
        print(pid)
    b.close()
first = next(p['id'] for p in INDEX if p['status'] == 'launched' and p['hasLayout'])
if first in ids: shutil.copy(f'projects/{first}/og.jpg', 'web/og.jpg')
