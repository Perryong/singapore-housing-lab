"""POST /api/chat (#26): the chat widget's endpoint, a Vercel Python function. Streams the answer as server-sent events.

in:  {"project": "<slug>", "messages": [{"role": "user" | "assistant", "text": "..."}, ...]}   last few turns, newest last
out: {"look": true} = reading sources, drop any text so far; {"text": "..."} = more of the answer; {"done": true}; {"error": "..."}
Needs DEEPSEEK_API_KEY, SUPABASE_URL and SUPABASE_SECRET_KEY.

Try it with the site: PYTHONPATH=. python3 api/chat.py, then http://localhost:8781/web/"""
import hashlib, hmac, ipaddress, json, os, sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so `chat` is the package, not this file
from chat import tools  # noqa: E402

PER_VISITOR, PER_DAY = 40, 500                                    # questions a day; caps what DeepSeek can cost
MAX_BODY, MAX_QUESTION, MAX_TURNS = 40_000, 500, 6


def check(headers, rfile):
    """The question and recent turns, or ValueError with a message for the visitor. Everything here comes from the browser."""
    size = headers.get('Content-Length') or ''
    raw = rfile.read(min(int(size), 5_000_000)) if size.isdecimal() else b''   # read before refusing, or the reply is lost
    if not headers.get('Content-Type', '').startswith('application/json'):   # other sites' pages can't send this to us
        raise ValueError('Send JSON.')
    if len(raw) > MAX_BODY:
        raise ValueError('That conversation is too long. Reload the page and ask again.')
    try:
        body = json.loads(raw)
        turns = [(m['role'], m['text'].strip()) for m in body['messages'][-MAX_TURNS:]]
        project = body.get('project')
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError('Send JSON with a list of messages.') from None
    if not turns or turns[-1][0] != 'user' or not turns[-1][1] or any(r not in ('user', 'assistant') for r, _ in turns):
        raise ValueError('Type a question first.')
    if len(turns[-1][1]) > MAX_QUESTION:
        raise ValueError(f'Keep the question under {MAX_QUESTION} characters.')
    return [t for t in turns if t[1]], project if isinstance(project, str) else None


def visitor(headers, address):
    """A keyed hash of the IP address, so the address itself is never stored."""
    ip = (headers.get('x-vercel-forwarded-for') or address).split(',')[0].strip()
    if ':' in ip:
        ip = ipaddress.ip_address(ip).exploded[:19]               # IPv6: one home or phone holds a whole /64
    return hmac.new(os.environ['SUPABASE_SECRET_KEY'].encode(), ip.encode(), hashlib.sha256).hexdigest()


def answer(turns, project):
    from chat.graph import build_agent                            # slow import: not for requests that are turned away
    for m, _ in build_agent(project=project).stream({'messages': turns}, stream_mode='messages'):
        if m.type not in ('ai', 'AIMessageChunk'):
            continue
        if getattr(m, 'tool_call_chunks', None) or m.tool_calls:
            yield {'look': True}
        elif m.text:
            yield {'text': str(m.text)}


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            turns, project = check(self.headers, self.rfile)
        except ValueError as e:
            return self.refuse(400, str(e))
        try:
            allowed = tools.rest('rpc/chat_allow', body={'visitor': visitor(self.headers, self.client_address[0]),
                                                         'per_visitor': PER_VISITOR, 'per_day': PER_DAY})
        except Exception as e:                                    # no database: no limit and no sources, so no answer
            print('chat: limit check failed:', type(e).__name__, file=sys.stderr)
            return self.refuse(503, "The chat isn't available right now. Try again later.")
        if allowed != 'ok':
            return self.refuse(429, "You've reached today's question limit. It resets at midnight." if allowed == 'visitor'
                               else 'The chat has reached its limit for today. It resets at midnight.')
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            for e in answer(turns, project):
                self.event(e)
            self.event({'done': True})
        except ConnectionError:                                   # the visitor left: stop asking DeepSeek
            pass
        except Exception as e:                                    # the type only: messages can hold the question
            print('chat: answer failed:', type(e).__name__, file=sys.stderr)
            self.event({'error': "Sorry, I couldn't finish that answer. Try again, or ask it another way."})

    def event(self, e):
        self.wfile.write(f'data: {json.dumps(e)}\n\n'.encode())
        self.wfile.flush()

    def refuse(self, code, msg):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'error': msg}).encode())


if __name__ == '__main__':
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Dev(handler, SimpleHTTPRequestHandler):
        pass
    print('http://localhost:8781/web/')
    ThreadingHTTPServer(('127.0.0.1', 8781), Dev).serve_forever()
