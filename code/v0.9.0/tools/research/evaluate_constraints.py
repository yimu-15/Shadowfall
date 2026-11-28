"""Read-only development evaluation; joint held-out context/action included."""
import argparse,csv,json,sys,uuid,hashlib
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import validate_semantic_action as v
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import constraint_policy as m
import action_conditioned_policy as old
import relational_policy as rel
import active_policy as a
import robust_policy as r

PROTOCOL='sf-p5-008e-constraint-dev-v1'
DEV='semantic_action_dev_dc8db586827577be5eb28af353a837f4'
AUDIT='55e3748bf220827f61939eba51b984fa4557872d4ac776d90bfee882159f2f61'
COMMIT='c19e1c47f30aec86b748094214981a3bccfec28b'
KEYS=('protocol','rep','policy','cost_id')

def load(root):
    run=root/DEV; accepted=(root/(DEV+'_audit.json')).read_bytes();a.req(a.sha(accepted)==AUDIT,'accepted audit changed');ref=json.loads(accepted)
    audit,_=v.validate(run);a.req({k:x for k,x in ref.items() if k!='against'}==audit and audit['capture_commit_supplied']==COMMIT,'capture audit mismatch')
    truth={t['sample_id']:t for t in a.rows(run/'private/truth.jsonl')};ocr=rel.Model(rel.load_ocr(root),rel.Templates());data=[]
    for n,o in enumerate(a.rows(run/'public/observations.jsonl'),1):
        t=truth[o['sample_id']];mode=t['regime'];kind=o['action']['type'];paths=[o['frames'][0],o['pre_bag'],o['frames'][1],o['queries']['inspect_bag'],o['queries']['refresh_shop']];images=[a.rgb(run/'public'/p) for p in paths]
        states=[t['before'],t['before'],t['committed'] if mode=='clean' else t['before'],t['before'] if v.persistent(mode,'inspect_bag') else t['committed'],t['before'] if v.persistent(mode,'refresh_shop') else t['committed']]
        base={i:old.evidence(images[1 if i==3 else 0],images[i],'bag' if i==3 else 'shop',kind,ocr,i==2) for i in (2,3,4)}
        data.append(dict(sid=o['sample_id'],group=t['context']['index'],kind=kind,layout=t['context']['layout'],mode=mode,arm=t['dispatch'],label=int(t['expected']),request=o['action'],states=states,base=base,bag_keys={i:m.bag_keys(images[i]) for i in (1,3)}))
        if n%100==0:print(f'SF_CONSTRAINT_RGB {n}/1200',flush=True)
    a.req(len(data)==1200,'sample count');return data,ref

def folds(data):
    gs=sorted({z['group'] for z in data});ks=sorted({z['kind'] for z in data})
    for g in gs:yield 'loco',str(g),[z for z in data if z['group']!=g],[z for z in data if z['group']==g]
    for k in ks:yield 'loao',k,[z for z in data if z['kind']!=k],[z for z in data if z['kind']==k]
    for g in gs:
        for k in ks:yield 'joint',f'{g}:{k}',[z for z in data if z['group']!=g and z['kind']!=k],[z for z in data if z['group']==g and z['kind']==k]

def encode(z,templates,decoder=None):
    # Only base RGB features, RGB keys and public action enter the policy encoder.
    pre,post=(templates.decode(z['bag_keys'][i]) for i in (1,3))
    features={i:m.tokens(z['request'],z['base'][i],pre,post if i==3 else None) for i in (2,3,4)}
    if decoder is not None:
        for i,b in ((1,pre),(3,post)):
            target=m.annotations(z['states'][i]);
            for field,value in b.items():decoder[z['kind'],i,field].update(total=1,known=int(value is not None),correct=int(value==target[field]))
            count=m.count_potions(b);truth=sum(z['states'][i]['inventory_quantities'][j] for j in range(8) if z['states'][i]['inventory_items'][j]=='health_potion')
            decoder[z['kind'],i,'visible_potions'].update(total=1,known=int(count is not None),correct=int(count==truth))
        for i in (2,3,4):
            j=1 if i==3 else 0;e=z['base'][i];s0,s1=z['states'][j],z['states'][i]
            for field,target,tol in [('gold_before',s0['gold'],0),('gold_after',s1['gold'],0),('hp_before',s0['player_hp']/s0['player_max_hp'],.025),('hp_after',s1['player_hp']/s1['player_max_hp'],.025)]:
                val=e[field];decoder[z['kind'],i,field].update(total=1,known=int(val is not None),correct=int(val is not None and abs(val-target)<=tol))
            # Evaluate constraints against exact visible-state annotations, not hidden success.
            exact=dict(gold_before=s0['gold'],gold_after=s1['gold'],hp_before=s0['player_hp']/s0['player_max_hp'],hp_after=s1['player_hp']/s1['player_max_hp'])
            target=m.constraints(z['request'],exact,m.annotations(z['states'][1]),m.annotations(s1) if i==3 else None)
            for j,(val,tar) in enumerate(zip(features[i]['constraint_vector'],target)):
                decoder[z['kind'],i,f'constraint_{j}'].update(total=1,known=int(val!=m.U),correct=int(val==tar),correct_known=int(val!=m.U and val==tar))
    return dict(label=z['label'],group=z['group'],mode=z['mode'],features=features)

