"""Development LOCO and leave-one-action-out. No old holdout access."""
import argparse,csv,json,sys,uuid
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import validate_multi_action as v
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import action_conditioned_policy as m
import relational_policy as rel
import active_policy as a
import robust_policy as r

PROTOCOL='sf-p5-008c-action-conditioned-dev-v1'
DEV='multi_action_dev_53773653c7ef6e29578e02da7590192d'
COMMIT='571dd5be8a6cb3a5c9fbad0ad8f5da45bcf0f06c'
DIGESTS={'public/observations.jsonl':'780b8ba3266075088ea9e3ddf491ccd939b61ece8485f21bdfb4cd72ef2a33a2',
'private/truth.jsonl':'8ab8fa49be24c262637bcbc13570d54eb7de33e90b49f5857ab2696988fa6a92',
'private/run.jsonl':'86627036d53363be52ef883f6dc07ffefc46153678dd6b51a9d70d0cd663771e'}
AUDIT='b412e33b2a946917fde1ce90cb11e824e122a6a724e47f8976520f036f42e3f7'

def load(root):
    run=root/DEV
    a.req(a.sha((root/(DEV+'_audit.json')).read_bytes())==AUDIT,'accepted report changed')
    audit,_=v.validate(run)
    a.req(audit['capture_commit_supplied']==COMMIT and {k.replace('\\','/'):x for k,x in audit['manifest_sha256'].items()}==DIGESTS,'capture changed')
    truth={t['sample_id']:t for t in a.rows(run/'private/truth.jsonl')}
    model=rel.Model(rel.load_ocr(root),rel.Templates())
    data=[];dec=[]
    for o in a.rows(run/'public/observations.jsonl'):
        t=truth[o['sample_id']]; kind=o['action']['type']; mode=t['regime']
        paths=[o['frames'][0],o['pre_bag'],o['frames'][1],o['queries']['inspect_bag'],o['queries']['refresh_shop']]
        images=[a.rgb(run/'public'/p) for p in paths]
        states=[t['before'],t['before'],t['committed'] if mode=='clean' else t['before'],t['before'] if v.persistent(mode,'inspect_bag') else t['committed'],t['before'] if v.persistent(mode,'refresh_shop') else t['committed']]
        features={}
        for i in (2,3,4):
            j=1 if i==3 else 0
            e=m.evidence(images[j],images[i],'bag' if i==3 else 'shop',kind,model,i==2);features[i]=e
            for field,value,target,tol in [('gold_before',e['gold_before'],states[j]['gold'],0),('gold_after',e['gold_after'],states[i]['gold'],0),('hp_before',e['hp_before'],states[j]['player_hp']/states[j]['player_max_hp'],.025),('hp_after',e['hp_after'],states[i]['player_hp']/states[i]['player_max_hp'],.025)]:
                dec.append(dict(kind=kind,view=i,field=field,known=int(value is not None),correct=int(value is not None and abs(value-target)<=tol),total=1))
            # Audit semantic relation against the displayed state, not hidden outcome.
            changed=states[j]!=states[i]; target='consistent' if changed else 'unchanged'
            dec.append(dict(kind=kind,view=i,field='semantic_relation',known=int(e['conditioned']!='unknown'),correct=int(e['conditioned']==target),total=1))
        data.append(dict(sid=o['sample_id'],group=t['context']['index'],kind=kind,layout=t['context']['layout'],mode=mode,label=int(t['expected']),features=features))
    a.req(len(data)==480,'count');return data,audit,dec

def aggregate(records,keys):
    buckets=defaultdict(list)
    for z in records:buckets[tuple(z[k] for k in keys)].append(z)
    result=[]
    for k,rs in sorted(buckets.items()):
        n=len(rs);fp=sum(z['action']==1 and z['label']==0 for z in rs);fn=sum(z['action']==0 and z['label']==1 for z in rs);rej=sum(z['action']==2 for z in rs)
        q=sum(len(z['queries']) for z in rs);cost=(5*fp+fn+.2*rej+sum(z['spent'] for z in rs))/n
        # Common pre-bag observation cost is charged to all arms.
        result.append(dict(zip(keys,k),samples=n,fp=fp,fn=fn,rejected=rej,coverage=(n-rej)/n,correct_coverage=(n-rej-fp-fn)/n,selective_error=(fp+fn)/(n-rej) if n!=rej else None,queries=q,mean_queries=q/n,mean_total_cost=cost,mean_inclusive_cost=cost+a.COSTS[rs[0]['cost_id']][0]))
    return result

