"""Finite observation-history DP with rectangular conditional mixture uncertainty.
Train only on the original pilot and its symmetric interventions. Regression on
v0.5.9 is post-hoc, never independent. No hidden scenario input at prediction.
"""
from __future__ import annotations
import argparse,json,uuid
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import active_policy as a
import bidirectional_policy as b

PROTOCOL='sf-p5-006a-robust-regression-v1'
STRESS='bidir_stress_1789635c50e64ee299a6df6aca687724'
NOMINAL=(.8,.05,.05,.05,.05)
POLICIES=('reject_all','frozen_receipt','bayes_static','bayes_active','uniform_active','robust25','robust50','robust100','robust50_static')
SPEC={'bayes_static':(NOMINAL,0,False),'bayes_active':(NOMINAL,0,True),'uniform_active':((.2,)*5,0,True),'robust25':(NOMINAL,.25,True),'robust50':(NOMINAL,.5,True),'robust100':(NOMINAL,1.,True),'robust50_static':(NOMINAL,.5,False)}
ACTIONS=('reject','failure','success','bag','shop')
STOP={'reject':2,'failure':0,'success':1}
MIN_GROUPS=3

def symbol(model,v):
    # Never include absolute gold, hash, group, ID, label, scenario or hidden state.
    p=model.prob(v)
    return json.dumps([p,[[e['view'],e['reason'],e['delta'] if e['delta'] in (0,10) else None,e['vote'],e.get('receipt_vote')] for e in model.last]],separators=(',',':'))

def histories(paths,model,reader=a.rgb):
    # Training only: all views. The predictor uses execute(), not this routine.
    v=a.Revealed(paths,reader); i=symbol(model,v)
    v.query('bag'); ba=symbol(model,v);v.query('shop');bo=symbol(model,v)
    v=a.Revealed(paths,reader);v.query('shop');sh=symbol(model,v)
    return {'initial':[i],'bag':[i,ba],'shop':[i,sh],'both':[i,ba,bo]}

def vertices(prior,rho):
    p=np.asarray(prior,float);a.req(p.shape==(5,) and np.all(p>=0) and np.isclose(p.sum(),1) and 0<=rho<=1,'invalid uncertainty')
    return (1-rho)*p+rho*np.eye(5) if rho else p[None,:]

def validate_train(rows):
    a.req(len(rows)==600,'training count');seen=set();counts=Counter();sources={}
    for r in rows:
        a.req(set(r)=={'source_id','label','group','scenario','history'} and r['label'] in (0,1) and r['scenario'] in b.SCENARIOS and type(r['group']) is int and r['group'] in range(6),'training row')
        a.req(sources.setdefault(r['source_id'],(r['label'],r['group']))==(r['label'],r['group']),'source label/group mismatch')
        k=(r['source_id'],r['scenario']);a.req(k not in seen,'duplicate training');seen.add(k);counts[r['group'],r['scenario'],r['label']]+=1
        h=r['history'];a.req(set(h)==set(a.VIEWS) and [len(h[k]) for k in a.VIEWS]==[1,2,2,3] and h['bag'][:1]==h['shop'][:1]==h['initial'] and h['both'][:2]==h['bag'],'history prefix')
    a.req(len(sources)==120 and len(seen)==len(sources)*5,'source coverage');a.req(counts==Counter({(g,sc,y):10 for g in range(6) for sc in b.SCENARIOS for y in (0,1)}),'training factorial')

def solve(rows,cost,prior,rho,allow_query=True,min_groups=MIN_GROUPS):
    """Local conditional distributions obtained by conditioning each prior vertex.
    Rectangular closure allows different vertices at different histories. This
    is conservative relative to a single fixed prior, not exact global minimax.
    Equal training counts per scenario required by validate_train in production.
    """
    vs=vertices(prior,rho);tables={};bucket={stage:defaultdict(list) for stage in a.VIEWS}
    for r in rows:
        for stage,hh in r['history'].items():bucket[stage][tuple(hh)].append(r)
    for stage in ('both','shop','bag','initial'):
        tables[stage]={}
        for key,rs in bucket[stage].items():
            ids=np.array([b.SCENARIOS.index(r['scenario']) for r in rs]); yy=np.array([r['label'] for r in rs]); weights=vs[:,ids]; weights=weights[weights.sum(axis=1)>0];weights=weights/weights.sum(axis=1,keepdims=True)
            ng=len({r['group'] for r in rs}); values={'reject':a.REJECT}
            if ng>=min_groups and len(weights):
                values.update(failure=float(max(weights@(a.FN*yy))),success=float(max(weights@(a.FP*(1-yy)))))
                if allow_query:
                    for q,child,c in [('bag','bag',cost[0]),('shop','shop' if stage=='initial' else 'both',cost[1])]:
                        if stage not in ('initial','bag') or (stage=='bag' and q=='bag'):continue
                        vals=np.array([tables[child][tuple(r['history'][child])]['value'] for r in rs]);values[q]=float(c+max(weights@vals))
            action=min(values,key=lambda q:(round(values[q],12),ACTIONS.index(q)))
            tables[stage][key]={'action':action,'value':values[action],'options':values,'groups':ng,'samples':len(rs),'posterior_interval':[float(min(weights@yy)),float(max(weights@yy))] if len(weights) else [0.,1.]}
    return tables

