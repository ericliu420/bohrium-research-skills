"""Research library curator 1.0. Read-only inventory and deterministic planning."""
from __future__ import annotations
import hashlib, json, os, re, stat, unicodedata
from pathlib import Path
from collections import defaultdict


def check(ok, message):
    if not ok:
        raise ValueError(message)


def distinct(items):
    result = {}
    for k, v in items:
        check(k not in result, 'duplicate key: ' + k)
        result[k] = v
    return result


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'), object_pairs_hook=distinct)


def encode(x):
    return (json.dumps(x, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as inp:
        for buf in iter(lambda: inp.read(1024 * 1024), b''):
            h.update(buf)
    return h.hexdigest()


def norm(s):
    return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())


def islink(p):
    return p.is_symlink() or bool(getattr(p.lstat(), 'st_file_attributes', 0) & 1024)


def plain(p):
    p = Path(os.path.abspath(p))
    for q in (*reversed(p.parents), p):
        if os.path.lexists(q):
            check(not islink(q), 'link or junction rejected: ' + str(q))
    return p


def filetext(p):
    if p.stat().st_size > 8 * 1024 * 1024:
        return '', 'too_large_for_text_index'
    raw = p.read_bytes()
    if not raw:
        return '', 'empty'
    if raw.startswith(b'%PDF'):
        return '', 'pdf_needs_inspection'
    if b'\0' in raw:
        return '', 'binary_or_non_utf8'
    try:
        s = raw.decode('utf-8-sig')
    except UnicodeError:
        return '', 'non_utf8'
    if '\ufffd' in s:
        return '', 'suspect_encoding'
    return s, 'text' if s.strip() else 'blank'


def scan(root):
    root = plain(root)
    check(root.is_dir(), 'not a directory')
    entries, issues, dirs = {}, [], []
    def walk(d):
        path = d.relative_to(root).as_posix()
        try:
            children = sorted(d.iterdir(), key=lambda p: p.name)
            dirs.append(path)
        except OSError as e:
            issues.append([path, type(e).__name__])
            return
        for p in children:
            rel = p.relative_to(root).as_posix()
            try:
                st = p.lstat()
                if islink(p):
                    issues.append([rel, 'link_skipped'])
                elif stat.S_ISDIR(st.st_mode):
                    walk(p)
                elif stat.S_ISREG(st.st_mode):
                    h = sha(p)
                    _, state = filetext(p)
                    entries[rel] = dict(sha256=h, bytes=st.st_size,
                        mode=oct(stat.S_IMODE(st.st_mode)), readable=True,
                        writable=os.access(p, os.W_OK), format=p.suffix.lower(), text_state=state)
                else:
                    issues.append([rel, 'special_file_skipped'])
            except (OSError, UnicodeError) as e:
                issues.append([rel, type(e).__name__])
    walk(root)
    return {'files': entries, 'directories': dirs, 'issues': issues}


def draft(root):
    snapshot = scan(root)
    return {'schema': 1, 'case_id': '', 'snapshot': snapshot, 'rules': [], 'synonyms': {},
            'notes': {p: {'id': '', 'metadata': {}, 'evidence': {}, 'tags': [],
                          'folder': [], 'version': None, 'relations': [], 'aliases': [],
                          'action': 'hold', 'reason': 'awaiting review'}
                      for p in snapshot['files']}}


def safe(s):
    s = re.sub(r'[\x00-\x1f\\/:*?"<>|]', '_', unicodedata.normalize('NFC', str(s)))
    s = re.sub(r'\s+', ' ', s)[:60].strip(' .') or 'unknown'
    if re.match(r'^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)', s, re.I):
        s = '_' + s
    return s


def doi_key(value):
    return re.sub(r'^(https?://(dx\.)?doi\.org/|doi\s*:)\s*', '', norm(value or ''))


def classify(text, rules):
    # Preserve original text and first evidence location for each rule.
    hits = []
    for rule in rules:
        check(rule.get('terms') and all(isinstance(v, str) and v.strip() for v in rule['terms']),
              'empty rule')
        terms = [norm(v) for v in rule['terms']]
        for n, line in enumerate(text.splitlines(), 1):
            s = norm(line)
            if all(term in s for term in terms):
                hits.append(dict(tag=rule['tag'], folder=rule.get('folder', []),
                                 terms=rule['terms'], line=n, quote=line))
                break
    return hits


def strings(items):
    return isinstance(items, list) and all(isinstance(s, str) and s.strip() for s in items)


def compile_rows(root, plan):
    check(plan['schema'] == 1 and plan['case_id'], 'missing case_id or unsupported schema')
    snap = plan['snapshot']
    check(set(plan['notes']) == set(snap['files']), 'notes must cover every path')
    vocab = {norm(k): v for k,v in plan['synonyms'].items()}
    rows, seen, names, groups, keys = [], set(), set(), defaultdict(list), defaultdict(list)
    for original, f in sorted(snap['files'].items()):
        note = plan['notes'][original]
        check(note['action'] in ['file','hold','skip'] and note['reason'].strip(), original + ': action/reason')
        check(all(strings(note[k]) for k in ['tags','aliases','folder']), original + ': tags/aliases/folder')
        ident = note['id'] or 'p-' + hashlib.sha256(original.encode()).hexdigest()[:16]
        check(isinstance(ident, str) and ident not in seen, 'duplicate or invalid id')
        seen.add(ident)
        meta = note['metadata']
        check(isinstance(meta, dict) and isinstance(note['evidence'], dict), 'metadata/evidence')
        row = dict(note, id=ident, original=original, input=f, destination=None, warnings=[],
                   suggestions=[], duplicate_of=None, review_candidates=[])
        if note['action']=='skip':
            rows.append(row)
            continue
        text, _ = filetext(root / original)
        hits = classify(text, plan['rules'])
        row['suggestions'] = hits
        row['tags'] = sorted({vocab.get(norm(v), norm(v)) for v in note['tags']})
        for k, v in meta.items():
            if v not in (None, '', []) and not note['evidence'].get(k):
                row['warnings'].append('unlocated metadata: ' + k)
        for key in ('tags','folder','version','aliases','relations'):
            if note.get(key) and not note['evidence'].get(key):
                row['warnings'].append('unlocated ' + key)
        if note['action']=='file' and not note['folder']:
            row['warnings'].append('no folder')
        if row['warnings'] and note['action']=='file':
            row['action']='hold'
        directory = note['folder'] if row['action']=='file' else ['_review']
        folder = '/'.join(safe(v) for v in directory)
        stem = note.get('stem') or '-'.join(safe(meta.get(k) or 'unknown') for k in ('author','year','title'))
        ext = Path(original).suffix
        ext = '.' + safe(ext[1:]) if ext else ''
        name = folder + '/' + safe(stem)
        dest = name + ext
        k = 1
        while norm(dest) in names:
            k += 1
            dest = name + '--' + str(k) + ext
        names.add(norm(dest))
        row['destination'] = dest
        if f['bytes']:
            groups[f['sha256']].append(row)
        if meta.get('doi'):
            keys['doi:' + doi_key(meta['doi'])].append(row)
        if meta.get('title'):
            keys['title:' + norm(meta['title'])].append(row)
        rows.append(row)
    for members in groups.values():
        if len(members) < 2:
            continue
        primary = [r for r in members if r.get('primary') is True]
        check(len(primary) <= 1, 'multiple primary copies for a digest')
        chosen = (primary or [r for r in members if r['action']=='file'] or members)[0]
        for r in members:
            if r is not chosen:
                r['duplicate_of'] = chosen['id']
                if plan.get('collapse_exact') and r['action']==chosen['action']=='file':
                    r['destination'] = chosen['destination']
    for key, members in keys.items():
        if len(members)>1:
            for a in members:
                for b in members:
                    if b['input']['sha256']!=a['input']['sha256']:
                        a['review_candidates'].append({'other':b['id'], 'shared':key})
    for row in rows:
        for link in row['relations']:
            check(link['target'] in seen-{row['id']} and link['type'] and link['source'],
                  'unresolved relation: ' + row['id'])
    return rows
