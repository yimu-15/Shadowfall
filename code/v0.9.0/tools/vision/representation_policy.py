"""Decision-relevant region features, frozen old DP. RGB only at prediction.
Post-hoc regression; not a new independent test. No absolute gold or IDs in keys.
"""
from __future__ import annotations
import argparse,json,uuid
from pathlib import Path
import numpy as np
import active_policy as a
import robust_policy as r
import bidirectional_policy as b

PROTOCOL='sf-p5-006c-regression-v1'
REPS=('symbol','pre_condition','shop_body','bag_layout','fused')
POLICIES=('uniform_active','robust50','robust50_static')
OLD_TRAIN='64d5916685a185d0086d5899337588ff6caa8a03bab48217f0979d322d793ee0'
OLD_REPORT='dec2f841e5d3cb0f4c36f1f6f3eb1efd2ef4ce6526cae5fe33a3cab58b48588c'
OLD_TABLES='cd858a61d341328dabeb96110ad3db0308066db252c91bdb4f07fa5580990b7f'
OLD_RUN='reg_c7a741429ef64b2da407b4324d585e10'

# Logical HUD coordinates from v0.3.0 scripts/ui/hud.gd; 2x raster.
# These are morphology cues, NOT an inventory quantity OCR or a freshness proof.
def crop(im,x0,y0,x1,y1):return im[2*y0:2*y1,2*x0:2*x1].astype(np.int16)
def masks(z):
    rr,gg,bb=z.transpose(2,0,1)
    neutral=(rr>=105)&(gg>=105)&(bb>=85)&(abs(rr-gg)<=12)&(gg-bb>=-8)&(gg-bb<=40)
    gold=(rr>=105)&(rr-gg>=15)&(gg-bb>=28)
    red=(rr>=110)&(rr-gg>=35)&(abs(gg-bb)<=20)
    green=(gg>=110)&(gg-rr>=22)&(gg-bb>=18)
    return neutral,gold,red,green

def panel(im):
    neutral,gold,_,_=masks(crop(im,62,77,245,88))
    n,g=int(neutral.sum()),int(gold.sum())
    if n>=16 and n>2*g:return 'bag'
    if g>=16 and g>2*n:return 'shop'
    return 'unknown'

def eligibility(im):
    if panel(im)!='shop':return 'unknown'
    _,_,red,green=masks(crop(im,280,170,417,185));nr,ng=int(red.sum()),int(green.sum())
    if nr>=16 and nr>2*ng:return 'red'
    if ng>=16 and ng>2*nr:return 'green'
    return 'unknown'

