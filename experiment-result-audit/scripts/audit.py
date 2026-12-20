"""Result audit 1.0. One quantitative outcome per invocation. Python 3.9+."""
import argparse, hashlib, json, math, statistics as st, sys
from collections import defaultdict
from pathlib import Path


def require(test, msg):
    if not test:
        raise ValueError(msg)


def unique(items):
    o = {}
    for k,v in items:
        require(k not in o, 'duplicate key: '+k)
        o[k]=v
    return o


def number(v):
    require(type(v) in (float,int) and math.isfinite(v), 'finite JSON number required')
    return float(v)


def label(x):
    require(isinstance(x,str) and x.strip(),'missing string id or reference')
    return x


def scale(v,u,axis):
    if u == axis['unit']:
        return number(v)
    f=axis.get('scales',{}).get(u)
    require(f is not None and number(f)>0,'unknown or invalid unit '+str(u))
    return number(v)*f


def describe(v):
    return dict(n=len(v),mean=st.mean(v) if v else None,median=st.median(v) if v else None,
                range=[min(v),max(v)] if v else None,sd=st.stdev(v) if len(v)>1 else None)


def extract(r,c):
    # Do not bridge missing intervals or silently re-order a trace.
    flags=[]
    used=[]
    for i,p in enumerate(r['points']):
        try:
            location=label(p['ref'])
            if p.get('status','ok')!='ok':
                flags.append([i,location,p.get('status')])
                continue
            y=scale(p['y'],p['yu'],c['y'])
            x=None if c['feature']=='value' else scale(p['x'],p['xu'],c['x'])
            used.append((x,y,location,i))
        except (ValueError,KeyError,TypeError) as exc:
            flags.append([i,p.get('ref'),str(exc)])
    out=dict(id=r['id'],group=r['group'],unit_id=r['unit_id'],source=r['source'],
             context=r.get('context',{}),count=len(r['points']),errors=flags,value=None)
    if flags or not used:
        out['reason']='incomplete series, no interpolation'
        return out
    mode=c['feature']
    if mode=='value':
        require(len(used)==1,'value needs one reading per record')
        out.update(value=used[0][1],reference=used[0][2])
        return out
    raw=used
    if 'window' in c:
        a,b=map(number,c['window'])
        require(a<b,'window bounds')
        used=[p for p in raw if a<=p[0]<=b]
    if len(used)<2:
        out['reason']='insufficient points in range'
        return out
    x,y,loc,idx=zip(*used)
    step=[b-a for a,b in zip(x,x[1:])]
    out.update(span=[x[0],x[-1]],refs=[loc[0],loc[-1]],points_used=len(used),
               non_increasing=sum(h<=0 for h in step),
               jumps=sum(b!=a+1 for a,b in zip(idx,idx[1:])))
    if mode=='peak':
        top=max(y)
        ii=[k for k,v in enumerate(y) if v==top]
        out.update(value=top,peak_refs=[loc[k] for k in ii],peak_x=[x[k] for k in ii],
                   touches_edge=any(k in (0,len(y)-1) for k in ii))
    elif out['non_increasing'] or out['jumps']:
        out['reason']='non-increasing or disjoint x in analysis window'
    elif mode=='area':
        out['value']=math.fsum(h*(a+b)/2 for h,a,b in zip(step,y,y[1:]))
    elif mode=='slope':
        mx,my=st.mean(x),st.mean(y)
        beta=math.fsum((u-mx)*(v-my) for u,v in zip(x,y))/math.fsum((u-mx)**2 for u in x)
        out.update(value=beta,intercept=my-beta*mx,
                   residual_rms=math.sqrt(st.mean(((v-my)-beta*(u-mx))**2 for u,v in zip(x,y))))
    return out


def diagnosis(values, policy):
    desc=describe(list(values.values()))
    n=desc['n']
    median=desc['median']
    mad=st.median(abs(v-median) for v in values.values()) if n else None
    desc.update(mad=mad,flags=[],sensitivity=[])
    for key,v in sorted(values.items()):
        delta=v-median
        z=.6744897501960817*delta/mad if mad else None
        loo=(n*desc['mean']-v)/(n-1) if n>1 else None
        desc['sensitivity'].append(dict(unit_id=key,value=v,minus_median=delta,
                robust_score=z,without_mean=loo,mean_shift=loo-desc['mean'] if n>1 else None))
        for side in ('lower','upper','abs_robust'):
            if side not in policy:
                continue
            bound=number(policy[side])
            if side=='abs_robust':
                require(bound>0,'positive robust bound required')
                if n<policy.get('min_n',5) or z is None:
                    continue
                gap=abs(z)-bound
            else:
                gap=bound-v if side=='lower' else v-bound
            if gap>0:
                desc['flags'].append(dict(unit_id=key,value=v,test=side,threshold=bound,
                                          exceedance=gap,basis=policy['basis']))
    if 'abs_robust' in policy and (n<policy.get('min_n',5) or not mad):
        desc['robust_unavailable']='too few units or zero MAD'
    return desc


