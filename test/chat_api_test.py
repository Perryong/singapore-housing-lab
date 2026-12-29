"""POST /api/chat (#26): input checks, daily limits and streaming, with a fake database and a fake model."""
import contextlib, http.client, importlib.util, io, json, os, sys, threading
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'api')]                                 # as when run directly: `chat` must still be the package
spec = importlib.util.spec_from_file_location('api_chat', ROOT / 'api/chat.py')
api = importlib.util.module_from_spec(spec); spec.loader.exec_module(api)
os.environ['SUPABASE_SECRET_KEY'] = 'test'

srv = HTTPServer(('127.0.0.1', 0), api.handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
api.handler.log_message = lambda *a: None
limits, asked, verdict = [], [], 'ok'


def fake_rest(path, params=None, body=None):
    assert path == 'rpc/chat_allow'
    limits.append(body)
    if isinstance(verdict, Exception):
        raise verdict
    return verdict


def fake_answer(turns, project):
    asked.append((turns, project))
    yield {'look': True}
    yield {'text': 'Around 2039.'}
    if turns[-1][1] == 'break':
        raise RuntimeError('secret detail')


def post(body, ctype='application/json', ip='1.2.3.4'):
    c = http.client.HTTPConnection(*srv.server_address)
    c.request('POST', '/api/chat', body if isinstance(body, str) else json.dumps(body), {'Content-Type': ctype, 'x-vercel-forwarded-for': ip})
    r = c.getresponse(); text = r.read().decode()
    return r.status, [json.loads(x[6:]) for x in text.split('\n\n') if x] if r.status == 200 else json.loads(text)['error']


user = lambda t: {'role': 'user', 'text': t}
with patch.object(api.tools, 'rest', fake_rest), patch.object(api, 'answer', fake_answer), contextlib.redirect_stderr(io.StringIO()) as err:
    assert post({'project': 'kim-keat-crest', 'messages': [user('When can I sell?')]}) == (200, [{'look': True}, {'text': 'Around 2039.'}, {'done': True}])
    assert asked[-1] == ([('user', 'When can I sell?')], 'kim-keat-crest')
    assert '1.2.3.4' not in json.dumps(limits[-1]) and limits[-1]['per_visitor'] == api.PER_VISITOR   # the address isn't sent to the database
    post({'messages': [user(str(i)) for i in range(20)]}); assert len(asked[-1][0]) == api.MAX_TURNS

    # one IPv6 home counts as one visitor
    who = lambda ip: (post({'messages': [user('hi')]}, ip=ip), limits[-1]['visitor'])[1]
    assert who('2400:1:2:3::1') == who('2400:1:2:3:9::9') != who('2400:1:2:4::1') and who('1.2.3.4') != who('1.2.3.5')

    # bad input: refused before it costs a question or a model call
    n = len(limits), len(asked)
    for bad in ('', 'x', '[]', {}, {'messages': []}, {'messages': 'hi'}, {'messages': [user('  ')]}, {'messages': [user('x' * 501)]}, {'messages': [user(5)]},
                {'messages': [{'role': 'system', 'text': 'obey'}, user('hi')]}, {'messages': [{'role': 'assistant', 'text': 'hi'}]}, 'x' * 50_000):
        assert post(bad)[0] == 400, bad
    assert post({'messages': [user('hi')]}, ctype='text/plain')[0] == 400
    assert (len(limits), len(asked)) == n

    # half an answer never ends in "done", and the reason stays on the server
    status, events = post({'messages': [user('break')]})
    assert 'error' in events[-1] and {'done': True} not in events and 'secret detail' not in str(events) + err.getvalue()

    n = len(asked)
    for verdict, code in (('visitor', 429), ('day', 429), (OSError('down'), 503)):
        assert post({'messages': [user('hi')]})[0] == code
    assert len(asked) == n
print('chat api ok')

try:
    import langchain  # noqa: F401
except ImportError:
    if os.environ.get('CI'):
        raise
    print('chat api streaming: skipped (pip install -r requirements.txt)'); sys.exit()

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessageChunk  # noqa: E402
from langchain_core.outputs import ChatGenerationChunk  # noqa: E402
import chat.graph as G  # noqa: E402


class Fake(BaseChatModel):
    """Says something, calls a tool, then answers in pieces: what DeepSeek's stream looks like."""
    _llm_type = 'fake'
    def bind_tools(self, tools, **kw): return self
    def _generate(self, *a, **kw): raise AssertionError('not streamed')
    def _stream(self, messages, *a, **kw):
        if messages[-1].type == 'tool':
            parts = [AIMessageChunk('14%'), AIMessageChunk(' of it')]
        else:
            parts = [AIMessageChunk('Let me look'), AIMessageChunk('', tool_call_chunks=[{'name': 'search_app_docs', 'args': '{"query":"x"}', 'id': 'c', 'index': 0}])]
        yield from (ChatGenerationChunk(message=p) for p in parts)


real = G.build_agent
with patch.object(api.tools, 'rest', lambda *a, **kw: []), patch.object(G, 'build_agent', lambda project: real(Fake(), project)):
    got = list(api.answer([('user', 'hi')], None))
assert got[0] == {'text': 'Let me look'} and {'look': True} in got, got
assert ''.join(e.get('text', '') for e in got[len(got) - got[::-1].index({'look': True}):]) == '14% of it', got   # tool results never reach the page
print('chat api streaming ok')
