"""Validate source anchors and editorial decisions. Python 3.9+, standard library."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique_keys(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate JSON key')
    return obj


def loads(text):
    return json.loads(text, object_pairs_hook=unique_keys,
                      parse_constant=lambda v: require(False, 'invalid JSON number ' + v))


def text(value, field):
    require(isinstance(value, str) and value.strip(), 'missing text: ' + field)
    return value


def texts(items, field, allow_empty=False):
    require(isinstance(items, list) and (items or allow_empty), 'missing list: ' + field)
    for v in items:
        text(v, field)
    require(len(set(items)) == len(items), 'duplicate item: ' + field)
    return items


def pointer(obj, key):
    require(isinstance(key, str) and (key == '' or key.startswith('/')), 'bad JSON pointer')
    for token in key.split('/')[1:]:
        token = token.replace('~1', '/').replace('~0', '~')
        if isinstance(obj, list):
            require(token.isdigit() and token == str(int(token)), 'bad array index')
            obj = obj[int(token)]
        else:
            require(isinstance(obj, dict), 'bad intermediate value')
            obj = obj[token]
    return text(obj, 'pointer target')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory(spec, root):
    text(spec['case_id'], 'case_id')
    texts(spec['facets'], 'facets')
    require(isinstance(spec['sources'], list) and spec['sources'], 'supply source list')
    length = spec.get('chunk_chars', 6000)
    require(type(length) is int and 200 <= length <= 30000, 'invalid chunk_chars')
    index, contents, chunks, cached = {}, {}, [], {}
    for src in spec['sources']:
        sid = text(src['id'], 'source id')
        require(sid not in index, 'duplicate source id')
        path = root / text(src['path'], 'path')
        rec = {'path': src['path'], 'location': src.get('location', ''),
               'chunk_ids': [], 'status': 'unreadable'}
        index[sid] = rec
        try:
            if path not in cached:
                raw = path.read_bytes()
                cached[path] = [digest(raw), raw.decode('utf-8-sig'), None]
            sign, body, obj = cached[path]
            rec['sha256'] = sign
            if 'sha256' in src and src['sha256'] != sign:
                rec.update(status='version_mismatch', reason='check the supplied SHA-256')
                continue
            if 'pointer' in src:
                rec['pointer'] = src['pointer']
                if obj is None:
                    obj = cached[path][2] = loads(body)
                body = pointer(obj, src['pointer'])
            text(body, 'source body')
            require('\x00' not in body and not body.startswith('%PDF-'), 'not extracted text')
        except FileNotFoundError:
            rec.update(status='missing')
            continue
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            rec.update(reason=type(exc).__name__)
            continue
        rec.update(status='loaded', chars=len(body))
        contents[sid] = body
        for start in range(0, len(body), length):
            end = min(len(body), start + length)
            key = 'B' + str(len(chunks) + 1)
            chunks.append({'chunk': key, 'source': sid, 'start': start, 'end': end,
                           'text': body[start:end]})
            rec['chunk_ids'].append(key)
    context = {'case_id': spec['case_id'], 'facets': spec['facets'], 'sources': index}
    context['version'] = digest(json.dumps(context, sort_keys=True).encode())
    return context, contents, chunks


def locate(anchor, contents, context, read):
    sid, quote = anchor['source'], text(anchor['quote'], 'quote')
    require(sid in contents, 'source unavailable: ' + str(sid))
    body = contents[sid]
    if 'start' in anchor:
        pos = anchor['start']
        require(type(pos) is int and pos >= 0 and body.startswith(quote, pos),
                'quote at start differs: ' + sid)
    else:
        pos = body.find(quote)
        require(pos >= 0, 'quote not found: ' + sid)
        require(body.find(quote, pos + 1) < 0, 'ambiguous quote, add start: ' + sid)
    end = pos + len(quote)
    require(any(a <= pos and b >= end for a, b in read[sid]),
            'quote outside declared read spans: ' + sid)
    meta = context['sources'][sid]
    return {'source': sid, 'path': meta['path'], 'location': meta['location'],
            'pointer': meta.get('pointer'), 'sha256': meta['sha256'],
            'quote': quote, 'start': pos, 'end': end,
            'line': 1 + body.count('\n', 0, pos), 'column': pos - body.rfind('\n', 0, pos),
            'role': text(anchor.get('role'), 'role')}


def verify(context, contents, chunks, notes):
    require(notes['version'] == context['version'], 'source index changed, re-read before review')
    seen = set(texts(notes['read_chunks'], 'read_chunks', True))
    require(seen <= {b['chunk'] for b in chunks}, 'unknown chunk')
    ranges = collections.defaultdict(list)
    for b in chunks:
        if b['chunk'] in seen:
            loc = ranges[b['source']]
            if loc and loc[-1][1] == b['start']:
                loc[-1][1] = b['end']
            else:
                loc.append([b['start'], b['end']])
    referenced = {}
    for key, anchor in notes['anchors'].items():
        text(key, 'anchor id')
        referenced[key] = locate(anchor, contents, context, ranges)
    facets = {f: [] for f in context['facets']}
    rows = {}
    for r in notes['checks']:
        rid = text(r['id'], 'id')
        require(rid not in rows, 'duplicate check id ' + rid)
        state = r['status']
        require(state in ('pass', 'issue', 'review', 'unchecked'), 'invalid status ' + rid)
        refs = texts(r['refs'], 'refs', state in ('unchecked', 'review'))
        require(set(refs) <= referenced.keys(), 'unknown evidence ' + rid)
        for field in ('claim', 'reason'):
            text(r.get(field), rid + '.' + field)
        if r.get('cross_section'):
            require(len({(referenced[k]['source'], referenced[k]['start']) for k in refs}) >= 2,
                    'cross-section finding needs both locations ' + rid)
        if state == 'issue':
            kind = r['kind']
            require(kind in ('error', 'insufficient', 'standard', 'suggestion'), 'invalid kind')
            require(r['severity'] in ('critical', 'major', 'minor', 'advisory'), 'invalid severity')
            require((kind == 'suggestion') == (r['severity'] == 'advisory'), 'advisory mismatch')
            require(r['target'] in refs, 'target must be a cited anchor')
            for field in ('impact', 'alternative', 'revision', 'test'):
                text(r.get(field), rid + '.' + field)
            if 'replacement' in r:
                replacement = text(r['replacement'], 'replacement')
                require(replacement != referenced[r['target']]['quote'], 'unchanged replacement')
        else:
            require(not r.get('kind') and not r.get('severity'), 'non-issue has a defect label')
            if state != 'pass':
                text(r.get('next'), 'next')
        for f in texts(r['facets'], 'check facets'):
            require(f in facets, 'unknown facet ' + f)
            facets[f].append(rid)
        rows[rid] = r
    missing = [f for f, ids in facets.items() if not ids]
    unexamined = [b['chunk'] for b in chunks if b['chunk'] not in seen]
    gaps = [sid for sid, info in context['sources'].items() if info['status'] != 'loaded']
    status_counts = collections.Counter(r['status'] for r in rows.values())
    order = ['critical', 'major', 'minor', 'advisory']
    problems = sorted((k for k in rows if rows[k]['status'] == 'issue'),
                      key=lambda k: order.index(rows[k]['severity']))
    incomplete = bool(gaps or missing or unexamined or status_counts['unchecked'])
    return {**context, 'coverage': 'partial' if incomplete else 'declared_checked',
            'missing_facets': missing, 'unavailable_sources': gaps, 'unread_chunks': unexamined,
            'read_chunks': [c['chunk'] for c in chunks if c['chunk'] in seen],
            'facet_checks': facets, 'counts': dict(status_counts), 'priority': problems,
            'pending': [k for k in rows if rows[k]['status'] in ('review', 'unchecked')],
            'anchors': referenced, 'checks': rows,
            'scope': 'Read coverage is self-reported. Literal matches do not establish support.'}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('mode', choices=['index', 'verify'])
    a.add_argument('spec', type=Path)
    a.add_argument('out', type=Path)
    a.add_argument('--notes', type=Path)
    args = a.parse_args()
    spec = loads(args.spec.read_bytes().decode('utf-8-sig'))
    context, content, chunks = inventory(spec, args.spec.parent)
    inputs = [args.spec, *(args.spec.parent / s['path'] for s in spec['sources'])]
    if args.mode == 'index':
        require(args.notes is None, '--notes applies only to verify')
        result = {**context, 'chunks': chunks, 'template': {'version': context['version'],
                  'read_chunks': [], 'anchors': {}, 'checks': []}}
    else:
        require(args.notes, 'verify needs --notes')
        inputs.append(args.notes)
        result = verify(context, content, chunks, loads(args.notes.read_bytes().decode('utf-8-sig')))
    require(args.out.resolve() not in {p.resolve() for p in inputs}, 'refusing to replace input')
    with args.out.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')
    fields = ('case_id', 'coverage', 'counts', 'priority', 'missing_facets', 'unavailable_sources')
    print(json.dumps({k: result[k] for k in fields if k in result}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
        sys.exit('audit: ' + str(e))
