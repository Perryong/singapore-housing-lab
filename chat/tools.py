"""The chatbot's four tools (#26). They read Supabase (tables and search_chunks(): supabase/schema.sql, filled by
tools/supabase_seed.mjs) with SUPABASE_URL and SUPABASE_SECRET_KEY from the environment. Server side only."""
import json, os, re, urllib.parse, urllib.request
from typing import Literal

SITE = 'https://singapore-housing-lab.vercel.app'
Field = Literal['overview', 'prices', 'value', 'commute', 'amenities', 'sun', 'floor_plans']


def rest(path, params=None, body=None):
    key = os.environ['SUPABASE_SECRET_KEY']
    headers = {'apikey': key, 'Content-Type': 'application/json'}
    if key.startswith('eyJ'):                                     # legacy service_role JWT
        headers['Authorization'] = f'Bearer {key}'
    url = f"{os.environ['SUPABASE_URL']}/rest/v1/{path}" + (f'?{urllib.parse.urlencode(params)}' if params else '')
    req = urllib.request.Request(url, headers=headers, data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def search(kind, query):
    rows = rest('rpc/search_chunks', body={'query': query, 'kind': kind, 'k': 6})
    return [{'text': r['text'], 'cite': ', '.join(filter(None, (r['title'], r['section'], r['page'] and f"p. {r['page']}",
                                                              f"saved {r['fetched']}", r['source_url'])))}
            for r in rows] or 'No match in the saved documents.'


def search_hdb_docs(query: str):
    """Search saved HDB documents: BTO sales exercise annexes (prices, income ceilings, priority schemes, quotas,
    how to apply and book) and project sales brochures (finishes, Optional Component Scheme, renovation rules).
    Keyword search: pass the key terms, with acronyms spelled out ("minimum occupation period", not "MOP").
    Results are the closest matches, not always relevant ones."""
    return search('hdb', query)


def search_app_docs(query: str):
    """Search BTOlab's own documentation: how the sun study, resale value estimate, commute times and maps work,
    their accuracy and limits, and the minimum occupation period (MOP). Keyword search: pass the key terms."""
    return search('app', query)


def list_projects(town: str | None = None, status: Literal['launched', 'upcoming'] | None = None,
                  flat_type: str | None = None):
    """List BTO projects with their slug, launch, whether applications are closed, and launch prices by flat type.
    Filter by town ("Toa Payoh"), status, or flat type ("4-room"). Use it to compare projects or to find a slug."""
    rows = rest('projects', {'select': 'slug:id,name,town,status,launch,classification,units,flat_types,'
                             'availability:data->>availability,note:data->>availabilityNote,'
                             'prices:data->prices,categories:data->categories', 'kind': 'eq.bto', 'order': 'name'})
    out = []
    for r in rows:
        if (town and town.lower() not in (r['town'] or '').lower()) or (status and r['status'] != status) \
                or (flat_type and not any(flat_type.lower() in t.lower() for t in r['flat_types'] or [])):
            continue
        cats = r.pop('categories') or {}
        r['prices'] = {label(cats, c): f"${p['min']:,} to ${p['max']:,}" for c, p in (r['prices'] or {}).items()} or 'not announced yet'
        out.append({k: v for k, v in r.items() if v} | {'cite': f"{r['name']} on BTOlab, {SITE}/web/?p={r['slug']}"})
    return out or 'No project matches those filters.'


def label(cats, code):
    """'2RF1' -> '2-room Flexi (Type 1)'"""
    base = max((c for c in cats if code.startswith(c)), key=len, default=None)
    if not base:
        return code
    return cats[base]['name'] + (f' (Type {code[len(base):]})' if code != base else '')


def get_project(slug: str, fields: list[Field], stack: int | None = None):
    """Exact facts about one project. `slug` comes from list_projects or the page the user is on. Fields:
    overview (address, units, status, facilities, minimum occupation period, earliest
    sale year, subsidy recovery), prices (launch prices,
    waiting time, earliest sale year, nearby resale prices), value (BTOlab's
    estimated resale value today), commute (weekday 8 am minutes to five hubs, bus stops), amenities (nearest of each
    kind, metres in a straight line), sun (direct morning and afternoon sun hours of every stack, least afternoon sun
    first), floor_plans (HDB brochure page of each stack). Pass `stack` to get one stack's sun, value by floor, commute
    and floor plan."""
    rows = rest('projects', {'id': f'eq.{slug}'}) if re.fullmatch(r'[a-z0-9-]+', slug) else []
    if not rows:
        return f'No project has the slug "{slug}". Call list_projects to find it.'
    p, d = rows[0], rows[0]['data']
    stacks = d.get('sun') or []
    if stack is not None:
        stacks = [s for s in stacks if s['stack'] == stack]
        if not stacks:
            return f"{p['name']} has no stack {stack}."
    out = {'name': p['name'], 'cite': f"{p['name']} on BTOlab, data updated {p['updated']}, {SITE}/web/?p={slug}"}
    for f in dict.fromkeys(fields):
        out[f] = FIELDS[f](p, d, stacks, stack) or 'Not available for this project.'
    return out


def overview(p, d, stacks, stack):
    keep = {k: p[k] for k in ('town', 'status', 'launch', 'classification', 'units', 'flat_types')}
    keep |= {k: d.get(k) for k in ('address', 'availability', 'availabilityNote', 'notes', 'brochure')}
    keep |= {'minimumOccupationYears': d.get('mopYears'), 'subsidyRecovery': d.get('subsidyRecovery') and f"HDB takes {d['subsidyRecovery']['pct']}% of the resale price (subsidy recovery, not the resale levy)"}
    cats = d.get('categories') or {}
    keep['earliestSale'] = {label(cats, c): {'keysAbout': s.get('keys'), 'year': s['ends']} for c, s in (d.get('earliestSale') or {}).items() if s.get('ends')}
    keep['facilities'] = sorted({f['name'] for f in d.get('facilities') or []})
    return {k: v for k, v in keep.items() if v}


def prices(p, d, stacks, stack):
    cats, near = d.get('categories') or {}, d.get('resaleComparables') or {}
    sale = d.get('earliestSale') or {}
    return {label(cats, c): {**v, 'nearbyResale': near.get(c), 'keysAbout': sale.get(c, {}).get('keys'),
                             'earliestSaleYear': sale.get(c, {}).get('ends')} for c, v in (d.get('prices') or {}).items()}


def value(p, d, stacks, stack):
    v = d.get('value')
    if not v:
        return None
    rng = lambda t: dict(zip(('estimate', 'low', 'high'), t))
    out = {'asOf': v['asOf'], 'medianErrorPct': v['metrics']['mdape'],
           'meaning': 'What a similar resale flat here would sell for today. Not a forecast of the price after the minimum occupation period.'}
    cats, near = d.get('categories') or {}, d.get('resaleComparables') or {}
    rough = [label(cats, c) for c in d.get('prices') or {} if near and c not in near]
    if rough:                                                     # same rule as rough() in web/value.js
        out['roughMayBeTooHigh'] = rough
    sale = {label(cats, c): s['ends'] for c, s in (d.get('earliestSale') or {}).items() if s.get('ends')}
    if sale:
        out['earliestSaleYear'] = sale                            # given here so the model never works it out itself
    if stack is not None:
        floors = v['byStack'].get(str(stack))
        return {**out, 'byFloor': {f: rng(t) for f, t in floors.items()}} if floors else v['skipped'].get(str(stack))
    return {**out, 'byFlatType': {t: rng(x) for t, x in v['types'].items()}}


def commute(p, d, stacks, stack):
    c = d.get('commute')
    if not c:
        return None
    block = str(stacks[0]['block']) if stack is not None else c['near']
    if block not in c['hubs']:
        block = c['near']
    legs = lambda ls: ', '.join(f'walk {x} min' if how == 'walk' else f'{how} {x}' for how, x in ls)
    hubs = {hub[0]: {'minutes': h[0], 'route': legs(h[1])} if h else 'over 60 minutes'
            for hub, h in zip(c['hubPts'], c['hubs'].get(block, []))}
    return {'asOf': c['asOf'], 'when': c['at'], 'fromBlock': block, 'to': hubs,
            'busStops': [{'name': s['name'], 'metres': s['d'], 'services': [x[0] for x in s['svc']]} for s in c['stops']]}


def amenities(p, d, stacks, stack):
    out = {}
    for a in sorted(d.get('amenities') or [], key=lambda a: a['d']):
        near = out.setdefault(a['cat'], [])
        if len(near) < 3:
            near.append({'name': a['name'], 'metres': a['d']})
    return out and {'meaning': 'Up to three nearest of each kind. metres = straight-line distance, not walking distance.', **out}


def sun(p, d, stacks, stack):
    if not stacks:
        return None
    cats = d.get('categories') or {}                              # names, so RENT reads "Rental (not for sale)"
    rows = [{**s, 'type': label(cats, s['type']), 'afternoonAverage': round(sum(s['afternoon'].values()) / len(s['afternoon']), 1)}
            for s in sorted(stacks, key=lambda s: (sum(s['afternoon'].values()), s['stack']))]
    return {'meaning': "Hours of direct sun on the windows, averaged over the stack's floors, with shadows from neighbouring "
                       'blocks. Sorted by afternoonAverage (the three dates), least first. faces = compass bearing in degrees (90 east, 270 west).', 'stacks': rows}


def floor_plans(p, d, stacks, stack):
    ls = d.get('layouts') or {}
    pages = {no: l['page'] for no, l in ls.items() if stack is None or no == str(stack)}
    if not pages:
        return None if d.get('brochure') else "HDB has not published this project's brochure yet, so there are no floor plans."
    return {'brochure': d.get('brochure'), 'pageByStack': pages}


FIELDS = {f.__name__: f for f in (overview, prices, value, commute, amenities, sun, floor_plans)}
TOOLS = [search_hdb_docs, search_app_docs, get_project, list_projects]