def evaluate(data):
    records=[];tables=[]
    for protocol,key in [('loco','group'),('loao','kind')]:
        for fold in sorted({z[key] for z in data}):
            train=[z for z in data if z[key]!=fold];test=[z for z in data if z[key]==fold]
            a.req(not {z['sid'] for z in train}&{z['sid'] for z in test},'fold overlap')
            receipts=m.fit_receipts(train);tabs=m.fit(train,receipts)
            tables.append(dict(protocol=protocol,fold=fold,train_groups=sorted({z['group'] for z in train}),train_actions=sorted({z['kind'] for z in train}),receipts=receipts,tables=[dict(rep=rep,policy=p,cost_id=ci,stages={s:[dict(history=list(k),**val) for k,val in sorted(t.items())] for s,t in table.items()}) for (rep,p,ci),table in tabs.items()]))
            for z in test:
                for rep in m.REPS:
                    for ci in range(4):
                        for policy in m.POLICIES:
                            accessed=[]
                            def read(j):
                                accessed.append(j);return z['features'][j]
                            table=tabs.get((rep,'uniform_static' if policy.startswith('fixed_') else policy,ci))
                            out=m.execute(read,rep,policy,ci,table,receipts)
                            a.req(accessed==out['reads']==[2]+[3 if q=='bag' else 4 for q in out['queries']],'logical read audit')
                            records.append(dict(protocol=protocol,fold=fold,sample_id=z['sid'],group=z['group'],kind=z['kind'],layout=z['layout'],mode=z['mode'],label=z['label'],rep=rep,policy=policy,cost_id=ci,**out))
            print(f'SF_ACTION_FOLD {protocol} {fold} train={len(train)} test={len(test)}',flush=True)
    return records,tables

def write(path,rs):
    with path.open('x',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)

def main(root):
    data,audit,dec=load(root);rs,tables=evaluate(data)
    keys=('protocol','rep','policy','cost_id')
    metrics=aggregate(rs,keys);groups=aggregate(rs,(*keys,'group'));actions=aggregate(rs,(*keys,'kind'));regimes=aggregate(rs,(*keys,'mode'))
    lookup={tuple(z[k] for k in (*keys,'mode')):z for z in regimes};worst=[]
    for z in metrics:
        k=tuple(z[x] for x in keys);cs=np.array([lookup[k+(f,)]['mean_total_cost'] for f in rel.MODES]);cov=np.array([lookup[k+(f,)]['coverage'] for f in rel.MODES])
        for name,prior in [('nominal',rel.NOMINAL),('uniform',rel.UNIFORM)]:
            vs=r.vertices(prior,.5);worst.append(dict(zip(keys,k),prior=name,rho=.5,worst_mixture_cost=float(max(vs@cs)),minimum_mixture_coverage=float(min(vs@cov))))
    db=defaultdict(Counter)
    for z in dec:db[z['kind'],z['view'],z['field']].update({f:z[f] for f in ('known','correct','total')})
    decoder=[dict(kind=k[0],view=k[1],field=k[2],**c) for k,c in sorted(db.items())]
    a.req((len(rs),len(tables),len(metrics),len(groups),len(actions),len(regimes),len(worst),len(decoder))==(184320,10,384,2304,1536,1920,768,60),'output counts')
    out=root/'action_conditioned_runs'/('dev_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    for name,rows in [('metrics',metrics),('context_metrics',groups),('action_metrics',actions),('regime_metrics',regimes),('worst_mixture',worst),('decoder',decoder)]:write(out/(name+'.csv'),rows)
    (out/'policy_tables.json').write_text(json.dumps(tables,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    with (out/'decisions.jsonl').open('x',encoding='utf-8') as f:
        for z in rs:f.write(json.dumps(z,allow_nan=False)+'\n')
    report=dict(protocol=PROTOCOL,audit=audit,rows=len(rs),folds=len(tables),metrics=metrics,decoder=decoder,worst_mixture=worst,source_sha256={Path(p).name:a.sha(Path(p).read_bytes()) for p in (__file__,m.__file__,rel.__file__,r.__file__,v.__file__)},file_sha256={p.name:a.sha(p.read_bytes()) for p in out.iterdir()},historical_test_accessed=False,note='Development only. LOAO shares contexts across actions, known action semantics pre-specified. All RGB features precomputed in trusted evaluator; logical per-policy query reveal, not online compute or OS isolation. Gear ROI change proxy, HP bar fraction not numeric OCR. Common pre-bag cost. DP pooled across actions.')
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    (out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8')
    print(f'SF_ACTION_EVAL: PASS rows={len(rs)} metrics={len(metrics)} folds={len(tables)} contexts={len(groups)} actions={len(actions)} regimes={len(regimes)} worst={len(worst)} decoder={len(decoder)} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));main(p.parse_args().research_root)
