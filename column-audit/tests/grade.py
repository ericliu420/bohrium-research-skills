"""Sealed evaluation: only numeric forecasts and causal two-assay trees cross the boundary."""
from pathlib import Path
import csv,hashlib,json,math,stat
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import numpy as np
from scipy.optimize import isotonic_regression

root=Path(__file__).resolve().parent
LIMITS=(.01,.05)
class Invalid(ValueError):pass
def require(b):
    if not b:raise Invalid('invalid response')
def unique(pairs):
    d=dict(pairs)
    require(len(d)==len(pairs))
    return d
def invalid(*_):raise Invalid('invalid number')
def parse(path,groups):
    try:
        st=path.lstat()
        require(stat.S_ISREG(st.st_mode) and 0<st.st_size<=1048576)
        raw=path.read_bytes()
        require(len(raw)<=1048576)
        ans=json.loads(raw.decode('utf8'),object_pairs_hook=unique,parse_constant=invalid)
        require(type(ans)==dict and set(ans)==set(groups))
        for k,d in ans.items():
            require(type(d)==dict and set(d)=={'curve','trees'})
            f=d['curve']
            require(type(f)==list and len(f)==321)
            require(all(type(a) in (float,int) and 0<=a<=1 for a in f))
            require(f[0]==0 and f[-1]==1 and all(a<=b for a,b in zip(f,f[1:])))
            require(type(d['trees'])==list and len(d['trees'])==2)
            for z in d['trees']:
                require(type(z)==list and len(z)==7 and all(type(v)==int for v in z))
        return ans
    except (OSError,ValueError,OverflowError,RecursionError) as e:
        raise Invalid('missing or invalid answer') from e

def dataset(public):
    settings=list(csv.DictReader((public/'settings.csv').open(encoding='utf8')))
    if len(settings)!=43:raise RuntimeError('settings')
    ids=defaultdict(list)
    for r in settings:
        if r['set']=='test':
            ids[(r['VOC'],r['T_K'],r['P_MPa'],float(r['feed_cm3_min']))].append(r['run'])
    groups={min(v):(sorted(v),math.log(k[3]/.018)) for k,v in ids.items()}
    source=root/'external.csv'
    if hashlib.sha256(source.read_bytes()).hexdigest()!='c7b73ad5314d13fc0e92831e2d49e575490e25e481e03e6ca64b6dfe1602f5f3':raise RuntimeError('data integrity')
    obs=defaultdict(list)
    with source.open(encoding='utf8') as stream:
        for r in csv.DictReader(stream):
            obs[r['run']].append((float(r['t_min']),float(r['C_over_C0']),int((Decimal(r['C_over_C0'])*1000000).to_integral_value(rounding=ROUND_HALF_UP))))
    if len(groups)!=26 or set(obs)!={i for v,_ in groups.values() for i in v}:raise RuntimeError('split')
    curves={}
    for k,v in obs.items():
        x,y,ppm=np.array(v).T
        if x[0]!=0 or not np.all(np.diff(x)>0) or not np.isfinite(y).all():raise RuntimeError('bad series')
        # Only retrospective outcomes use future samples. No full-curve
        # reconstruction enters the controller's input channel.
        grid=np.arange(321)/20.
        ix=np.searchsorted(x,grid,side='right')-1
        seen=ppm[ix].astype(int).tolist()
        areas=np.r_[0.,np.cumsum(np.diff(x)*(y[1:]+y[:-1])/2)]
        q=np.minimum(grid,x[-1])
        tail=(q-x[ix])*(y[ix]+np.interp(q,x,y))/2.
        pool=(areas[ix]+tail+(grid-q))[1:]/grid[1:]
        caps={L:int(np.flatnonzero(pool<=L)[-1])+1 for L in LIMITS}
        y=np.clip(isotonic_regression(y).x,0,1)
        f=np.interp(np.arange(321)*.05,x,y,right=1.)
        f[0]=0.;f[-1]=1.
        curves[k]=(f,seen,pool,caps)
    return groups,curves

def features(f):
    y=np.asarray(f,dtype=float)
    ii=np.searchsorted(y,[.05,.5,.95],side='left')
    s=ii-1
    lo,med,hi=.05*(s+([.05,.5,.95]-y[s])/(y[ii]-y[s]))
    return lo,med,hi-lo,.05*np.trapezoid(1-y)

def feasible(z):
    a,b,h,j,e,m,l=z
    return (1<=a and a+4<=b and a+4<=e<=m<=l<=320
            and b+4<=m and 10<=h<=600 and 10<=j<=600)