# Counters store sufficient statistics, not duplicated prediction rows.
def update(c,z,out):
    y=z['label'];act=out['action'];c.update(n=1,pos=y,neg=1-y,tp=int(y==1 and act==1),tn=int(y==0 and act==0),fp=int(y==0 and act==1),fn=int(y==1 and act==0),rej=int(act==2),pos_rej=int(y==1 and act==2),neg_rej=int(y==0 and act==2),q=len(out['queries']),bag=out['queries'].count('bag'),shop=out['queries'].count('shop'))

def metric(keys,k,c):
    n=c['n'];ci=k[3];cb,cs=a.COSTS[ci];cost=(5*c['fp']+c['fn']+.2*c['rej']+cb*c['bag']+cs*c['shop'])/n
    return dict(zip(keys,k),samples=n,positives=c['pos'],negatives=c['neg'],tp=c['tp'],tn=c['tn'],fp=c['fp'],fn=c['fn'],rejected=c['rej'],positive_rejected=c['pos_rej'],negative_rejected=c['neg_rej'],coverage=(n-c['rej'])/n,correct_coverage=(c['tp']+c['tn'])/n,success_recall=c['tp']/c['pos'] if c['pos'] else None,fpr=c['fp']/c['neg'] if c['neg'] else None,selective_error=(c['fp']+c['fn'])/(n-c['rej']) if n!=c['rej'] else None,queries=c['q'],bag_queries=c['bag'],shop_queries=c['shop'],mean_queries=c['q']/n,mean_total_cost=cost,mean_inclusive_cost=cost+cb)

def evaluate(data,emit=lambda x:None,progress=True):
    dims={'metrics':KEYS,'context_metrics':(*KEYS,'group'),'action_metrics':(*KEYS,'kind'),'regime_metrics':(*KEYS,'mode'),'arm_metrics':(*KEYS,'arm'),'contrast_metrics':(*KEYS,'contrast')}
    buckets={n:defaultdict(Counter) for n in dims};tables=[];decs=defaultdict(Counter);seen=Counter();rows=0
    for protocol,fold,train,test in folds(data):
        a.req(not {z['sid'] for z in train}&{z['sid'] for z in test},'fold overlap')
        templates=m.Templates.fit(train);tabs=m.fit([encode(z,templates) for z in train]);tables.append(dict(protocol=protocol,fold=fold,train_groups=sorted({z['group'] for z in train}),train_actions=sorted({z['kind'] for z in train}),templates=templates.export(),tables=[dict(rep=rep,policy=p,cost_id=ci,stages={s:[dict(history=list(k),**x) for k,x in sorted(t.items())] for s,t in tab.items()}) for (rep,p,ci),tab in tabs.items()]))
        decoder=defaultdict(Counter)
        for z in test:
            seen[protocol,z['sid']]+=1;encoded=encode(z,templates,decoder)['features']
            for rep in m.REPS:
                for ci in range(4):
                    for policy in m.POLICIES:
                        reads=[]
                        def read(j):reads.append(j);return encoded[j]
                        tab=tabs.get((rep,'uniform_static' if policy.startswith('fixed_') else policy,ci));out=m.execute(read,rep,policy,ci,tab)
                        expected=[] if policy in ('always_failure','reject_all') else [2]+[3 if q=='bag' else 4 for q in out['queries']]
                        a.req(reads==out['reads']==expected,'logical reveal')
                        record=dict(protocol=protocol,fold=fold,sample_id=z['sid'],group=z['group'],kind=z['kind'],mode=z['mode'],layout=z['layout'],arm=z['arm'],label=z['label'],rep=rep,policy=policy,cost_id=ci,**out);emit(record);rows+=1
                        k=(protocol,rep,policy,ci)
                        for name,tail in [('metrics',()),('context_metrics',(z['group'],)),('action_metrics',(z['kind'],)),('regime_metrics',(z['mode'],)),('arm_metrics',(z['arm'],))]:update(buckets[name][k+tail],z,out)
                        for arm in v.ARMS[1:] if z['arm']=='success' else (z['arm'],):update(buckets['contrast_metrics'][k+(arm,)],z,out)
        for k,c in decoder.items():decs[(protocol,*k)].update(c)
        if progress:print(f'SF_CONSTRAINT_FOLD {protocol} {fold} train={len(train)} test={len(test)}',flush=True)
    a.req(len(seen)==3*len(data) and set(seen.values())=={1},'OOF coverage')
    outputs={n:[metric(dims[n],k,c) for k,c in sorted(b.items())] for n,b in buckets.items()}
    outputs['decoder']=[dict(protocol=k[0],kind=k[1],view=k[2],field=k[3],total=c['total'],known=c['known'],correct=c['correct'],correct_known=c.get('correct_known',c['correct'])) for k,c in sorted(decs.items())]
    return rows,tables,outputs

