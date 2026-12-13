"""Launched projects with no floor plans yet whose HDB sales brochure is now online (issue 42).

usage: python3 tools/check_brochures.py   -> one "<project id> <brochure url>" line per brochure found
HDB posts selection brochures about two weeks before booking; then run tools/extract_layouts.py and the plan-3D tools.
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from extract_layouts import brochure_url   # noqa: E402

ids = {p['id'] for p in json.loads((ROOT / 'projects/index.json').read_text()) if p['status'] == 'launched'}
for p in json.loads((ROOT / 'reference/hdb/launched.json').read_text()):
    if p['slug'] not in ids or json.loads((ROOT / 'projects' / p['slug'] / 'project.json').read_text()).get('layouts'):
        continue
    url = brochure_url(p['slug'])
    code = subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', '-I', '-A', 'Mozilla/5.0', url],
                          capture_output=True, text=True).stdout
    if code == '200':
        print(p['slug'], url)