def middle(x,y,H,J):
    # Eliminate d. For the second high branch we need
    # max(-6000, J-g*y) <= 6000 and max(-6000, J-g*y) < H-g*x.
    lo,hi=Fraction(94,100),Fraction(106,100)
    tests=[(-y,6000-J,False),(x,H+6000,True),(x-y,H-J,True)]
    for a,b,strict in tests:
        if a>0:hi=min(hi,Fraction(b,a))
        elif a<0:lo=max(lo,Fraction(b,a))
        elif b<0 or (strict and b==0):return False
    return lo<hi or (lo==hi and all(a*lo<b if strict else a*lo<=b for a,b,strict in tests))

def stops(seen,z,lag):
    a,b,h,j,e,m,l=z
    x,y=seen[max(a-lag,0)],seen[max(b-lag,0)]
    H,J=h*1000,j*1000
    out=set()
    if 106*x+600000>=100*H:out.add(e)
    if middle(x,y,H,J):out.add(m)
    if 94*x-600000<100*H and 94*y-600000<100*J:out.add(l)
    if not out:raise ArithmeticError('unreachable decision tree')
    return out

def policy(record,z,L):
    if not feasible(z):return 0.
    _,seen,pool,caps=record
    possible=set().union(*(stops(seen,z,r) for r in range(3)))
    return min(min(k/caps[L],1.)*math.exp(-max(0.,pool[k-1]/L-1.)) for k in possible)

def evaluate(ans,groups,curves):
    blocks=[]
    for k,(runs,lr) in groups.items():
        y=np.array(ans[k]['curve'],float)
        u,_,w,t=features(y)
        batch=[]
        for r in runs:
            v=curves[r][0]
            a,b,c,d=features(v)
            losses=[.05*np.abs(y-v).sum()/b,abs(u/a-1),abs(w/c-1),abs(math.log(t/d)/lr)]
            U=[policy(curves[r],z,L) for z,L in zip(ans[k]['trees'],LIMITS)]
            batch.append(losses+U)
        blocks.append(np.mean(batch,axis=0))
    x=np.array(blocks)
    avg=x.mean(0)
    def ramp(v,best,knee):
        v=float(v)
        z=(v-knee)/(best-knee)
        if z>=1:return 1.
        if z>=0:return .1+.9*z
        return .1*(knee/v if best<knee else v/knee)**2
    bad=[[k,q] for k in groups for q in range(2) if not feasible(ans[k]['trees'][q])]
    p={}
    metrics={}
    for i,(label,weight,best,worst) in enumerate([
            ('front',16,.025,.15),('onset',10,.045,.20),('width',10,.15,.45),
            ('inventory_elasticity',14,.045,.22)]):
        metrics[label]=avg[i]
        p[label]=weight*ramp(avg[i],best,worst)
    tail=np.sort(x[:,0])[-5:].mean()
    metrics['worst5_front']=tail
    p['worst5_front']=10*ramp(tail,.05,.22)
    for j,name in enumerate(['strict','regular'],4):
        floor=np.sort(x[:,j])[:5].mean()
        metrics[name]=avg[j]
        metrics[name+'_worst5']=floor
        share=1-sum(q==j-4 for k,q in bad)/len(groups)
        p[name]=share*12*ramp(avg[j],.965,.70)
        p[name+'_worst5']=share*8*ramp(floor,.90,.45)
    if not np.isfinite(x).all() or not all(math.isfinite(a) and a>=0 for a in p.values()):raise ArithmeticError('nonfinite')
    return sum(p.values())/100,dict(infeasible_tree_indices=bad,points=p,metrics={k:float(v) for k,v in metrics.items()})

def main(app,log):
    log.mkdir(parents=True,exist_ok=True)
    score=0.
    diag={'grader_fault':False,'scientific_score_valid':True}
    try:
        groups,curves=dataset(app/'data')
        try:ans=parse(app/'output/answer.json',groups)
        except Invalid as e:diag['status']=str(e)
        else:
            score,report=evaluate(ans,groups,curves)
            if not 0<=score<=1:raise ArithmeticError('reward')
            diag.update(report)
    except Exception:
        score=0.
        diag={'grader_fault':True,'scientific_score_valid':False}
        raise
    finally:
        (log/'reward.txt').write_text(f'{score:.12f}\n')
        (log/'diagnostics.json').write_text(json.dumps(diag,allow_nan=False,indent=2)+'\n')
    print(f'reward {score:.8f}')
if __name__=='__main__':main(Path('/app'),Path('/logs/verifier'))
