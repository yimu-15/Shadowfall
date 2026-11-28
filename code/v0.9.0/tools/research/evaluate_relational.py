"""Trusted grouped development evaluator. No independent test claim."""
from __future__ import annotations
import argparse,csv,json,sys,uuid
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import validate_counterfactual as cf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import relational_policy as m
import active_policy as a
import robust_policy as r
import diagnose_robust as d

PROTOCOL='sf-p5-007b-relational-dev-v1'
DEV='counterfactual_dev_f93b22fe3816d1ef9b760cb4f9697b3d'
SMOKE='counterfactual_smoke_7f161e1f2df267175140a99ec3410ef4'
COMMIT='706b2ac9cb9ad80b07cdb3ce9c7bd3f4f7b49ee7'
DIGESTS={'public/observations.jsonl':'7ca69063d605414a04d4e1afdac71de931cf37aa275d1dca72a5b429b99ff510','private/truth.jsonl':'b3db09dc8575c006995f4173097585ee21ff59abd725c8cbd347686bfcdb453c','private/run.jsonl':'8e4fc93fadd64fd652889428fca0294a515452e0f15c804a1afe9fa3f8b1dd1c'}


def load(run):
    audit,_=cf.validate(run)
    a.req(audit['split']=='dev' and audit['capture_commit_supplied']==COMMIT and {k.replace('\\','/'):v for k,v in audit['manifest_sha256'].items()}==DIGESTS,'accepted capture changed')
    obs=a.rows(run/'public/observations.jsonl'); truth={z['sample_id']:z for z in a.rows(run/'private/truth.jsonl')};rows=[]
    for o in obs:
        sid=o['sample_id'];t=truth[sid]; paths=tuple(run/'public'/p for p in [o['frames'][0],o['pre_bag'],o['frames'][1],o['queries']['inspect_bag'],o['queries']['refresh_shop']])
        state=[t['before'],t['before'],t['committed'] if t['regime']=='clean' else t['before'],t['before'] if cf.persistent(t['regime'],'inspect_bag') else t['committed'],t['before'] if cf.persistent(t['regime'],'refresh_shop') else t['committed']]
        # Audited fixtures have destination in first eight slots; no inference uses slot truth.
        if t['expected']:
            a.req(sum(x!=y for x,y in zip(t['before']['inventory_quantities'][:8],t['committed']['inventory_quantities'][:8]))==1,'destination not visible')
        rows.append(dict(sid=sid,group=t['context']['index'],layout=t['context']['layout'],mode=t['regime'],label=int(t['expected']),paths=paths,state=state))
    a.req(len(rows)==180 and Counter((z['group'],z['mode'],z['label']) for z in rows)==Counter({(g,f,y):3 for g in range(6) for f in m.MODES for y in (0,1)}),'factorial')
    return rows,audit


def quantities(state):return [q if k=='health_potion' else 0 for k,q in zip(state['inventory_items'][:8],state['inventory_quantities'][:8])]


def examples(rows,reader):
    for z in rows:
        for i in (1,3):yield 'bag',reader(z['paths'][i]),quantities(z['state'][i]),z['group']
        if z['mode']=='clean':yield 'receipt',reader(z['paths'][2]),z['label'],z['group']


def model_rows(rows,model,reader):
    out={p:[] for p in m.REPS}
    for z in rows:
        images={i:reader(p) for i,p in enumerate(z['paths'])}
        for rep in m.REPS:out[rep].append(dict(label=z['label'],group=z['group'],scenario=m.SCENARIO[z['mode']],history=m.histories(model,images,rep)))
    return out


def summary(rs):
    n=len(rs);fp=sum(z['action']==1 and z['label']==0 for z in rs);fn=sum(z['action']==0 and z['label']==1 for z in rs);rej=sum(z['action']==2 for z in rs);accepted=n-rej;qs=sum(len(z['queries']) for z in rs)
    cost=(5*fp+fn+.2*rej+sum(z['spent'] for z in rs))/n
    return dict(samples=n,accepted=accepted,coverage=accepted/n,fp=fp,fn=fn,rejected=rej,correct_coverage=(accepted-fp-fn)/n,selective_error=(fp+fn)/accepted if accepted else None,queries=qs,mean_queries=qs/n,mean_total_cost=cost,mean_inclusive_cost=cost+a.COSTS[rs[0]['cost_id']][0])


def aggregate(records,keys):
    buckets=defaultdict(list)
    for z in records:buckets[tuple(z[k] for k in keys)].append(z)
    return [dict(zip(keys,k),**summary(v)) for k,v in sorted(buckets.items())]


def decoder_audit(z,model,reader):
    rows=[];gold={};qty={}
    for i,p in enumerate(z['paths']):
        im=reader(p);panel='bag' if i in (1,3) else 'shop';g=model.gold(im,panel);state=z['state'][i];gold[i]=g
        rows.append(dict(group=z['group'],view=m.NAMES[i],kind='gold',known=int(g is not None),correct=int(g==state['gold']),total=1))
        if panel=='bag':
            q=model.quantities(im);qty[i]=q;target=quantities(state);rows.append(dict(group=z['group'],view=m.NAMES[i],kind='quantity_rows',known=sum(x is not None for x in q),correct=sum(x==y for x,y in zip(q,target)),total=8))
    for i in (2,3,4):
        j=1 if i==3 else 0;known=gold[j] is not None and gold[i] is not None
        correct=known and gold[j]-gold[i]==z['state'][j]['gold']-z['state'][i]['gold']
        rows.append(dict(group=z['group'],view=m.NAMES[i],kind='gold_delta',known=int(known),correct=int(correct),total=1))
    known=None not in qty[1] and None not in qty[3]
    correct=known and sum(qty[3])-sum(qty[1])==sum(quantities(z['state'][3]))-sum(quantities(z['state'][1]))
    rows.append(dict(group=z['group'],view='inspect_bag',kind='quantity_delta',known=int(known),correct=int(correct),total=1))
    return rows


