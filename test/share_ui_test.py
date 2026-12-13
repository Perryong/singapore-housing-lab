# Links to a flat: picking one writes ?u=<floor>-<stack>, the link reopens that flat, a bad u or p is handled.
import functools, http.server, socketserver, sys, threading
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit(print('skipped: playwright not installed (pip install playwright && playwright install chromium)'))

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory='.'))
threading.Thread(target=srv.serve_forever, daemon=True).start()
root = f'http://127.0.0.1:{srv.server_address[1]}/web/'
q = lambda page, k: page.evaluate(f'new URLSearchParams(location.search).get("{k}")')

with sync_playwright() as p:
    b = p.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    page = b.new_page(viewport={'width': 1280, 'height': 800})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))

    page.goto(root + '?p=kim-keat-crest')
    page.wait_for_selector('#loading', state='detached', timeout=60000)
    assert not page.is_visible('#picker')
    page.click('#tbody tr'); page.click('#unitCard button[data-a="up"]')
    no = page.text_content('#unitCard .unit-no')                             # '#16-580'
    assert q(page, 'u') == no[1:] and q(page, 'p') == 'kim-keat-crest', (no, page.url)
    assert page.is_visible('#unitCard button[data-a="share"]')

    page.goto(page.url)                                                      # the shared link opens the same flat
    page.wait_for_selector('#unitCard .unit-no')
    assert page.text_content('#unitCard .unit-no') == no
    page.click('#unitCard button[data-a="clear"]')
    assert q(page, 'u') is None, page.url

    page.goto(root + '?p=kim-keat-crest&u=99-9999')                          # no such flat: project view, u dropped
    page.wait_for_selector('#loading', state='detached', timeout=60000)
    assert page.query_selector('#unitCard .unit-no') is None and q(page, 'u') is None, page.url

    page.goto(root + '?p=nope')                                              # unknown project: say so, offer the picker
    page.wait_for_selector('#picker[open]')
    assert 'Project not found' in page.text_content('#pickMsg') and page.is_visible('#pickMsg')
    page.goto(root)                                                          # no project: picker, no message
    page.wait_for_selector('#picker[open]')
    assert not page.is_visible('#pickMsg')

    assert not errors, errors
    page.close()   # stop its 3D rendering: on a 2-core CI runner it starves the pages below

    # an old Nov 2026 link (published as -oct-2026) opens the renamed project and fixes the address (issue 45)
    pg = b.new_page(); pg.goto(root + '?p=geylang-oct-2026')
    try: pg.wait_for_function("location.search.includes('geylang-nov-2026')", timeout=60000)
    except Exception: raise AssertionError((pg.url, pg.text_content('#loading')))
    assert pg.is_hidden('#pickMsg'), 'old link showed "project not found"'
    pg.close()

    # a failed load says so, with a retry link, instead of "Loading model…" forever (issue 47)
    for pat, text in [('**/projects/index.json', "Couldn't load the list of projects"), ('**/kim-keat-crest/project.json', "Couldn't load this project's data"),
                      ('**/kim-keat-crest/model.glb', "Couldn't load the 3D model")]:
        pg = b.new_page(); pg.route(pat, lambda r: r.abort())
        pg.goto(root + '?p=kim-keat-crest')
        try: pg.wait_for_selector('#loading[role=alert]', timeout=60000)
        except Exception: raise AssertionError((pat, pg.url, pg.text_content('#loading')))
        msg = pg.text_content('#loading')
        assert text in msg and 'Try again' in msg, (pat, msg)
        pg.close()
    b.close()
print('ok')