def extras(outputs):
    lookup={tuple(z[k] for k in (*KEYS,'mode')):z for z in outputs['regime_metrics']};worst=[]
    for z in outputs['metrics']:
        k=tuple(z[x] for x in KEYS);cost=np.array([lookup[k+(f,)]['mean_total_cost'] for f in rel.MODES]);cov=np.array([lookup[k+(f,)]['coverage'] for f in rel.MODES])
        for name,prior in [('nominal',rel.NOMINAL),('uniform',rel.UNIFORM)]:
            vs=r.vertices(prior,.5);worst.append(dict(zip(KEYS,k),prior=name,rho=.5,worst_mixture_cost=float(max(vs@cost)),minimum_mixture_coverage=float(min(vs@cov))))
    outputs['worst_mixture']=worst
    ctx={tuple(z[k] for k in (*KEYS,'group')):z for z in outputs['context_metrics']};groups=sorted({z['group'] for z in outputs['context_metrics']});rng=np.random.default_rng(20261125);idx=rng.integers(0,len(groups),(2000,len(groups)));boot=[]
    for p in ('loco','loao','joint'):
        for ci in range(4):
            for rep,policy in [('generic','uniform_active'),('conditioned','uniform_active'),('conjunctive','uniform_active'),('constraint_vector','uniform_static'),('constraint_vector','fixed_bag'),('constraint_vector','always_failure'),('constraint_vector','reject_all')]:
                for name in ('mean_total_cost','success_recall','fpr','coverage'):
                    delta=np.array([ctx[p,'constraint_vector','uniform_active',ci,g][name]-ctx[p,rep,policy,ci,g][name] for g in groups]);lo,hi=np.quantile(delta[idx].mean(axis=1),[.025,.975]);boot.append(dict(protocol=p,cost_id=ci,control_rep=rep,control_policy=policy,metric=name,delta=float(delta.mean()),ci_low=float(lo),ci_high=float(hi),clusters=len(groups),degenerate=bool(np.ptp(delta)<1e-12)))
    outputs['paired_bootstrap']=boot

def main(root):
    data,audit=load(root);out=root/'constraint_runs'/('dev_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    with (out/'decisions.jsonl').open('x',encoding='utf-8') as f:
        rows,tables,outputs=evaluate(data,lambda z:f.write(json.dumps(z,allow_nan=False,separators=(',',':'))+'\n'))
    extras(outputs);a.req(rows==460800 and len(tables)==34 and len(outputs['metrics'])==384,'grid count')
    for name,records in outputs.items():
        with (out/(name+'.csv')).open('x',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    (out/'policy_tables.json').write_text(json.dumps(tables,allow_nan=False,indent=2)+'\n',encoding='utf-8')
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    report=dict(protocol=PROTOCOL,audit=audit,rows=rows,folds=len(tables),counts={k:len(v) for k,v in outputs.items()},metrics=outputs['metrics'],decoder=outputs['decoder'],source_sha256={Path(x).name:digest(Path(x)) for x in (__file__,m.__file__,old.__file__,rel.__file__,r.__file__,v.__file__)},file_sha256={p.name:digest(p) for p in out.iterdir()},historical_test_accessed=False,note='Development only. Train-fold visible-state supervision for exact bag templates; unknown on unseen or conflicting masks. First 8 visible slots only. Shop inventory/gear unavailable. Full five-arm training prior; balanced contrast evaluation reuses successes without refitting. Joint excludes both held context and held action. Offline precomputed evidence; logical query isolation only. Bootstrap descriptive six contexts, no refitting. Inclusive costs standardized common prebag, including no-observation controls. No population safety guarantee.')
    (out/'report.json').write_text(json.dumps(report,allow_nan=False,indent=2)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8')
    print(f'SF_CONSTRAINT_EVAL: PASS rows={rows} folds={len(tables)} metrics={len(outputs["metrics"])} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));main(p.parse_args().research_root)
