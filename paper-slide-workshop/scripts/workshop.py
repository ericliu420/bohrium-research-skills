"""Template-first paper presentations. Supply a reviewed plan, never a whole-slide image."""
import argparse
import collections.abc
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile
import pptx
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.util import Pt


def ensure(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def label(s):
    ensure(isinstance(s, str) and s.strip(), 'expected non-empty string')
    return s


def put(p, v):
    with p.open('x', encoding='utf8') as f:
        json.dump(v, f, indent=2, ensure_ascii=False)


def masters(path):
    with ZipFile(path) as z:
        ensure(z.testzip() is None, 'invalid archive')
        return {k:sha(z.read(k)) for k in z.namelist()
                if k.startswith(('ppt/slideMasters/', 'ppt/slideLayouts/', 'ppt/theme/'))}


def slots(page):
    return [{'idx': p.placeholder_format.idx, 'type': str(p.placeholder_format.type),
             'name': p.name, 'box_pt': [round(v / 12700, 1) if v is not None else None
                                        for v in (p.left, p.top, p.width, p.height)]}
            for p in page.placeholders]


def inspect(path):
    d = pptx.Presentation(path)
    return {'template_sha256':sha(path.read_bytes()), 'size_pt':[d.slide_width.pt, d.slide_height.pt],
            'layouts':[{'master':i, 'layout':j, 'name':l.name, 'slots':slots(l)}
                       for i,m in enumerate(d.slide_masters) for j,l in enumerate(m.slide_layouts)],
            'existing':[{'page':i,'layout':p.slide_layout.name,'slots':slots(p),
                         'shapes':[s.name for s in p.shapes]} for i,p in enumerate(d.slides,1)]}


def anchor(ref, root):
    data = (root / label(ref['file'])).read_bytes()
    body = data.decode('utf-8-sig')
    q = label(ref['quote'])
    pos = ref.get('start', body.find(q))
    ensure(type(pos) is int and pos >= 0 and body.startswith(q, pos), 'quotation mismatch')
    if 'start' not in ref:
        ensure(body.find(q, pos+1) < 0, 'ambiguous quotation, add start')
    label(ref['locator'])
    if 'sha256' in ref:
        ensure(ref['sha256']==sha(data), 'source changed')
    return dict(ref, sha256=sha(data), start=pos, end=pos+len(q), line=1+body.count('\n',0,pos))


def paint_text(sh, value):
    ensure(sh.has_text_frame, 'text placeholder required')
    lines = label(value).split('\n')
    frame = sh.text_frame
    frame.clear()
    for n,line in enumerate(lines):
        para = frame.add_paragraph() if n else frame.paragraphs[0]
        para.text = line
        para.level = 0


def picture(slide, sh, root, f, refs):
    from PIL import Image
    path = root / label(f['file'])
    ensure(f['sha256']==sha(path.read_bytes()), 'wrong figure file')
    ensure(f['kind'] in ('measured','schematic','model','external','illustration'), 'figure type')
    ensure(label(f['number']) in refs[f['source']]['quote'], 'check figure number in original caption')
    label(f['provenance'])
    x,y,w,h = sh.left,sh.top,sh.width,sh.height
    ensure(w and h, 'undefined image box')
    with Image.open(path) as im:
        iw,ih = im.size
    ratio = min(w/iw,h/ih)
    ww,hh = round(iw*ratio), round(ih*ratio)
    # Empty the placeholder without changing the master or cropping the image.
    if sh.has_text_frame:
        sh.text_frame.clear()
    pic = slide.shapes.add_picture(str(path), int(x+(w-ww)/2), int(y+(h-hh)/2), ww, hh)
    pic.name = 'Source ' + label(f['number'])
    return pic


def build(plan, out):
    root = plan.parent
    spec = json.loads(plan.read_text(encoding='utf-8-sig'))
    src = root / label(spec['template'])
    ensure(src.suffix.lower()=='.pptx', 'use a trusted pptx')
    ensure(sha(src.read_bytes())==spec['template_sha256'], 'template changed')
    d = pptx.Presentation(src)
    old = list(d.slides)
    pages = spec['pages']
    ensure(pages and spec['min_pages'] <= len(pages) <= spec['max_pages'], 'page count')
    ensure(all(type(p['seconds']) is int and p['seconds'] > 0 for p in pages), 'timing')
    duration = sum(p['seconds'] for p in pages)
    ensure(duration <= spec['budget_seconds'], 'time budget')
    label(spec['audience'])
    label(str(spec['case_id']))
    sources = {k:anchor(e,root) for k,e in spec['evidence'].items()}
    ensure(spec['mode'] in ('new','edit'), 'mode')
    if spec['mode']=='new':
        # Only for expendable sample slides. Keep master/layout relationships.
        ids = d.slides._sldIdLst
        for rel in list(ids):
            d.part.drop_rel(rel.rId)
            ids.remove(rel)
        old = []
    else:
        ensure(len(pages)>=len(old),'edit requires a plan for every existing page')
    start = 0
    warnings = []
    expected = []
    for n,p in enumerate(pages):
        refs = p['refs']
        ensure(isinstance(refs,list) and refs and set(refs)<=sources.keys(), 'missing page sources')
        for key in ['claim','uncertainty','notes','transition']:
            label(p[key])
        ensure(p['notes'].strip() != p['claim'].strip(), 'notes repeat claim')
        mi,li = p.get('master',0), p['layout']
        ensure(type(mi) is int and mi>=0 and type(li) is int and li>=0,'layout index')
        layout = d.slide_masters[mi].slide_layouts[li]
        slide = old[n] if n<len(old) else d.slides.add_slide(layout)
        ensure(slide.slide_layout.part == layout.part, 'existing slide layout mismatch')
        p.update(start_seconds=start, page=n+1, layout_name=layout.name)
        start += p['seconds']
        used,boxes = set(),[]
        checks=[]
        for a in p['items']:
            idx = a['idx']
            ensure(type(idx) is int and idx not in used, 'duplicate slot')
            ensure(isinstance(a['refs'],list) and a['refs'] and set(a['refs'])<=set(refs),'item refs')
            used.add(idx)
            sh = slide.placeholders[idx]
            ensure(sh.placeholder_format.type not in (PP_PLACEHOLDER.FOOTER,PP_PLACEHOLDER.DATE,PP_PLACEHOLDER.SLIDE_NUMBER),'reserved slot')
            if 'figure' in a:
                f=a['figure']
                ensure(f['source'] in a['refs'] and 'text' not in a, 'figure source')
                ensure(any(f['number'] in b.get('text','') for b in p['items']), 'add visible figure citation')
                sh = picture(slide,sh,root,f,sources)
                checks.append(('picture',f['sha256']))
            else:
                paint_text(sh,a['text'])
                checks.append((idx,a['text']))
            x,y,w,h = sh.left,sh.top,sh.width,sh.height
            if None in [x,y,w,h]:
                warnings.append([n+1,idx,'unknown dimensions'])
                continue
            if min(x,y)<0 or x+w>d.slide_width or y+h>d.slide_height:
                warnings.append([n+1,idx,'outside page'])
            for j,l,t,r,b in boxes:
                if min(r,x+w)>max(l,x) and min(b,y+h)>max(t,y):
                    warnings.append([n+1,idx,'box intersects '+str(j)])
            boxes.append((idx,x,y,x+w,y+h))
            if 'text' in a:
                estimated=sum(max(1,len(line)*20*12700/max(w,1)) for line in a['text'].split('\n'))
                if estimated*Pt(24)>h:
                    warnings.append([n+1,idx,'check density at actual template font'])
        ensure(any(isinstance(k,int) for k,v in checks), 'require editable text on each slide')
        notes = '\n'.join([p['notes'],p['transition']])
        slide.notes_slide.notes_text_frame.text = notes
        expected.append((checks,notes,str(layout.part.partname)))
    out.mkdir(parents=True,exist_ok=False)
    deck=out/'talk.pptx'
    d.save(deck)
    copy=pptx.Presentation(deck)
    ensure(len(copy.slides)==len(pages), 'failed page check')
    for page,(checks,notes,layout) in zip(copy.slides, expected):
        ensure(str(page.slide_layout.part.partname)==layout,'layout link')
        ensure(page.notes_slide.notes_text_frame.text==notes,'notes changed')
        for k,v in checks:
            if k=='picture':
                ensure(any(sha(s.image.blob)==v for s in page.shapes if hasattr(s,'image')),'image missing')
            else:
                ensure(page.placeholders[k].text==v,'text changed')
    before,after=masters(src),masters(deck)
    diffs=[k for k,v in before.items() if after.get(k)!=v]
    if diffs:
        warnings.append(['template','check serialization differences',diffs])
    put(out/'map.json',dict(spec,evidence=sources,total_seconds=duration,warnings=warnings,
                             python_pptx=pptx.__version__,pptx_sha256=sha(deck.read_bytes()),
                             original_master_files=before,exported_master_files=after,
                             render_status='requires independent PDF and visual inspection'))
    print(len(pages),'pages,',duration,'seconds,',len(warnings),'warnings,',len(diffs),'template changes')


def render(out):
    deck=(out/'talk.pptx').resolve()
    meta=json.loads((out/'map.json').read_text(encoding='utf8'))
    ensure(sha(deck.read_bytes())==meta['pptx_sha256'],'deck changed')
    pdf=deck.with_suffix('.pdf')
    ensure(not pdf.exists(), 'choose a fresh output')
    office=shutil.which('soffice') or shutil.which('libreoffice')
    ensure(office, 'No LibreOffice. Use an approved local renderer and run check.')
    with tempfile.TemporaryDirectory() as tmp:
        result=subprocess.run([office,'-env:UserInstallation='+Path(tmp).resolve().as_uri(),
                          '--headless','--convert-to','pdf','--outdir',str(deck.parent),str(deck)],
                          capture_output=True,check=True,timeout=120)
    ensure(pdf.is_file() and pdf.stat().st_size>0,'conversion failed')
    print('PDF created. Run check and inspect every page.')


def check(out):
    import pymupdf as pdf
    deck=out/'talk.pptx'
    meta=json.loads((out/'map.json').read_text(encoding='utf8'))
    ensure(sha(deck.read_bytes())==meta['pptx_sha256'],'deck changed')
    src=deck.with_suffix('.pdf')
    rows=[]
    with pdf.open(src) as doc:
        ensure(len(doc)==len(meta['pages']), 'PDF count mismatch')
        for pg,p in zip(doc,meta['pages']):
            name='page-%03d.png'%(pg.number+1)
            pg.get_pixmap(matrix=pdf.Matrix(1.5,1.5),alpha=False).save(out/name)
            plain=''.join(pg.get_text().split())
            missing=[a['idx'] for a in p['items'] if 'text' in a and any(
                     ''.join(line.split()) not in plain for line in a['text'].splitlines())]
            rows.append({'preview':name,'missing_or_reordered_text':missing,
                         'fonts':sorted({f[3] for f in pg.get_fonts()})})
    put(out/'render.json',{'pdf_sha256':sha(src.read_bytes()),'pages':rows,
                           'status':'rendered, visual review required'})
    print(len(rows),'previews,',sum(len(r['missing_or_reordered_text']) for r in rows),'text warnings')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['inspect','build','render','check'])
    parser.add_argument('path',type=Path)
    parser.add_argument('out',type=Path,nargs='?')
    a=parser.parse_args()
    if a.mode=='inspect':
        print(json.dumps(inspect(a.path),ensure_ascii=False,indent=2))
    elif a.mode=='build':
        ensure(a.out, 'need output directory')
        build(a.path,a.out)
    elif a.mode=='render':
        render(a.path)
    else:
        check(a.path)
