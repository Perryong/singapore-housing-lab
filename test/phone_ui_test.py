# The app on a 390 px phone: one-row header with a Menu, the stack table fits, and the tabs stay in view after picking a row.
import functools, http.server, socketserver, sys, threading
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit(print('skipped: playwright not installed (pip install playwright && playwright install chromium)'))

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory='.'))
threading.Thread(target=srv.serve_forever, daemon=True).start()

with sync_playwright() as p:
    b = p.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    page = b.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'http://127.0.0.1:{srv.server_address[1]}/web/?p=kim-keat-crest')
    page.wait_for_selector('#loading', state='detached', timeout=60000)

    head = page.evaluate("document.querySelector('.topbar').getBoundingClientRect().height")
    assert head <= 64, f'header is {head}px: more than one row'
    assert not page.is_visible('#navlinks a[href="weather.html"]')
    page.click('#more'); assert page.is_visible('#navlinks a[href="weather.html"]')
    page.keyboard.press('Escape'); assert not page.is_visible('#navlinks a[href="weather.html"]')

    w = page.evaluate("[document.querySelector('#tableWrap').clientWidth, document.querySelector('#tableWrap').scrollWidth]")
    assert w[1] <= w[0], f'stack table overflows: {w}'

    row = page.locator('#tbody tr').nth(6); row.scroll_into_view_if_needed(); row.click()
    # the card scrolls (smoothly) to just under the stuck tabs: not under them, not still off-screen
    gap = "document.querySelector('#unitCard').getBoundingClientRect().top - document.querySelector('.rtabs').getBoundingClientRect().bottom"
    try: page.wait_for_function(f'({gap}) >= 0 && ({gap}) < 16', timeout=10000)
    except Exception: raise AssertionError(f'unit card is {page.evaluate(gap)}px below the tabs')
    tabs = page.evaluate("document.querySelector('.rtabs').getBoundingClientRect().top")
    assert abs(tabs - head) < 2, f'tabs at {tabs}, header ends at {head}'
    assert not errors, errors
    b.close()
print('ok: phone layout')
