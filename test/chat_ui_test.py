# Ask BTOlab in a real browser, desktop and phone, with a fake /api/chat: opens, answers with sources, stays safe, recovers from errors.
import functools, http.server, json, socketserver, sys, threading
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit(print('skipped: playwright not installed (pip install playwright && playwright install chromium)'))

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory='.'))
threading.Thread(target=srv.serve_forever, daemon=True).start()

sse = lambda *es: ''.join(f'data: {json.dumps(e)}\n\n' for e in es)
GOOD = sse({'text': 'Let me look'}, {'look': True}, {'text': '**Around 2039.** <img src=x onerror=alert(1)> [x](javascript:alert(1))\n- keys in Mar 2029\n- 10 years'},
           {'text': '\n\n**Sources:**\n- Kim Keat Crest on BTOlab, data updated 2026-12-25, https://singapore-housing-lab.vercel.app/web/?p=kim-keat-crest\n- BTOlab help, saved 2026-12-25'}, {'done': True})
sent, reply = [], {}

def fake(route):
    sent.append(route.request.post_data_json); route.fulfill(**reply)

with sync_playwright() as p:
    b = p.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    for phone in (False, True):
        page = b.new_page(viewport={'width': 390, 'height': 844} if phone else {'width': 1440, 'height': 900}, is_mobile=phone, has_touch=phone)
        errors = []; page.on('pageerror', lambda e: errors.append(str(e))); page.on('dialog', lambda d: errors.append('script ran: ' + d.message))
        page.route('**/api/chat', fake)
        page.goto(f'http://127.0.0.1:{srv.server_address[1]}/web/?p=toa-payoh-mount-pleasant-feb-2027' if phone else f'http://127.0.0.1:{srv.server_address[1]}/web/?p=kim-keat-crest')
        page.wait_for_function("document.querySelector('#projName').textContent !== 'Sun study'", timeout=60000)
        page.wait_for_selector('#chat', state='attached')
        rect = lambda q: page.evaluate('q => { const r = document.querySelector(q).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom] }', q)
        if phone:                                                 # the longest project name stays clear of the buttons
            assert rect('.ident-text strong')[2] <= rect('#more')[0], (rect('.ident-text strong'), rect('#more'))
            assert page.evaluate('document.documentElement.scrollWidth') <= 390

        page.click('#ask'); assert page.get_attribute('#ask', 'aria-expanded') == 'true'
        if phone: assert rect('#chat') == [0, 0, 390, 844]
        else: assert rect('#chat')[2] <= rect('.right')[0] and rect('#chat')[1] >= 60   # clear of the stack table and header

        if not phone:                                             # pressed look holds while the mouse is still on it
            page.wait_for_function("(c => c.backgroundColor === c.borderTopColor && c.color === 'rgb(255, 255, 255)')(getComputedStyle(document.querySelector('#ask')))", timeout=10000)
        reply = {'status': 200, 'content_type': 'text/event-stream', 'body': GOOD}
        page.click('.try button >> nth=1'); page.wait_for_selector('.src')
        assert page.evaluate("document.querySelector('#chat').contains(document.activeElement)")
        assert sent[-1]['messages'] == [{'role': 'user', 'text': 'When can I sell a flat here?'}]
        bot = page.inner_html('.log .bot:last-child')
        assert 'Let me look' not in bot and '<b>Around 2039.</b>' in bot and bot.count('<ul>') == 1 and page.locator('.src li').count() == 2, bot
        assert page.locator('.log img').count() == 0 and page.locator('.log a').count() == 1, bot   # the model can't put markup or script on the page
        assert page.inner_text('.src a') == 'Kim Keat Crest on BTOlab' and page.locator('.try').count() == 0

        page.fill('.chat input', 'And the <b>price</b>?'); page.press('.chat input', 'Enter'); page.wait_for_function("document.querySelectorAll('.src').length === 2")
        assert [m['role'] for m in sent[-1]['messages']] == ['user', 'assistant', 'user'] and page.locator('.me b').count() == 0

        # refused, cut off half way, offline: says so, keeps the question, and doesn't put the failure in the history
        for r, words in (({'status': 429, 'content_type': 'application/json', 'body': '{"error":"You\'ve reached today\'s question limit."}'}, "today's question limit"),
                         ({'status': 200, 'content_type': 'text/event-stream', 'body': sse({'text': 'Half an ans'})}, "couldn't finish"), (None, 'Check your connection')):
            if r is None: page.unroute('**/api/chat'); page.route('**/api/chat', lambda route: route.abort())
            else: reply = r
            page.fill('.chat input', 'Again?'); page.click('.chat form button'); page.wait_for_function('w => document.querySelector(".log .bot:last-child .err")?.textContent.includes(w)', arg=words)
            assert page.input_value('.chat input') == 'Again?' and page.get_attribute('.chat form button', 'aria-disabled') is None
            page.evaluate("document.querySelector('.log .bot:last-child').remove()")
        page.unroute('**/api/chat'); page.route('**/api/chat', fake); reply = {'status': 200, 'content_type': 'text/event-stream', 'body': GOOD}
        page.click('.chat form button'); page.wait_for_function("document.querySelectorAll('.src').length === 3")
        assert [m['text'] for m in sent[-1]['messages'] if m['role'] == 'user'][-1] == 'Again?' and len(sent[-1]['messages']) == 5

        page.keyboard.press('Escape'); assert not page.is_visible('#chat')
        page.wait_for_selector('#ask[aria-expanded=false]')          # set by the close event, which waits its turn behind the 3D frames
        page.click('#ask'); assert page.locator('.src').count() == 3   # reopening keeps the conversation
        assert not errors, errors
        page.close()
    b.close()
print('ok: Ask BTOlab, desktop and phone')