def bag_layout(im):
    if panel(im)!='bag':return ['unknown']
    widths=[]
    for i in range(8):
        y=90+15*i;neutral,*_=masks(crop(im,64,y,242,y+14))
        xx=np.flatnonzero(neutral.any(axis=0))
        if len(xx)<4:return ['unknown']
        # Coarse 8-physical-pixel text extent per row, no raw pixels or hash.
        widths.append(int((xx[-1]-xx[0]+1)//8))
    return widths

def features(v):
    # No unqueried image is accessed. A bag replay that shows a shop is unknown.
    return {'pre':eligibility(v.images[0]),'shop':[[i,eligibility(v.images[i])] for i in (1,3) if i in v.images], 'bag':bag_layout(v.images[2]) if 2 in v.images else None}

def encode(sym,z,rep):
    if rep=='symbol':return sym
    fields=[]
    if rep in ('pre_condition','fused'):fields.append(['pre',z['pre']])
    if rep in ('shop_body','fused'):fields.append(['shop',z['shop']])
    if rep in ('bag_layout','fused'):fields.append(['bag',z['bag']])
    return json.dumps([sym,fields],separators=(',',':'))

def all_histories(paths,model,reader=a.rgb):
    # Trusted export/evaluation only. Prediction uses execute below.
    result={rep:{} for rep in REPS}
    for stages,queries in ((('initial','bag','both'),('bag','shop')),(('initial','shop'),('shop',))):
        v=a.Revealed(paths,reader);prefix={rep:[] for rep in REPS}
        for j,stage in enumerate(stages):
            if j:v.query(queries[j-1])
            sym=r.symbol(model,v);z=features(v)
            for rep in REPS:
                prefix[rep].append(encode(sym,z,rep));result[rep][stage]=prefix[rep][:]
    return result

def split(rows,rep):return [dict(source_id=z['source_id'],label=z['label'],group=z['group'],scenario=z['scenario'],history=z['histories'][rep]) for z in rows]
def validate(rows):
    for z in rows:a.req(set(z)=={'source_id','label','group','scenario','histories'} and set(z['histories'])==set(REPS),'training schema')
    for rep in REPS:r.validate_train(split(rows,rep))

def fit(rows):
    validate(rows);return {(rep,p,ci):r.solve(split(rows,rep),cost,*r.SPEC[p]) for rep in REPS for p in POLICIES for ci,cost in enumerate(a.COSTS)}

def serialize(tables):
    return [dict(rep=rep,policy=p,cost_id=ci,stages={s:[dict(history=list(k),**v) for k,v in sorted(t.items())] for s,t in tab.items()}) for (rep,p,ci),tab in tables.items()]

def execute(paths,model,rep,ci,table,reader=a.rgb,cache=None):
    v=a.Revealed(paths,reader);qs=[];hh=[];trace=[];stage='initial';cache={} if cache is None else cache
    while True:
        k=tuple(v.reads)
        if k not in cache:cache[k]=(r.symbol(model,v),features(v))
        hh.append(encode(*cache[k],rep));entry=table[stage].get(tuple(hh));act=entry['action'] if entry is not None else 'reject'
        trace.append(dict(stage=stage,history=hh[:],decision=act,known=entry is not None))
        if act in r.STOP:break
        a.req(act in ('bag','shop') and (stage=='initial' or (stage=='bag' and act=='shop')),'invalid path');v.query(act);qs.append(act);stage='bag' if act=='bag' else 'both' if len(qs)==2 else 'shop'
    return dict(action=r.STOP[act],queries=qs,reads=v.reads,spent=sum(a.COSTS[ci][0 if q=='bag' else 1] for q in qs),initial_key=list(v.key()[:2]),final_key=list(v.key()),trace=trace)

def predict(data,out,model,tables,prov,train_hashes,reader=a.rgb):
    out.mkdir(parents=True,exist_ok=False);(out/'policy_tables.json').write_text(json.dumps(serialize(tables),indent=2)+'\n',encoding='utf-8');n=0;endpoints=set()
    with (out/'predictions.jsonl').open('x',encoding='utf-8') as stream:
        for j,(sid,paths) in enumerate(data):
            imgs={};cache={}
            def read(p):
                if p not in imgs:imgs[p]=reader(p)
                return imgs[p]
            for (rep,p,ci),table in tables.items():
                z=execute(paths,model,rep,ci,table,read,cache);a.req(z['reads']==[0,1]+[2 if q=='bag' else 3 for q in z['queries']],'lazy query')
                stream.write(json.dumps(dict(sample_id=sid,rep=rep,policy=p,cost_id=ci,**z),allow_nan=False)+'\n');n+=1
            # All-frame fingerprint audit AFTER decisions, not a predictive input.
            endpoints.update(a.sha(read(p).tobytes()) for p in paths)
            if (j+1)%100==0:print(f'SF_REPR_PREDICT {j+1}/{len(data)}',flush=True)
    a.req(not endpoints&train_hashes,'exact RGB overlap')
    if 'expected_endpoint_sha256' in prov:a.req(a.sha('\n'.join(sorted(endpoints)).encode())==prov['expected_endpoint_sha256'],'regression endpoint changed')
    report=dict(protocol=PROTOCOL,samples=len(data),rows=n,provenance=prov,endpoint_sha256=a.sha('\n'.join(sorted(endpoints)).encode()),prediction_sha256=a.sha((out/'predictions.jsonl').read_bytes()),tables_sha256=a.sha((out/'policy_tables.json').read_bytes()),regression_label_accessed=False,historical_test_accessed=False,note='Post-hoc regression; no pre-bag observation, no true quantity delta; morphology may exploit fixture preconditions.')
    (out/'prediction_report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');(out/'PREDICTIONS_FROZEN').write_text(PROTOCOL+'\n',encoding='utf-8');return report

def old_train(root):
    p=root/'robust_training_v060.json';a.req(a.sha(p.read_bytes())==OLD_TRAIN,'old train changed');return json.loads(p.read_bytes())['rows']
def check_training(root,payload):
    a.req(payload['protocol']==PROTOCOL and payload['source_run']==a.RUN and payload['feature_sha256']==a.sha(Path(__file__).read_bytes()) and payload['old_training_sha256']==OLD_TRAIN,'training provenance');rows=payload['rows'];validate(rows)
    k=lambda z:(z['source_id'],z['scenario']);a.req(sorted(split(rows,'symbol'),key=k)==sorted(old_train(root),key=k),'old symbol training not reproduced');return rows

def main(root):
    trainfile=root/'representation_training_v062.json';rows=check_training(root,json.loads(trainfile.read_bytes()));models,_,_,prov,hashes=b.freeze(root)
    old=root/'robust_runs'/OLD_RUN/'prediction_report.json';a.req(a.sha(old.read_bytes())==OLD_REPORT,'old prediction report changed');ref=json.loads(old.read_bytes());data,m=b.public_rows(root/r.STRESS,b.STRESS_SCHEMA,1200);a.req(m==ref['provenance']['stress_manifest_sha256'],'stress changed')
    prov.update(training_sha256=a.sha(trainfile.read_bytes()),feature_sha256=a.sha(Path(__file__).read_bytes()),robust_source_sha256=a.sha(Path(r.__file__).read_bytes()),stress_run=r.STRESS,stress_manifest_sha256=m,reference_report_sha256=OLD_REPORT,expected_endpoint_sha256=ref['endpoint_sha256'])
    a.req(prov['robust_source_sha256']==ref['provenance']['predictor_sha256'],'DP source changed')
    tables=fit(rows);out=root/'representation_runs'/('reg_'+uuid.uuid4().hex);report=predict(data,out,models['receipt'],tables,prov,hashes);a.req(report['endpoint_sha256']==ref['endpoint_sha256'],'regression endpoint changed');print(f'SF_REPR_PREDICTIONS: PASS samples={len(data)} rows={report["rows"]} tables={len(tables)} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));main(p.parse_args().research_root)
