"""Post-hoc regression, NOT new independent validation. RGB-only evidence.
Frozen OCR; receipt prototypes learned on the original 120 development rows.
No historical test or regression truth access. Training augmentation is explicit.
"""
from __future__ import annotations
import argparse,json,uuid
from pathlib import Path
from collections import defaultdict
import numpy as np
import active_policy as a
import structured_policy as s
import holdout_policy as h

PROTOCOL='sf-p5-005e-regression-v1'
RUN='active_holdout_a49f83fd0ec02487f787f2ca7f02421c'
MANIFEST='46a7e4d516729afe5181d828de6cc0c4c57ed73814b26886a791821e39d58854'
VARIANTS=('exact','near','receipt','strict_zero')
POLICIES=('reject','confidence_bag_then_shop','train_fixed_best','status_value')
SCENARIOS=h.SCENARIOS
FOOTER=(slice(456,484),slice(124,824))
# Explicit, small perturbation tolerance; not a general freshness detector.
MAX_PIXEL_DELTA=2
MAX_CHANGED_FRACTION=.001

def near_replay(x,y):
    d=np.abs(x.astype(np.int16)-y.astype(np.int16)); changed=np.any(d!=0,axis=2)
    return bool(d.max()<=MAX_PIXEL_DELTA and changed.mean()<=MAX_CHANGED_FRACTION)

def receipt_key(im):
    z=s.mask(im[FOOTER]); return a.sha(z.tobytes()) if z.any() else None

class Receipt:
    def __init__(self): self.templates={}
    def fit(self,data,reader=a.rgb):
        labels=defaultdict(set); counts=defaultdict(int)
        for _,y,_,paths in data:
            pre,post=reader(paths[0]),reader(paths[1]); k=receipt_key(post)
            if not np.array_equal(pre,post) and k and k!=receipt_key(pre):
                labels[k].add(y); counts[k]+=1
        # Reject ambiguous prototypes. Require both classes to have support.
        self.templates={k:next(iter(v)) for k,v in labels.items() if len(v)==1 and counts[k]>=2}
        a.req(set(self.templates.values())=={0,1},'receipt prototypes lack both classes; do not bypass')
        return self
    def vote(self,pre,post):
        key=receipt_key(post)
        return self.templates.get(key) if key!=receipt_key(pre) else None

class Evidence(s.GoldEvidence):
    def __init__(self,ocr,receipt,variant):
        super().__init__(ocr); self.receipt=receipt; self.variant=variant; self.near_cache={};self.status=()
    def replay(self,v,i):
        if self.variant=='exact':return v.replay(i)
        k=(v.hashes[0],v.hashes[i])
        if k not in self.near_cache:self.near_cache[k]=near_replay(v.images[0],v.images[i])
        return self.near_cache[k]
    def prob(self,v):
        # Keep the frozen implementation exactly for the reference arm.
        if self.variant=='exact':
            p=super().prob(v);self.status=tuple(e['reason'] for e in self.last);return p
        before=self.decode(v,0,'shop'); evidence=[]; votes=[]; conflict=False
        rv=None if self.replay(v,1) else self.receipt.vote(v.images[0],v.images[1])
        for i in sorted(v.images):
            if not i:continue
            panel='bag' if i==2 else 'shop';e=dict(view=i,panel=panel,pre=before,observed=None,delta=None,vote=None,receipt_vote=rv if i==1 else None,reason='near_replay')
            if not self.replay(v,i):
                after=self.decode(v,i,panel); e.update(observed=after,reason='ocr_unresolved')
                if before['text'] is not None and after['text'] is not None:
                    delta=int(before['text'])-int(after['text']);e.update(delta=delta,reason='unexpected_delta')
                    if delta not in (0,s.PRICE):conflict=True
                    else:
                        vote=int(delta==s.PRICE)
                        if self.variant in ('receipt','strict_zero') and i==1 and rv!=vote:
                            e['reason']='receipt_missing_or_conflict'
                            # A stale initial header is not a veto on all future evidence.
                        elif self.variant in ('receipt','strict_zero') and i!=1 and rv is not None and rv!=vote:
                            e['reason']='receipt_conflict';conflict=True
                        elif self.variant=='strict_zero' and vote==0 and rv!=0:
                            e['reason']='zero_without_receipt'
                        else:e.update(vote=vote,reason='accepted_delta');votes.append(vote)
            evidence.append(e)
        self.last=evidence;self.status=tuple(e['reason'] for e in evidence)
        return float(votes[0]) if votes and len(set(votes))==1 and not conflict else .5

def training(data,model,reader=a.rgb):
    result=[]
    for sid,y,g,paths in data:
        rd=h.SampleReader(paths,reader)
        for scenario in SCENARIOS:
            rd.scenario=scenario; full=a.full_views((sid,y,g,paths),rd); p={}; st={}
            for name,indices in zip(a.VIEWS,((0,1),(0,1,2),(0,1,3),(0,1,2,3))):
                v=object.__new__(a.Revealed);v.images={i:full.images[i] for i in indices};v.hashes={i:full.hashes[i] for i in indices}
                p[name]=model.prob(v);st[name]=(p[name],model.status)
            result.append((g,y,p,st))
    return result

