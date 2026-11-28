"""RGB-only relational features and lazy fixed-order verification. No private I/O."""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import json
import numpy as np
import active_policy as a
import structured_policy as s
import holdout_policy as h
import robust_policy as r
import freshness_policy as f

REPS=('gold','gold_receipt','gold_quantity','fused')
POLICIES=('reject_all','uniform_static','uniform_active','robust50_static','robust50','fixed_bag','fixed_shop','fixed_both')
MODES=('clean','transient','shop_persistent','bag_persistent','global_persistent')
# Old solver indexes exactly five scenario labels. This bijection is TRAINING only.
SCENARIO=dict(zip(MODES,r.b.SCENARIOS))
UNIFORM=(.2,)*5
NOMINAL=(.8,.05,.05,.05,.05)
SPEC={'uniform_static':(UNIFORM,0.,False),'uniform_active':(UNIFORM,0.,True),'robust50_static':(NOMINAL,.5,False),'robust50':(NOMINAL,.5,True)}
NAMES=('pre','pre_bag','post','inspect_bag','refresh_shop')
STAGES=('initial','bag','shop','both')


def load_ocr(root):
    a.req({name:a.sha(Path(mod.__file__).read_bytes()) for name,mod in [('structured_policy',s),('active_policy',a)]}==h.SCRIPTS,'frozen OCR source changed')
    atlas=root/'gold_atlas_v056_hotfix01'
    a.req((atlas/'COMPLETE').read_text(encoding='utf-8').strip()=='sf-gold-atlas-2','atlas incomplete')
    a.req({k:a.sha((atlas/(k+'.png')).read_bytes()) for k in h.ATLAS}==h.ATLAS,'atlas changed')
    ocr={p:s.PanelOCR(a.rgb(atlas/(p+'.png')),a.rgb(atlas/(p+'_single.png'))) for p in ('shop','bag')}
    for p in ocr:ocr[p].check(a.rgb(atlas/(p+'_check.png')))
    return ocr


def row_mask(im,i):
    # HUD logical first eight rows, fixed selected_slot=0 in v0.6.3 capture.
    y=90+15*i; z=im[2*y:2*(y+14),128:484].astype(np.int16)
    rr,gg,bb=z.transpose(2,0,1)
    return (rr>=105)&(gg>=105)&(bb>=85)&(abs(rr-gg)<=12)&(gg-bb>=-8)&(gg-bb<=40)


def row_key(im,i):
    m=row_mask(im,i)
    return np.packbits(m).tobytes() if m.sum()>=8 else None


class Templates:
    def __init__(self):self.rows={};self.receipts={}
    @classmethod
    def fit(cls, examples):
        """Only training-fold supervised visible row masks and clean receipts.
        examples=(kind,RGB,annotation,training_group); no eval annotations.
        """
        bins=defaultdict(lambda:defaultdict(set)); receipts=defaultdict(lambda:defaultdict(set))
        for kind,im,value,group in examples:
            if kind=='bag':
                for i,n in enumerate(value):
                    k=row_key(im,i)
                    if k is not None:bins[i,k][n].add(group)
            elif kind=='receipt':
                k=f.receipt_key(im)
                if k is not None:receipts[k][value].add(group)
            else:raise ValueError('unknown annotation')
        obj=cls()
        obj.rows={k:next(iter(v)) for k,v in bins.items() if len(v)==1 and len(next(iter(v.values())))>=2}
        obj.receipts={k:next(iter(v)) for k,v in receipts.items() if len(v)==1 and len(next(iter(v.values())))>=2}
        return obj
    def quantities(self,im):return [self.rows.get((i,row_key(im,i))) for i in range(8)]
    def receipt(self,im):return self.receipts.get(f.receipt_key(im))
    def export(self):return dict(rows=[dict(slot=i,mask=k.hex(),quantity=n) for (i,k),n in sorted(self.rows.items())],receipts=self.receipts)


def delta(x,y,expected):
    if x is None or y is None:return 'unknown'
    d=y-x
    return d if d in (0,expected) else 'other'


class Model:
    def __init__(self,ocr,templates):self.ocr=ocr;self.templates=templates;self.cache={}
    def gold(self,im,panel):
        # Cache only OCR ROI, not a decision feature. Never use absolute gold in history.
        key=(panel,s.crop(im,61).tobytes())
        if key not in self.cache:
            z=self.ocr[panel].decode(im)['text']; self.cache[key]=int(z) if z is not None else None
        return self.cache[key]
    def quantities(self,im):
        return self.templates.quantities(im) if self.gold(im,'bag') is not None else [None]*8
    def token(self,images,index,rep):
        # Initial token uses observed transition only. No precondition, absolute gold, ID or regime.
        panel='bag' if index==3 else 'shop'; before=images[1 if index==3 else 0];after=images[index]
        g=delta(self.gold(after,panel),self.gold(before,panel),10)
        z=[g]
        if index==2 and rep in ('gold_receipt','fused'):z.append(self.templates.receipt(after))
        if index==3 and rep in ('gold_quantity','fused'):
            x,y=self.quantities(before),self.quantities(after)
            d=delta(sum(x) if None not in x else None,sum(y) if None not in y else None,1)
            # Quantity increment with nonnegative single-slot change only.
            if d in (0,1) and any(v<u for u,v in zip(x,y)):d='other'
            z.append(d)
        return json.dumps(z,separators=(',',':'))


def histories(model,images,rep):
    # Training and evaluator-only diagnostic.
    i=model.token(images,2,rep);b=model.token(images,3,rep);sh=model.token(images,4,rep)
    return {'initial':[i],'bag':[i,b],'shop':[i,sh],'both':[i,b,sh]}


def fit(rows):
    return {(rep,p,ci):r.solve(rows[rep],cost,*spec) for rep in REPS for p,spec in SPEC.items() for ci,cost in enumerate(a.COSTS)}


def execute(paths,model,rep,policy,ci,table=None,reader=a.rgb):
    # Pre-bag is pre-acquired, counted separately in inclusive cost.
    images={i:reader(paths[i]) for i in (0,1,2)};reads=[0,1,2];queries=[];trace=[];stage='initial';hh=[model.token(images,2,rep)]
    forced={'fixed_bag':['bag'],'fixed_shop':['shop'],'fixed_both':['bag','shop']}.get(policy,[])
    while True:
        entry=table[stage].get(tuple(hh)) if table is not None else None
        act=forced[len(queries)] if len(queries)<len(forced) else entry['action'] if entry is not None else 'reject'
        trace.append(dict(stage=stage,history=hh[:],action=act,known=entry is not None))
        if act in r.STOP:break
        a.req(act in ('bag','shop') and (stage=='initial' or stage=='bag' and act=='shop'),'invalid action')
        idx=3 if act=='bag' else 4;images[idx]=reader(paths[idx]);reads.append(idx);queries.append(act)
        stage='bag' if act=='bag' else 'both' if len(queries)==2 else 'shop';hh.append(model.token(images,idx,rep))
    return dict(action=r.STOP[act],queries=queries,reads=reads,spent=sum(a.COSTS[ci][0 if q=='bag' else 1] for q in queries),trace=trace)
