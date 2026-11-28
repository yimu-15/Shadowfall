"""Action-conditioned RGB evidence. No private state, regime or label at inference."""
from collections import defaultdict
import json
import numpy as np
import relational_policy as rel
import active_policy as a
import freshness_policy as fresh
import robust_policy as robust

REPS=('gold','generic','generic_receipt','receipt_only','conditioned','conditioned_receipt')
POLICIES=rel.POLICIES
ACTIONS=('buy','sell','equip','use_potion')
STAGES=rel.STAGES

def changed(x,y,roi):
    return bool(np.any(x[roi]!=y[roi]))

def hp_fraction(im):
    # Logical HUD bar (10,29,145,9), physical 2x. Center rows avoid polished edges.
    z=im[64:70,22:308].astype(np.int16)
    mask=(abs(z[:,:,0]-180)<=8)&(abs(z[:,:,1]-79)<=8)&(abs(z[:,:,2]-92)<=8)
    cols=mask.sum(axis=0)>=4
    n=int(cols.sum())
    if n<1 or np.any(~cols[:max(0,n-2)]) or np.any(cols[min(len(cols),n+2):]):
        return None
    return n/len(cols)

def gold_relation(g0,g1,kind):
    if g0 is None or g1 is None:return 'unknown'
    d=g1-g0
    if d==0:return 'unchanged'
    if kind in ('buy','sell') and d=={'buy':-10,'sell':5}[kind]:return 'consistent'
    return 'other'

def hp_relation(x,y):
    if x is None or y is None:return 'unknown'
    if abs(y-x)<.008:return 'unchanged'
    if y>x and abs(y-min(1,x+.35))<=.025:return 'consistent'
    return 'other'

def equip_relation(before,after,panel):
    # Proxies, not numeric OCR or item identity recognition.
    if panel=='bag':
        ch=changed(before,after,(slice(174,302),slice(510,838)))
    else:
        ch=changed(before,after,(slice(304,336),slice(560,832))) or changed(before,after,(slice(38,60),slice(650,938)))
    return 'consistent' if ch else 'unchanged'

def evidence(before,after,panel,kind,ocr,initial=False):
    g0=ocr.gold(before,panel);g1=ocr.gold(after,panel)
    d=None if g0 is None or g1 is None else g1-g0
    gold='unknown' if d is None else d if d in (-10,0,5) else 'other'
    h0,h1=hp_fraction(before),hp_fraction(after)
    eq=equip_relation(before,after,panel)
    # Remove complete footer band from generic comparison, including mask.
    generic='changed' if changed(before,after,(slice(0,456),slice(None))) else 'unchanged'
    sem=gold_relation(g0,g1,kind) if kind in ('buy','sell') else hp_relation(h0,h1) if kind=='use_potion' else eq
    if kind in ('equip','use_potion'):
        if d is None:sem='unknown'
        elif d!=0:sem='other'
    return dict(gold=gold,conditioned=sem,generic=generic,
                receipt=fresh.receipt_key(after) if initial else None,
                pre_receipt=fresh.receipt_key(before) if initial else None,
                gold_before=g0,gold_after=g1,hp_before=h0,hp_after=h1,equip_proxy=eq)

def fit_receipts(train):
    bins=defaultdict(lambda:defaultdict(set))
    for row in train:
        e=row['features'][2]; k=e['receipt']
        if row['mode']=='clean' and k is not None and k!=e['pre_receipt']:
            bins[k][row['label']].add(row['group'])
    return {k:next(iter(v)) for k,v in bins.items() if len(v)==1 and len(next(iter(v.values())))>=2}

def token(e,rep,receipts,idx):
    key=e['receipt']
    vote=receipts.get(key) if idx==2 and key!=e['pre_receipt'] else None
    if rep=='receipt_only': z=[vote] if idx==2 else ['unknown']
    else:
        z=[e[rep.split('_')[0]]]
        if idx==2 and rep.endswith('_receipt'):z.append(vote)
    return json.dumps(z,separators=(',',':'))

def histories(features,rep,receipts):
    i,b,s=(token(features[j],rep,receipts,j) for j in (2,3,4))
    return {'initial':[i],'bag':[i,b],'shop':[i,s],'both':[i,b,s]}

def fit(train,receipts):
    tables={}
    for rep in REPS:
        rows=[dict(label=z['label'],group=z['group'],scenario=rel.SCENARIO[z['mode']],history=histories(z['features'],rep,receipts)) for z in train]
        for p,spec in rel.SPEC.items():
            for ci,cost in enumerate(a.COSTS):tables[rep,p,ci]=robust.solve(rows,cost,*spec)
    return tables

def execute(read,rep,policy,ci,table,receipts):
    # read(index) exposes a feature only when its observation is requested.
    reads=[2]; hh=[token(read(2),rep,receipts,2)]; stage='initial'; qs=[];trace=[]
    forced={'fixed_bag':['bag'],'fixed_shop':['shop'],'fixed_both':['bag','shop']}.get(policy,[])
    while True:
        entry=table[stage].get(tuple(hh)) if table is not None else None
        act=forced[len(qs)] if len(qs)<len(forced) else entry['action'] if entry else 'reject'
        trace.append(dict(stage=stage,history=hh[:],action=act,known=entry is not None))
        if act in robust.STOP:break
        a.req(act in ('bag','shop') and (stage=='initial' or stage=='bag' and act=='shop'),'invalid path')
        j=3 if act=='bag' else 4;qs.append(act);reads.append(j)
        stage='bag' if act=='bag' else 'both' if len(qs)==2 else 'shop'
        hh.append(token(read(j),rep,receipts,j))
    return dict(action=robust.STOP[act],queries=qs,reads=reads,trace=trace,
                spent=sum(a.COSTS[ci][q=='shop'] for q in qs))