def freeze_tables(rows):
    validate_train(rows);return {(p,ci):solve(rows,c,prior,rho,allow) for p,(prior,rho,allow) in SPEC.items() for ci,c in enumerate(a.COSTS)}

def serialize(tables):
    return [dict(policy=p,cost_id=ci,stages={s:[dict(history=list(k),**v) for k,v in sorted(t.items())] for s,t in stages.items()}) for (p,ci),stages in tables.items()]

def execute(paths,model,policy,ci,table=None,legacy=None,reader=a.rgb):
    cost=a.COSTS[ci]
    if policy=='frozen_receipt':
        class Adapter:
            def choose(self,stage,key,allowed):return legacy.pick(stage,(model.p,model.status),allowed)
        return a.execute(paths,model,'value_sequential',cost,Adapter(),reader=reader)
    v=a.Revealed(paths,reader);initial=v.key();qs=[];spent=0.;stage='initial';hh=[symbol(model,v)];trace=[]
    while True:
        entry=None if table is None else table[stage].get(tuple(hh));act='reject' if entry is None else entry['action'];trace.append(dict(stage=stage,history=hh[:],decision=act,known=entry is not None))
        if act in STOP:break
        a.req(act in ('bag','shop') and (stage=='initial' or (stage=='bag' and act=='shop')),'invalid tree path')
        v.query(act);qs.append(act);spent+=cost[0 if act=='bag' else 1];stage='bag' if act=='bag' else 'both' if len(qs)==2 else 'shop';hh.append(symbol(model,v))
    return dict(action=STOP[act],queries=qs,spent=spent,reads=v.reads,initial_key=initial,final_key=v.key(),trace=trace)

def predict(data,out,model,tables,legacy,prov,train_hashes,reader=a.rgb):
    out.mkdir(parents=True,exist_ok=False);(out/'policy_tables.json').write_text(json.dumps(serialize(tables),indent=2)+'\n',encoding='utf-8');n=0;endpoints=set();consistency={}
    with (out/'predictions.jsonl').open('x',encoding='utf-8') as stream:
        for j,(sid,paths) in enumerate(data):
            cache={}
            def read(p):
                if p not in cache:cache[p]=reader(p)
                return cache[p]
            for ci in range(4):
                for p in POLICIES:
                    r=execute(paths,model,p,ci,tables.get((p,ci)),legacy[ci],read);q=r['queries'];a.req(r['reads']==[0,1]+[2 if z=='bag' else 3 for z in q],'query isolation')
                    # Audit every decision prefix, not just final results.
                    keys=[tuple(r['initial_key'])];ks=tuple(r['final_key']);keys.extend(ks[:i+3] for i in range(len(q)))
                    choices=q+[r['action']]
                    for k,x in zip(keys,choices):
                        key=(p,ci,k,tuple(q[:len(k)-2]));a.req(consistency.setdefault(key,x)==x,'identical revealed history inconsistent')
                    stream.write(json.dumps(dict(sample_id=sid,policy=p,cost_id=ci,**r),allow_nan=False)+'\n');n+=1
            endpoints.update(a.sha(read(p).tobytes()) for p in paths)
            if (j+1)%100==0:print(f'SF_ROBUST_PREDICT {j+1}/{len(data)}',flush=True)
    a.req(not endpoints&train_hashes,'development RGB overlap')
    r=dict(protocol=PROTOCOL,samples=len(data),rows=n,provenance=prov,endpoint_sha256=a.sha('\n'.join(sorted(endpoints)).encode()),prediction_sha256=a.sha((out/'predictions.jsonl').read_bytes()),tables_sha256=a.sha((out/'policy_tables.json').read_bytes()),regression_label_accessed=False,historical_test_accessed=False,note='Post-hoc regression; rectangular conditional prior uncertainty on discrete evidence, not global exact minimax or safety certificate.')
    (out/'prediction_report.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');(out/'PREDICTIONS_FROZEN').write_text(PROTOCOL+'\n',encoding='utf-8');return r

def main(root,trainfile):
    payload=json.loads(trainfile.read_text(encoding='utf-8'));a.req(payload['protocol']==PROTOCOL and payload['source_run']==a.RUN,'training source');rows=payload['rows'];validate_train(rows)
    models,fits,_,prov,hashes=b.freeze(root);a.req(payload['frozen_values_sha256']==b.FROZEN_VALUES and payload['feature_source_sha256']==a.sha(Path(__file__).read_bytes()),'training provenance')
    data,m=b.public_rows(root/STRESS,b.STRESS_SCHEMA,1200);prov.update(stress_run=STRESS,stress_manifest_sha256=m,training_sha256=a.sha(trainfile.read_bytes()),predictor_sha256=a.sha(Path(__file__).read_bytes()),training_source=a.RUN,prior=NOMINAL)
    out=root/'robust_runs'/('reg_'+uuid.uuid4().hex);r=predict(data,out,models['receipt'],freeze_tables(rows),{ci:fits['receipt',ci][0] for ci in range(4)},prov,hashes)
    print(f'SF_ROBUST_PREDICTIONS: PASS samples={r["samples"]} rows={r["rows"]} regression_label_accessed=false path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('training',type=Path);p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args();main(args.research_root,args.training)
