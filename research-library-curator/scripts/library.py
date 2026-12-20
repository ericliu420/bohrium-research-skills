#!/usr/bin/env python3
"""Offline library curator 1.0, Python 3.9+. No in-place edits."""
import argparse, shutil, sys, tempfile, json, os
from pathlib import Path
from catalog import check, plain, read, sha, compile_rows, scan, encode, filetext, draft, norm, classify


def separate(a, b):
    check(a!=b and a not in b.parents and b not in a.parents, 'use disjoint trees')


def put(p, data):
    with p.open('xb') as out:
        out.write(data)


def ensure_copy(src, dst, digest):
    plain(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    changed = False
    if not dst.exists():
        with src.open('rb') as inp, dst.open('xb') as out:
            shutil.copyfileobj(inp, out)
        changed = True
    check(dst.is_file() and sha(dst)==digest, 'copy mismatch or collision: '+str(dst))
    return changed


def indexed(row, location):
    data = {k:row.get(k) for k in ('id','original','destination','metadata','tags','aliases',
                                  'version','relations','action','duplicate_of')}
    doc, state = filetext(location)
    return {'id':row['id'],'fields':data,'state':state,'body':doc.splitlines()}


def inventory_hashes(root):
    snap = scan(root)
    check(not snap['issues'], 'unreadable or linked item in deliverable')
    return {n:v['sha256'] for n,v in snap['files'].items()}


def safe_join(root, name):
    p = plain(root/name)
    check(not Path(name).is_absolute() and root in p.parents and p.relative_to(root).as_posix()==name,
          'unsafe path: ' + name)
    return p


def verify(root):
    hashes = inventory_hashes(root)
    record = read(root/'catalog.json')
    events = read(root/'operations.json')
    index = read(root/'index.json')
    mapped, copies, rebuilt = {}, {}, []
    check(set(hashes)=={'catalog.json','operations.json','index.json','plan.json'} |
          {'files/'+x['destination'] for x in record['rows'] if x['destination']}, 'file set mismatch')
    plan = read(root/'plan.json')
    check(record['case_id']==plan['case_id'] and record['issues']==plan['snapshot']['issues'],
          'case/issue mismatch')
    for row in record['rows']:
        src, dest = row['original'], row['destination']
        check(src not in mapped and plan['snapshot']['files'][src]==row['input'], 'inventory mismatch')
        mapped[src] = row['input']['sha256']
        if not dest:
            check(row['action']=='skip','unexplained omission')
            continue
        location = safe_join(root/'files', dest)
        check(hashes['files/'+dest]==mapped[src], 'archived bytes differ: '+src)
        copies.setdefault(dest, mapped[src])
        rebuilt.append(indexed(row,location))
    check(set(mapped)==set(plan['snapshot']['files']), 'incomplete coverage')
    check(index==rebuilt, 'stale index')
    check(events==journal(record['rows']), 'inconsistent event record')
    return {'files_seen':len(mapped), 'stored':len(copies), 'indexed':len(index),
            'issues':len(record['issues']), 'manifest_sha256':hashes['catalog.json'],
            'held':sum(r['action']=='hold' for r in record['rows']),
            'skipped':len(mapped)-len(index)}


def journal(rows):
    log, seen = [], set()
    for row in rows:
        dest = row['destination']
        op = 'skip' if not dest else 'alias' if dest in seen else 'copy'
        log.append(dict(op=op, original=row['original'], destination=dest, id=row['id'],
                        sha256=row['input']['sha256'], reason=row['reason'], status=row['action']))
        seen.add(dest)
    return log


def publish(root, planfile, out):
    separate(root,out)
    check(planfile.is_file() and out not in planfile.parents, 'bad plan location')
    plan = read(planfile)
    check(plan['snapshot']==scan(root), 'source changed since scan, make a new plan')
    rows = compile_rows(root,plan)
    record = dict(case_id=plan['case_id'], rows=rows, issues=plan['snapshot']['issues'])
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.curate-',dir=out.parent) as td:
        stage = Path(td)/'ready'
        stage.mkdir()
        index = []
        for r in rows:
            if not r['destination']:
                continue
            src = safe_join(root,r['original'])
            dst = safe_join(stage/'files', r['destination'])
            ensure_copy(src, dst, r['input']['sha256'])
            index.append(indexed(r,dst))
        for name, data in [('plan',plan),('catalog',record),('operations',journal(rows)),('index',index)]:
            put(stage/(name+'.json'),encode(data))
        summary = verify(stage)
        check(scan(root)==plan['snapshot'], 'source changed during run')
        if out.exists():
            check(out.is_dir() and inventory_hashes(out)==inventory_hashes(stage),
                  'existing archive differs, choose a new empty destination path')
            summary['published']='unchanged'
        else:
            stage.rename(out)
            summary['published']='created'
    return summary


def restore(root, out):
    separate(root,out)
    check(not out.exists(), 'restore requires a new destination')
    state = verify(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.replay-',dir=out.parent) as td:
        stage = Path(td)/'ready'
        stage.mkdir()
        expected = {}
        for event in read(root/'operations.json'):
            if not event['destination']:
                continue
            rel = event['original']
            h = event['sha256']
            ensure_copy(safe_join(root/'files',event['destination']),safe_join(stage,rel),h)
            expected[rel]=h
        check(inventory_hashes(stage)==expected, 'incomplete restore')
        stage.rename(out)
    return dict(state, restored=len(expected), hashes_match=True,
                scope='archived file bytes and relative paths only')


def search(root, terms):
    verify(root)
    words = list(dict.fromkeys(norm(x) for x in terms))
    check(all(words), 'blank search term')
    hits=[]
    for record in read(root/'index.json'):
        found = {}
        for field, raw in record['fields'].items():
            entries = raw.items() if isinstance(raw, dict) else [(None, raw)]
            for key,value in entries:
                if value is None:
                    continue
                s = norm(str(value))
                for w in words:
                    if w in s:
                        found.setdefault(w,dict(field=field if key is None else field+'.'+key,value=value))
        body_count=0
        for n,line in enumerate(record['body'],1):
            s = norm(line)
            for w in words:
                if w in s:
                    body_count+=1
                    found.setdefault(w,dict(line=n,quote=line))
        if len(found)==len(words):
            hits.append(dict(id=record['id'], destination=record['fields']['destination'],
                             original=record['fields']['original'], duplicate_of=record['fields']['duplicate_of'],
                             matches=found, body_hits=body_count))
    hits.sort(key=lambda x:(-x['body_hits'],x['id']))
    return dict(terms=words, hits=hits, scope='indexed fields and decoded lines, literal AND')


def suggest(root, planfile, output):
    separate(root,output)
    plan = read(planfile)
    check(plan['snapshot']==scan(root),'source changed')
    assigned=0
    for path,note in plan['notes'].items():
        if note['action']!='hold' or note['reason']!='awaiting review' or note['folder'] or note['tags']:
            continue
        body,_ = filetext(safe_join(root,path))
        hits = classify(body,plan['rules'])
        folders = {tuple(h['folder']) for h in hits if h['folder']}
        if hits:
            note['tags']=sorted({h['tag'] for h in hits})
            note['evidence']['tags']=hits
            note['reason']='ambiguous or unspecified folder'
        if len(folders)==1:
            note.update(action='file', folder=list(next(iter(folders))), reason='one folder in rule matches')
            note['evidence']['folder']=hits
            assigned+=1
    put(output,encode(plan))
    return {'assigned_by_rules':assigned, 'review_before_apply':True}


def main():
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest='cmd',required=True)
    for name,args in [('scan',['root','plan']),('apply',['root','plan','archive']),
                      ('suggest',['root','plan','out']),('verify',['root']),('restore',['root','out']),('search',['root'])]:
        cmd=sub.add_parser(name)
        for k in args:
            cmd.add_argument(k, type=plain)
        if name=='search':
            cmd.add_argument('terms',nargs='+')
    a=ap.parse_args()
    if a.cmd=='scan':
        separate(a.root,a.plan)
        plan = draft(a.root)
        put(a.plan,encode(plan))
        return dict(files=len(plan['notes']), issues=plan['snapshot']['issues'])
    if a.cmd=='apply':
        return publish(a.root,a.plan,a.archive)
    if a.cmd=='suggest':
        return suggest(a.root,a.plan,a.out)
    if a.cmd=='restore':
        return restore(a.root,a.out)
    if a.cmd=='search':
        return search(a.root,a.terms)
    return verify(a.root)


if __name__=='__main__':
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
        print(type(exc).__name__,str(exc),file=sys.stderr)
        sys.exit(2)