def decoder_summary(rows):
    buckets=defaultdict(list)
    for z in rows:buckets[z['view'],z['kind']].append(z)
    return [dict(view=k[0],kind=k[1],**{f:sum(z[f] for z in v) for f in ('known','correct','total')}) for k,v in sorted(buckets.items())]


def run_cv(data,ocr,reader=a.rgb):
    records=[];fold_tables=[];partitions=[];oracle=[];dec=[]
    for g in sorted({z['group'] for z in data}):
        train=[z for z in data if z['group']!=g];test=[z for z in data if z['group']==g]
        a.req(not {p for z in train for p in z['paths']}&{p for z in test for p in z['paths']},'fold path overlap')
        templates=m.Templates.fit(examples(train,reader));model=m.Model(ocr,templates);tr=model_rows(train,model,reader);tabs=m.fit(tr)
        fold_tables.append(dict(group=g,train_groups=sorted({z['group'] for z in train}),templates=templates.export(),tables=[dict(rep=rep,policy=p,cost_id=ci,stages={s:[dict(history=list(k),**v) for k,v in sorted(t.items())] for s,t in table.items()}) for (rep,p,ci),table in tabs.items()]))
        for z in test:
            # Prediction API receives paths + frozen model only. Trusted outer loop appends labels afterwards.
            cache={}
            def read(p):
                if p not in cache:cache[p]=reader(p)
                return cache[p]
            for rep in m.REPS:
                for ci in range(4):
                    for p in m.POLICIES:
                        table=tabs.get((rep,'uniform_static' if p.startswith('fixed_') else p,ci));res=m.execute(z['paths'],model,rep,p,ci,table,read)
                        a.req(res['reads']==[0,1,2]+[3 if q=='bag' else 4 for q in res['queries']],'lazy read audit')
                        records.append(dict(sample_id=z['sid'],group=g,layout=z['layout'],mode=z['mode'],label=z['label'],rep=rep,policy=p,cost_id=ci,**res))
            dec.extend(decoder_audit(z,model,read))
        # Post-hoc within-fold empirical bounds (not a pooled/frozen deployable oracle).
        te=model_rows(test,model,reader)
        for rep,rs in te.items():
            partitions.extend(dict(group=g,rep=rep,**x) for x in d.partition_stats(rs))
            for ci,cost in enumerate(a.COSTS):
                for name,prior,rho in [('uniform',m.UNIFORM,0.),('rho50',m.NOMINAL,.5)]:
                    sol=d.global_solve(rs,cost,prior,rho)
                    oracle.append(dict(group=g,rep=rep,cost_id=ci,uncertainty=name,**sol))
        print(f'SF_REL_FOLD {g} train={len(train)} heldout={len(test)}',flush=True)
    return records,fold_tables,partitions,oracle,decoder_summary(dec)


def write_csv(path,rows):
    with path.open('x',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def main(root):
    data,audit=load(root/DEV);ocr=m.load_ocr(root);records,tables,partitions,oracle,decoder=run_cv(data,ocr)
    keys=('rep','policy','cost_id');metrics=aggregate(records,keys);folds=aggregate(records,(*keys,'group'));regimes=aggregate(records,(*keys,'mode'))
    lookup={(z['rep'],z['policy'],z['cost_id'],z['mode']):z for z in regimes};worst=[]
    for z in metrics:
        k=tuple(z[x] for x in keys);rs=[lookup[k+(f,)] for f in m.MODES];cost=np.array([v['mean_total_cost'] for v in rs]);cov=np.array([v['coverage'] for v in rs]);vs=r.vertices(m.NOMINAL,.5)
        worst.append(dict(zip(keys,k),worst_mixture_cost=float(max(vs@cost)),minimum_mixture_coverage=float(min(vs@cov))))
    a.req((len(records),len(tables),len(metrics),len(folds),len(regimes),len(partitions),len(oracle),len(decoder))==(23040,6,128,768,640,96,192,11),'output counts')
    out=root/'relational_runs'/('dev_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    for name,rs in [('metrics',metrics),('fold_metrics',folds),('regime_metrics',regimes),('worst_mixture',worst),('partitions',partitions),('oracle',oracle),('decoder',decoder)]:write_csv(out/(name+'.csv'),rs)
    (out/'policy_tables.json').write_text(json.dumps(tables,indent=2)+'\n',encoding='utf-8')
    with (out/'decisions.jsonl').open('x',encoding='utf-8') as f:
        for row in records:f.write(json.dumps(row,allow_nan=False)+'\n')
    report=dict(protocol=PROTOCOL,audit=audit,rows=len(records),folds=6,source_sha256={p.name:a.sha(p.read_bytes()) for p in (Path(__file__),Path(m.__file__),Path(r.__file__))},file_sha256={p.name:a.sha(p.read_bytes()) for p in out.iterdir()},metrics=metrics,worst_mixture=worst,decoder=decoder,partitions=partitions,oracle=oracle,historical_test_accessed=False,note='LOCO development only. Trusted evaluator reads private supervision; each fold model uses training groups only. 8 visible slot templates, not general inventory OCR. Query costs hypothetical; inclusive cost adds common pre-bag cost. Known fault labels only in fitting and evaluation. Oracle is within-fold hindsight, not heldout policy.')
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8');print(f'SF_REL_EVAL: PASS rows={len(records)} metrics={len(metrics)} folds={len(folds)} regimes={len(regimes)} partitions={len(partitions)} oracles={len(oracle)} path={out}')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));main(p.parse_args().research_root)