class StatusValue:
    def __init__(self,rows,cost):
        b,c=cost
        bag=[(g,st['bag'],[a.loss(a.terminal(p['bag']),y),c+a.loss(a.terminal(p['both']),y)]) for g,y,p,st in rows]
        self.tables={'bag':self.table(bag)}
        initial=[]
        for g,y,p,st in rows:
            second=self.pick('bag',st['bag'],(0,1))==1
            initial.append((g,st['initial'],[a.loss(a.terminal(p['initial']),y),b+(c+a.loss(a.terminal(p['both']),y) if second else a.loss(a.terminal(p['bag']),y)),c+a.loss(a.terminal(p['shop']),y)]))
        self.tables['initial']=self.table(initial)
    @staticmethod
    def table(rows):
        d=defaultdict(lambda:defaultdict(list))
        for g,key,v in rows:
            for k in (key,(key[0],None)):d[k][g].append(v)
        return {k:dict(groups=len(gs),costs=np.mean([np.mean(v,axis=0) for v in gs.values()],axis=0).tolist()) for k,gs in d.items()}
    def pick(self,stage,key,allowed):
        t=self.tables[stage];v=t.get(key)
        if v is None or v['groups']<3:v=t.get((key[0],None))
        if v is None or v['groups']<3:return 0
        # Never query a resolved state; compare expected costs for unresolved.
        if key[0]!=.5:return 0
        return min(allowed,key=lambda i:(v['costs'][i],i))

class ObservedModel:
    def __init__(self,model):self.model=model;self.p=.5
    @property
    def status(self):return self.model.status
    @property
    def last(self):return self.model.last
    def prob(self,v):self.p=self.model.prob(v);return self.p

def build(data,ocr,receipt,reader=a.rgb):
    models={}; fits={}; tables=[]
    for variant in VARIANTS:
        model=ObservedModel(Evidence(ocr,receipt,variant)); models[variant]=model
        tr=training(data,model,reader)
        for ci,cost in enumerate(a.COSTS):
            val=StatusValue(tr,cost)
            # Same augmented training rows for fixed and status-aware policies.
            fixed,means=s.fixed_choice(tr,cost)
            fits[variant,ci]=(val,fixed)
            tables.append(dict(variant=variant,cost_id=ci,fixed=fixed,train_fixed_costs=means,values={stage:[dict(score=k[0],status=k[1],**v) for k,v in t.items()] for stage,t in val.tables.items()}))
    return models,fits,tables

def predict(data,out,models,fits,tables,prov,train_hashes,reader=a.rgb):
    out.mkdir(parents=True,exist_ok=False); (out/'value_tables.json').write_text(json.dumps(tables,indent=2)+'\n',encoding='utf-8')
    n=0; raw=set(); same={}
    with (out/'predictions.jsonl').open('x',encoding='utf-8') as f:
        for j,(sid,paths) in enumerate(data):
            rd=h.SampleReader(paths,reader)
            for scenario in SCENARIOS:
                rd.scenario=scenario
                for variant,model in models.items():
                    for ci,cost in enumerate(a.COSTS):
                        val,fixed=fits[variant,ci]
                        for policy in POLICIES:
                            actual='value_sequential' if policy=='status_value' else fixed if policy=='train_fixed_best' else policy
                            # Adapter uses the observed score; no unselected reads.
                            class Adapter:
                                def choose(self,stage,key,allowed):return val.pick(stage,(model.p,model.status),allowed)
                            r=a.execute(paths,model,actual,cost,Adapter() if policy=='status_value' else None,reader=rd)
                            a.req(r['reads']==[0,1]+[2 if q=='bag' else 3 for q in r['queries']],'unselected read')
                            key=(variant,ci,policy,r['initial_key']); first=(r['initial_p'],r['queries'][0] if r['queries'] else None)
                            a.req(same.setdefault(key,first)==first,'same observation inconsistent')
                            f.write(json.dumps(dict(sample_id=sid,scenario=scenario,variant=variant,cost_id=ci,policy=policy,executed_policy=actual,evidence=model.last,**r),allow_nan=False)+'\n');n+=1
            raw.update(a.sha(rd.source(i).tobytes()) for i in range(4))
            if (j+1)%20==0:print(f'SF_FRESHNESS_PREDICT {j+1}/{len(data)}',flush=True)
    a.req(not(raw & train_hashes),'RGB overlap')
    report=dict(protocol=PROTOCOL,samples=len(data),rows=n,provenance=prov,variants=VARIANTS,policies=POLICIES,scenarios=SCENARIOS,costs=a.COSTS,regression_label_accessed=False,historical_test_accessed=False,endpoint_sha256=a.sha('\n'.join(sorted(raw)).encode()),prediction_sha256=a.sha((out/'predictions.jsonl').read_bytes()),values_sha256=a.sha((out/'value_tables.json').read_bytes()),note='Post-hoc regression. Original development images augmented with known stress types; not independent robustness evidence. Exact receipt matching; no cryptographic freshness or false-success guarantee.')
    (out/'prediction_report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');(out/'PREDICTIONS_FROZEN').write_text(PROTOCOL+'\n',encoding='utf-8');return report

def main(root):
    # Reuse v0.5.7 frozen source and atlas checks; discard old learned values.
    factory,_,_,prov,hashes=h.freeze(root)
    train,_=a.load(root/a.RUN,root/('supervision_'+a.RUN+'.json'))
    receipt=Receipt().fit(train);ocr=factory().ocr
    data,m=h.public_rows(root/RUN);a.req(m==MANIFEST,'regression manifest changed')
    prov.update(regression_run=RUN,regression_public_sha256=m,receipt_templates=receipt.templates,predictor_sha256=a.sha(Path(__file__).read_bytes()),training_augmentation=list(SCENARIOS))
    models,fits,tables=build(train,ocr,receipt)
    print('SF_FRESHNESS_RECEIPT: PASS templates='+str(len(receipt.templates)),flush=True)
    out=root/'freshness_runs'/('reg_'+uuid.uuid4().hex);r=predict(data,out,models,fits,tables,prov,hashes)
    print(f'SF_FRESHNESS_PREDICTIONS: PASS samples={r["samples"]} rows={r["rows"]} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));main(p.parse_args().research_root)
