"""Score the chatbot on chat/eval.json (#26 asks for at least 85% correct and grounded).

usage: python3 -m chat.eval [text to filter questions by]
Calls DeepSeek for every answer and again to mark it, so it costs a little and never runs in CI. With LANGSMITH_TRACING=true
and LANGSMITH_API_KEY set, every run is traced in LangSmith."""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from langchain_deepseek import ChatDeepSeek

from chat.graph import SYSTEM, build_agent

GOAL = 0.85
MARK = """Mark a chatbot's answer. Reply with JSON only:
{{"correct": true or false, "grounded": true or false, "why": "one short sentence"}}
correct: the answer agrees with the expected answer. Extra true detail is fine; a missing or contradicting key fact is not.
grounded: every fact in the answer appears in the tool results or the chatbot's instructions, or follows from them. Pointing to HDB, declining, and general
advice need no source.

Question: {q}
Expected: {expect}
Chatbot's instructions: {system}
Tool results: {tools}
Answer: {answer}"""


def parse(text):
    """The marker's JSON, with or without a code fence. Anything else counts as a fail, never a pass."""
    m = re.search(r'\{.*\}', text, re.S)
    try:
        d = json.loads(m[0])
        return {'ok': d['correct'] is True and d['grounded'] is True, 'why': str(d.get('why', ''))}
    except (TypeError, KeyError, ValueError):
        return {'ok': False, 'why': f'unreadable mark: {text[:80]}'}


def run(row):
    try:
        out = build_agent(project=row.get('project')).invoke({'messages': [('user', row['q'])]})['messages']
        answer, tools = out[-1].content, '\n'.join(m.content for m in out if m.type == 'tool')
        mark = ChatDeepSeek(model='deepseek-flash', temperature=0, max_tokens=8000, timeout=90)
        return {**row, 'answer': answer, **parse(mark.invoke(MARK.format(system=SYSTEM, tools=tools, answer=answer, **row)).content)}
    except Exception as e:                                        # one failed question must not lose the rest
        return {**row, 'answer': '', 'ok': False, 'why': f'{type(e).__name__}: {e}'[:200]}


if __name__ == '__main__':
    rows = json.loads(Path(__file__).with_name('eval.json').read_text())
    if len(sys.argv) > 1:
        rows = [r for r in rows if sys.argv[1].lower() in r['q'].lower()]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(run, rows))
    for r in results:
        if not r['ok']:
            print(f"FAIL {r['q']}\n  expected: {r['expect']}\n  why: {r['why']}\n  answer: {r['answer'][:500]}\n")
    score = sum(r['ok'] for r in results) / len(results)
    print(f'{score:.0%} of {len(results)} correct and grounded (goal {GOAL:.0%})')
    sys.exit(score < GOAL)
