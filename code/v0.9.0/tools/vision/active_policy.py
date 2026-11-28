"""Offline pilot only. No private files or historical test. Costs are assumed.
Outer LOCO; inner LOCO scores estimate finite-horizon query value. A policy
receives only the current observation; exact equality is a visible feature.
"""
from __future__ import annotations
import argparse,csv,hashlib,json,uuid
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from PIL import Image
import cv2
RUN='active_pilot_c3a305c53455999721d0404c76bf0cfb'
ACTION={'type':'buy','payload':{'shop_row':0}}
VIEWS=('initial','bag','shop','both')
COSTS=((.03,.08),(.08,.03),(.12,.12),(.25,.25))
POLICIES=('forced','reject','always_bag','always_shop','always_both','random','confidence_bag','confidence_shop','confidence_bag_then_shop','value_one','value_sequential')
FP,FN,REJECT=5.,1.,.2
SEED=20261124

def req(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def rows(p): return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
def rgb(p):
    with Image.open(p) as im:
        req(im.format=='PNG' and im.size==(960,540),'invalid RGB frame')
        return np.asarray(im.convert('RGB'))

def load(root,supervision):
    req((root/'COMPLETE').read_text(encoding='utf-8').strip()=='sf-active-pilot-1','incomplete pilot')
    public=(root/'public').resolve(); manifest=public/'observations.jsonl'; ob=rows(manifest)
    s=json.loads(supervision.read_text(encoding='utf-8'))
    req(set(s)=={'schema','source_run','public_manifest_sha256','rows'} and s['schema']=='sf-active-supervision-1' and s['source_run']==root.name and s['public_manifest_sha256']==sha(manifest.read_bytes()),'supervision provenance')
    y={}
    for x in s['rows']:
        req(set(x)=={'sample_id','label','group'} and type(x['label']) is int and x['label'] in (0,1) and type(x['group']) is int and x['group'] in range(6) and x['sample_id'] not in y,'supervision schema')
        y[x['sample_id']]=(x['label'],x['group'])
    req(len(y)==len(ob)==120 and Counter(y.values())==Counter({(l,g):10 for g in range(6) for l in (0,1)}),'pilot group counts')
    out=[]; seen=set()
    for o in ob:
        sid=o['sample_id']; req(isinstance(sid,str) and len(sid)==32 and all(c in '0123456789abcdef' for c in sid) and sid in y and sid not in seen,'ID join')
        req(set(o)=={'sample_id','action','frames','queries'} and o['action']==ACTION and set(o['queries'])=={'inspect_bag','refresh_shop'},'public schema')
        rel=[f'frames/{sid}/{n}.png' for n in ('pre','post','inspect_bag','refresh_shop')]
        req(o['frames']==rel[:2] and [o['queries'][k] for k in ('inspect_bag','refresh_shop')]==rel[2:],'frame path')
        paths=tuple((public/p).resolve() for p in rel)
        req(all(p.is_relative_to(public/'frames') and p.is_file() for p in paths),'unsafe frame path')
        seen.add(sid); out.append((sid,*y[sid],paths))
    return out,{'public_manifest_sha256':sha(manifest.read_bytes()),'supervision_sha256':sha(supervision.read_bytes())}

# All features are derived from revealed RGB. No raw digest, ID, group or regime
# enters the classifier. The cache is per exact pixel content, not a label lookup.
def frame_feature(a,b):
    def hist(x): return np.concatenate([np.bincount(x[:,:,i].ravel()//16,minlength=16)/float(x.shape[0]*x.shape[1]) for i in range(3)])
    # Local region summaries preserve HUD/merchant and bag cues; fixed grid.
    d=b.astype(np.float32)-a.astype(np.float32)
    h0,h1=hist(a),hist(b)
    return np.r_[h0,h1,h1-h0,np.abs(h1-h0),cv2.resize(d,(16,9),interpolation=cv2.INTER_AREA).ravel()/255.,cv2.resize(np.abs(d),(16,9),interpolation=cv2.INTER_AREA).ravel()/255.].astype(np.float64)

class Revealed:
    def __init__(self,paths,reader=rgb):
        self.paths=paths; self.reader=reader; self.images={}; self.hashes={}; self.vec={}; self.reads=[]
        self._open(0); self._open(1)
    def _open(self,i):
        if i not in self.images:
            a=self.reader(self.paths[i]); self.images[i]=a; self.hashes[i]=sha(a.tobytes()); self.reads.append(i)
    def query(self,name):
        req(name in ('bag','shop'),'unknown query')
        i=2 if name=='bag' else 3
        req(i not in self.images and not (i==2 and 3 in self.images),'duplicate or reverse query')
        self._open(i)
    def replay(self,i):
        req(i in self.images,'unrevealed image'); return self.hashes[0]==self.hashes[i]
    def feature(self,i):
        req(i in self.images,'unrevealed feature')
        if i not in self.vec: self.vec[i]=frame_feature(self.images[0],self.images[i])
        return self.vec[i]
    def key(self): return tuple(self.hashes[i] for i in sorted(self.images))
    def state(self): return tuple(self.replay(i) for i in sorted(self.images) if i!=0)

class Learner:
    def fit(self,examples):
        self.models={}; self.priors={}
        for i in (1,2,3):
            z=[(v.feature(i),y) for v,y in examples if not v.replay(i)]
            r=[y for v,y in examples if v.replay(i)]
            req(z and r and len(set(y for _,y in z))==2,'missing replay/fresh training support')
            self.priors[i]=float(np.mean(r))
            self.models[i]=make_pipeline(StandardScaler(),LogisticRegression(C=1.,max_iter=2000,random_state=SEED)).fit(np.stack([x for x,y in z]),[y for x,y in z])
        return self
    def prob(self,v):
        fresh=[i for i in sorted(v.images) if i and not v.replay(i)]
        if not fresh: return self.priors[1]
        # Fresh observations only; ignore known exact replay. Mean fusion is a
        # fixed heuristic, not a conditional independence assumption.
        return float(np.mean([self.models[i].predict_proba(v.feature(i)[None,:])[0,1] for i in fresh]))

# explicit risk/tie convention, reject first, then failure

def terminal(p): return min((2,0,1),key=lambda a:{2:REJECT,0:FN*p,1:FP*(1-p)}[a])
def loss(a,y): return REJECT if a==2 else FP if a==1 and y==0 else FN if a==0 and y==1 else 0.
def bin_state(p,state): return (tuple(state),int(np.digitize(p,[.2,.5,.8,.96])))

def full_views(row,reader=rgb):
    v=Revealed(row[3],reader); v.query('bag'); v.query('shop'); return v

def replay_views(full):
    # Training only: copy only allowed prefixes, with shared immutable arrays.
    out={}
    for name,indices in zip(VIEWS,((0,1),(0,1,2),(0,1,3),(0,1,2,3))):
        v=object.__new__(Revealed); v.images={i:full.images[i] for i in indices}; v.hashes={i:full.hashes[i] for i in indices}; v.vec={i:full.feature(i) for i in indices if i}; out[name]=v
    return out

def train_oof(train):
    """Inner LOCO. No outer held-out labels or images passed here."""
    result=[]
    for g in sorted({r[2] for r,v in train}):
        fit=[(v,r[1]) for r,v in train if r[2]!=g]; model=Learner().fit(fit)
        for r,v in train:
            if r[2]!=g: continue
            views=replay_views(v); p={k:model.prob(w) for k,w in views.items()}; st={k:bin_state(p[k],w.state()) for k,w in views.items()}
            result.append((r[1],p,st))
    return result

class ValuePolicy:
    def __init__(self,oof,cost,seq):
        self.cost=cost; self.seq=seq; self.tables={}
        # Train-only expected realized cost differences. Condition on replay
        # pattern and fixed probability bin, fall back to replay pattern only.
        b,s=cost
        bag_options=[(st['bag'],[loss(terminal(p['bag']),y),s+loss(terminal(p['both']),y)]) for y,p,st in oof]
        self.tables['bag']=self.table(bag_options)
        initial=[]
        for y,p,st in oof:
            second=seq and self.choose('bag',st['bag'],(0,1))==1
            bagcost=b+(s+loss(terminal(p['both']),y) if second else loss(terminal(p['bag']),y))
            initial.append((st['initial'],[loss(terminal(p['initial']),y),bagcost,s+loss(terminal(p['shop']),y)]))
        self.tables['initial']=self.table(initial)
    @staticmethod
    def table(entries):
        d=defaultdict(list)
        for key,v in entries: d[key].append(v); d[(key[0],None)].append(v)
        return {k:np.mean(v,axis=0) for k,v in d.items()}
    def choose(self,stage,key,allowed):
        d=self.tables[stage]; v=d.get(key,d.get((key[0],None)))
        if v is None: return 0
        return min(allowed,key=lambda a:(v[a],a))

def execute(paths,model,policy,cost,value=None,rng=None,reader=rgb):
    v=Revealed(paths,reader); p=model.prob(v); init=p; initial_key=v.key(); initial_a=terminal(p); spent=0.; trace=[]; probabilities=[p]
    def query(name):
        nonlocal p,spent
        v.query(name); trace.append(name); spent+=cost[0 if name=='bag' else 1]; p=model.prob(v); probabilities.append(p)
    if policy=='forced': return dict(action=int(p>.5),p=p,initial_p=init,queries=trace,spent=spent,initial_key=initial_key,final_key=v.key(),reads=v.reads,stage_probabilities=probabilities)
    if policy=='always_bag': query('bag')
    elif policy=='always_shop': query('shop')
    elif policy=='always_both': query('bag'); query('shop')
    elif policy=='random':
        # Randomized policy shares an independent draw within each exact initial
        # observation group. Digest only keys a cache, never seeds the RNG.
        if initial_key not in rng[1]: rng[1][initial_key]=int(rng[0].integers(0,3))
        a=rng[1][initial_key]
        if a: query(('bag','shop')[a-1])
    elif policy in ('confidence_bag','confidence_shop') and initial_a==2:
        query('bag' if policy=='confidence_bag' else 'shop')
    elif policy=='confidence_bag_then_shop' and initial_a==2:
        query('bag')
        if terminal(p)==2: query('shop')
    elif policy in ('value_one','value_sequential'):
        a=value.choose('initial',bin_state(p,v.state()),(0,1,2))
        if a==1:
            query('bag')
            if policy=='value_sequential' and value.choose('bag',bin_state(p,v.state()),(0,1))==1: query('shop')
        elif a==2: query('shop')
    return dict(action=terminal(p),p=p,initial_p=init,queries=trace,spent=spent,initial_key=initial_key,final_key=v.key(),reads=v.reads,stage_probabilities=probabilities)

def summarize(records):
    n=len(records); accepted=sum(r['action']!=2 for r in records); fp=sum(r['action']==1 and r['label']==0 for r in records); fn=sum(r['action']==0 and r['label']==1 for r in records)
    return dict(samples=n,accepted=accepted,coverage=accepted/n,fp=fp,fn=fn,rejected=n-accepted,selective_error=(fp+fn)/accepted if accepted else None,queries=sum(len(r['queries']) for r in records),query_rate=sum(bool(r['queries']) for r in records)/n,mean_queries=sum(len(r['queries']) for r in records)/n,mean_query_cost=float(np.mean([r['spent'] for r in records])),mean_total_cost=float(np.mean([r['spent']+loss(r['action'],r['label']) for r in records])))

def run(data,out,provenance,reader=rgb):
    # Each held-out context evaluated without using its images or labels to fit.
    # Training data cached independently for each outer fold.
    records=[]; learned=[]
    for g in sorted({r[2] for r in data}):
        train=[(r,full_views(r,reader)) for r in data if r[2]!=g]; held=[r for r in data if r[2]==g]
        model=Learner().fit([(v,r[1]) for r,v in train]); oof=train_oof(train)
        for ci,cost in enumerate(COSTS):
            values={p:ValuePolicy(oof,cost,p=='value_sequential') for p in ('value_one','value_sequential')}
            for name,val in values.items():
                learned.append(dict(heldout_group=g,cost_id=ci,policy=name,tables={stage:[dict(replay=list(key[0]),probability_bin=key[1],expected_cost=v.tolist()) for key,v in table.items()] for stage,table in val.tables.items()}))
            for policy in POLICIES:
                same_initial={}; same_final={}
                rng=(np.random.default_rng(SEED+g),{})
                for sid,y,group,paths in held:
                    r=execute(paths,model,policy,cost,values.get(policy),rng,reader)
                    req(r['reads']==[0,1]+[2 if q=='bag' else 3 for q in r['queries']],'unselected image read')
                    ik=r.pop('initial_key'); fk=r.pop('final_key')
                    first=r['queries'][0] if r['queries'] else None
                    req(same_initial.setdefault(ik,(r['initial_p'],first))==(r['initial_p'],first),'identical initial observations disagree')
                    req(same_final.setdefault((tuple(r['queries']),fk),(r['p'],r['action']))==(r['p'],r['action']),'identical final observations disagree')
                    records.append(dict(sample_id=sid,label=y,group=group,cost_id=ci,policy=policy,**r))
        print(f'SF_ACTIVE_FOLD {g} train={len(train)} heldout={len(held)}')
    metrics=[]; group_metrics=[]
    for ci,cost in enumerate(COSTS):
        for policy in POLICIES:
            rs=[r for r in records if r['cost_id']==ci and r['policy']==policy]; req(len(rs)==len(data),'incomplete OOF')
            meta=dict(cost_id=ci,bag_cost=cost[0],shop_cost=cost[1],policy=policy)
            metrics.append(dict(**meta,**summarize(rs)))
            for g in sorted({r['group'] for r in rs}): group_metrics.append(dict(**meta,group=g,**summarize([r for r in rs if r['group']==g])))
    out.mkdir(parents=True,exist_ok=False)
    for name,r in [('metrics.csv',metrics),('primary_metrics.csv',[m for m in metrics if m['cost_id']==0]),('context_metrics.csv',group_metrics)]:
        with (out/name).open('w',newline='',encoding='utf-8') as f: w=csv.DictWriter(f,fieldnames=list(r[0])); w.writeheader(); w.writerows(r)
    with (out/'decisions.jsonl').open('w',encoding='utf-8') as f:
        for r in records: f.write(json.dumps(r)+'\n')
    (out/'value_tables.json').write_text(json.dumps(learned,indent=2)+'\n',encoding='utf-8')
    report=dict(protocol='sf-active-policy-pilot-v1',samples=len(data),groups=len({r[2] for r in data}),policies=list(POLICIES),costs=COSTS,fp_cost=FP,fn_cost=FN,reject_cost=REJECT,provenance=provenance,results=metrics,private_accessed_by_policy=False,historical_test_accessed=False,note='Offline fixed-order pilot; assumed costs; group CV development only. Separate trusted exporter accesses pilot truth. No measured online efficacy or statistical guarantee.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8'); (out/'COMPLETE').write_text(report['protocol']+'\n',encoding='utf-8')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--research-root',type=Path,default=Path('data/research')); a=p.parse_args(); root=a.research_root
    data,prov=load(root/RUN,root/('supervision_'+RUN+'.json')); out=root/'active_policy_runs'/('dev_'+uuid.uuid4().hex)
    prov['script_sha256']=sha(Path(__file__).read_bytes()); r=run(data,out,prov)
    print(f'SF_ACTIVE_POLICY: PASS policies={len(POLICIES)} cost_settings={len(COSTS)} rows={len(r["results"])} groups={r["groups"]} samples={r["samples"]} historical_test_accessed=false path={out}')