def summarize(obj):
    cfg=obj['config']
    for k in ('case_id','outcome','basis','result_unit','unit_definition'):
        label(cfg[k])
    require(cfg['feature'] in ('value','peak','area','slope'),'unsupported feature')
    require(cfg['reduction'] in ('reject','mean','median'),'bad replicate rule')
    group_order=cfg['groups']
    require(group_order and len(set(map(label,group_order)))==len(group_order),'bad group order')
    require(cfg['comparison'] in ('paired','unpaired','none'),'missing comparison design')
    require(cfg['comparison']=='none' or cfg['control'] in group_order,'bad reference')
    ids=set()
    features=[]
    units=defaultdict(list)
    ledger=[]
    values={k:{} for k in group_order}
    rule=cfg.get('threshold',{})
    if rule:
        label(rule['basis'])
        require(set(rule)<=set(['lower','upper','abs_robust','min_n','basis']),'bad threshold key')
        require(type(rule.get('min_n',5))==int and rule.get('min_n',5)>=3,'min_n at least 3')
        if 'lower' in rule and 'upper' in rule:
            require(number(rule['lower'])<=number(rule['upper']),'inverted bounds')
    for row in obj['records']:
        for k in ('id','group','unit_id','source'):
            label(row[k])
        require(row['group'] in group_order,'unexpected group')
        require(row['id'] not in ids,'duplicate record id')
        ids.add(row['id'])
        f=extract(row,cfg)
        features.append(f)
        units[(f['group'],f['unit_id'])].append(f)
    for (group,u),Fs in sorted(units.items()):
        samples=[a['value'] for a in Fs]
        item=dict(group=group,unit_id=u,records=[a['id'] for a in Fs],value=None)
        if None in samples:
            item['reason']='one or more readings not usable'
        elif len(samples)>1 and cfg['reduction']=='reject':
            item['reason']='repeated unit needs explicit reduction rule'
        else:
            value=(st.median if cfg['reduction']=='median' else st.mean)(samples)
            values[group][u]=value
            item.update(value=value,within=describe(samples))
        ledger.append(item)
    summaries={g:diagnosis(d,rule) for g,d in values.items()}
    contrasts=[]
    control=cfg.get('control')
    for g in group_order:
        if g==control or cfg['comparison']=='none':
            continue
        a,b=values[g],values[control]
        contrast=dict(group=g,reference=control,direction='group minus reference')
        if cfg['comparison']=='paired':
            d={u:a[u]-b[u] for u in sorted(a.keys() & b.keys())}
            contrast.update(deltas=d,summary=diagnosis(d,{}),
                only_group=sorted(a.keys()-b.keys()),only_reference=sorted(b.keys()-a.keys()))
            if d:
                contrast.update(positive=sum(v>0 for v in d.values()),
                    negative=sum(v<0 for v in d.values()),ties=sum(v==0 for v in d.values()))
        else:
            contrast.update(mean_gap=st.mean(a.values())-st.mean(b.values()) if a and b else None,
                            check_shared_ids=sorted(a.keys() & b.keys()))
        contrasts.append(contrast)
    trends=[]
    for a,b in zip(group_order,group_order[1:]):
        v,w=summaries[a]['mean'],summaries[b]['mean']
        trends.append({'from':a,'to':b,'unpaired_mean_change':w-v if None not in (v,w) else None})
    return dict(config=cfg,records=features,units=ledger,groups=summaries,
        unavailable_units=[r for r in ledger if r['value'] is None],
        empty_groups=[k for k,v in values.items() if not v],
        adjacent_descriptive_only=trends,contrasts=contrasts,
        scope='Descriptive only. No automatic causation, exclusions or confidence claims.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    raw=a.plan.read_bytes()
    result=summarize(json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique))
    result['input_sha256']=hashlib.sha256(raw).hexdigest()
    blob=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        f.write(blob+'\n')
    print(json.dumps(dict(records=len(result['records']),units=len(result['units']),
          unavailable=len(result['unavailable_units']),empty=result['empty_groups'])))


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError,AttributeError) as exc:
        sys.exit(type(exc).__name__+': '+str(exc))
