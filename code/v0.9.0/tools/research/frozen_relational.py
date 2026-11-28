"""Frozen counterfactual protocol. Fit/dev, public-only predict, then trusted evaluation.
No OS sandbox claim. Costs hypothetical; fixed offline bag->shop order.
"""
from __future__ import annotations
import argparse,json,subprocess,sys,re,uuid,platform
import cv2, scipy, sklearn, PIL
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import evaluate_relational as e
import diagnose_robust as d
import validate_counterfactual as cf
import validate_counterfactual_holdout as ho
import relational_policy as m
import missingness_policy as miss
import robust_policy as r
import active_policy as a

PROTOCOL='sf-p5-008a-frozen-v1'
ROOT=Path('data/research')
FREEZE='frozen_v066'
LEAN='gold_receipt_shopref'
REPS=(*m.REPS,LEAN)
BACKOFF=('naive_backoff','supported_backoff','sensitivity_backoff')
CONFIGS=tuple((rep,p) for rep in REPS for p in m.POLICIES)+tuple((rep,p) for rep in BACKOFF for p in ('uniform_active','robust50'))
KEYS=('rep','policy','cost_id')
MAIN=('gold_receipt','uniform_active')
CONTROLS=(('gold_receipt','uniform_static'),('gold_receipt','fixed_bag'),('gold_receipt','fixed_shop'),('gold_receipt','fixed_both'),('gold_receipt','robust50'),('gold','uniform_active'),('fused','uniform_active'),(LEAN,'uniform_active'))
SPEC=dict(protocol=PROTOCOL,main=list(MAIN),primary_cost_id=0,primary_distribution='equal_mass_five_regimes',primary_metric='mean_total_cost',configs=[list(x) for x in CONFIGS],costs=[list(x) for x in a.COSTS],loss=[5,1,.2],groups=list(range(6,18)),layouts=list(range(6)),novel_layouts=[3,4,5],smoke_group=18,query_order=['bag','shop'],bootstrap_seed=20261125,bootstrap_reps=2000,contrasts=[list(x) for x in CONTROLS],gamma=miss.GAMMA,min_conditional_groups=miss.MIN_CONDITIONAL_GROUPS,oracle=['uniform','nominal_rho50'],notes='Gold Receipt retains pre-bag gold reference. Lean variant uses pre-shop gold for bag delta, never reads pre-bag. All costs hypothetical. No independent natural failure or online claim.')

def jread(p):return json.loads(p.read_text(encoding='utf-8'))
def jwrite(p,o):
    with p.open('x',encoding='utf-8',newline='\n') as f:json.dump(o,f,indent=2,allow_nan=False);f.write('\n')
def digest(p):return a.sha(p.read_bytes())
def git(*args):return subprocess.check_output(['git',*args],text=True,encoding='utf-8').strip()
def current():
    a.req(not git('status','--porcelain','--untracked-files=all'),'clean committed code required')
    return git('rev-parse','HEAD')
def runtime():
    return dict(python=platform.python_version(),numpy=np.__version__,opencv=cv2.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__,pillow=PIL.__version__)

def source_hashes():
    # All tracked project/code files; no research data or private holdout reads.
    paths=git('ls-files').splitlines();out={}
    for name in paths:
        p=Path(name)
        if p.suffix in ('.py','.gd','.ps1','.tscn','.tres','.godot','.cfg') and not name.startswith('data/'):
            out[name]=digest(p)
    return out

def model_token(model,images,i,rep):
    if rep==LEAN:
        if i==3:return json.dumps([m.delta(model.gold(images[3],'bag'),model.gold(images[0],'shop'),10)],separators=(',',':'))
        rep='gold_receipt'
    return model.token(images,i,rep)

def fit_bundle(data,ocr,reader=a.rgb):
    templates=m.Templates.fit(e.examples(data,reader));model=m.Model(ocr,templates)
    rs=e.model_rows(data,model,reader);rs[LEAN]=[]
    for z in data:
        images={i:reader(z['paths'][i]) for i in (0,2,3,4)}
        i,b,s=(model_token(model,images,k,LEAN) for k in (2,3,4))
        rs[LEAN].append(dict(label=z['label'],group=z['group'],scenario=m.SCENARIO[z['mode']],history={'initial':[i],'bag':[i,b],'shop':[i,s],'both':[i,b,s]}))
    tabs={(rep,p,ci):r.solve(rs[rep],cost,*spec) for rep in REPS for p,spec in m.SPEC.items() for ci,cost in enumerate(a.COSTS)}
    return templates.export(),[dict(rep=rep,policy=p,cost_id=ci,stages={s:[dict(history=list(k),**v) for k,v in sorted(t.items())] for s,t in tab.items()}) for (rep,p,ci),tab in tabs.items()]

def decode_bundle(bundle,ocr):
    t=m.Templates();t.rows={(x['slot'],bytes.fromhex(x['mask'])):x['quantity'] for x in bundle['templates']['rows']};t.receipts=bundle['templates']['receipts']
    tabs={(x['rep'],x['policy'],x['cost_id']):{s:{tuple(v['history']):{k:val for k,val in v.items() if k!='history'} for v in rows} for s,rows in x['stages'].items()} for x in bundle['tables']}
    a.req(len(tabs)==len(bundle['tables'])==80 and set(tabs)=={(rep,p,ci) for rep in REPS for p in m.SPEC for ci in range(4)},'table factorial')
    return m.Model(ocr,t),tabs

def freeze(root):
    commit=current();out=root/FREEZE;a.req(not out.exists(),'refusing overwrite of freeze')
    a.req(not any(root.glob('counterfactual_holdout*')),'holdout capture exists before freeze')
    accepted={e:'43a213370840780efc32ee7899cbb4ec78899190401076fede627f2b4b32ce07',m:'1bf89a92ecfe432ee7435e8c90ed3fc6de53f68456feac10e6d7196002d67963',r:'b9a72193ec4b71d9c61c0c30384aaa67946d889c134172d54421e076824a052e',miss:'569e241757f346f930c7e0cb5c9a8da511fa4b67b794d81f4ce57cda8c84d5b5'}
    a.req(all(digest(Path(mod.__file__))==expected for mod,expected in accepted.items()),'accepted policy source changed')
    data,audit=e.load(root/e.DEV);ocr=m.load_ocr(root);templates,tables=fit_bundle(data,ocr)
    bundle=dict(spec=SPEC,commit=commit,runtime=runtime(),source_sha256=source_hashes(),development_audit=audit,templates=templates,tables=tables,train_groups=list(range(6)),train_samples=180)
    out.mkdir(parents=True,exist_ok=False);jwrite(out/'bundle.json',bundle);sha=digest(out/'bundle.json');(out/'COMPLETE').write_text(sha+'\n',encoding='utf-8');print(f'SF_FROZEN: PASS train=180 groups=6 tables={len(tables)} sha256={sha} path={out}')

def get_freeze(root):
    out=root/FREEZE;p=out/'bundle.json';sha=digest(p);a.req((out/'COMPLETE').read_text().strip()==sha,'freeze digest mismatch')
    b=jread(p);a.req(b['spec']==SPEC and b['commit']==current() and b['runtime']==runtime() and b['source_sha256']==source_hashes(),'frozen code/protocol changed');a.req(b['train_samples']==180 and b['train_groups']==list(range(6)),'training provenance');return b,sha

def public_rows(public,n):
    public=public.resolve();obs=a.rows(public/'observations.jsonl');seen=set();out=[]
    for o in obs:
        sid=o['sample_id'];a.req(set(o)=={'sample_id','action','frames','pre_bag','queries'} and o['action']==a.ACTION and set(o['queries'])=={'inspect_bag','refresh_shop'},'public schema')
        a.req(isinstance(sid,str) and re.fullmatch('[0-9a-f]{32}',sid) and sid not in seen,'sample ID');seen.add(sid)
        rel=[f'frames/{sid}/{k}.png' for k in m.NAMES];a.req([o['frames'][0],o['pre_bag'],o['frames'][1],o['queries']['inspect_bag'],o['queries']['refresh_shop']]==rel and len(o['frames'])==2,'public paths')
        paths=tuple(public/p for p in rel);a.req(all(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(public/'frames') for p in paths),'unsafe path');out.append((sid,paths))
    a.req(len(out)==n and [sid for sid,_ in out]==sorted(seen),'public count/order');return out

class Sample:
    def __init__(self,paths,model,reader=a.rgb):self.paths=paths;self.model=model;self.reader=reader;self.images={};self.tokens={}
    def read(self,i):
        if i not in self.images:self.images[i]=self.reader(self.paths[i])
        return self.images[i]
    def run(self,rep,policy,ci,tabs):
        base_rep='fused' if rep in BACKOFF else rep
        reads=[0,2] if rep==LEAN else [0,1,2];images={i:self.read(i) for i in reads}
        def token(i):
            key=(base_rep,i)
            if key not in self.tokens:self.tokens[key]=model_token(self.model,images,i,base_rep)
            return self.tokens[key]
        stage='initial';hh=[token(2)];qs=[];trace=[];cost=a.COSTS[ci]
        forced={'fixed_bag':['bag'],'fixed_shop':['shop'],'fixed_both':['bag','shop']}.get(policy,[])
        table=tabs.get((base_rep,'uniform_static' if forced else policy,ci))
        while True:
            if rep in BACKOFF:
                act,meta=miss.choose(rep,stage,hh,table,tabs['gold_receipt',policy,ci]);entry=meta['known']
            else:
                v=table[stage].get(tuple(hh)) if table is not None else None;entry=v is not None
                act=forced[len(qs)] if len(qs)<len(forced) else v['action'] if v is not None else 'reject'
            trace.append(dict(stage=stage,history=hh[:],action=act,known=entry))
            if act in r.STOP:break
            a.req(stage=='initial' and act in ('bag','shop') or stage=='bag' and act=='shop','query order')
            idx=3 if act=='bag' else 4;images[idx]=self.read(idx);reads.append(idx);qs.append(act);stage='bag' if act=='bag' else 'both' if len(qs)==2 else 'shop';hh.append(token(idx))
        return dict(action=r.STOP[act],queries=qs,reads=reads,spent=sum(cost[0 if q=='bag' else 1] for q in qs),trace=trace)

def predict(root,public):
    # This stage receives public directory only. No holdout private manifest read.
    b,sha=get_freeze(root);model,tabs=decode_bundle(b,m.load_ocr(root));public=public.resolve();a.req(public.name=='public' and re.fullmatch('counterfactual_holdout_[0-9a-f]{32}',public.parent.name),'holdout public directory required')
    data=public_rows(public,720);out=root/'frozen_relational_runs'/('eval_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False);n=0
    with (out/'predictions.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for j,(sid,paths) in enumerate(data):
            sample=Sample(paths,model)
            for rep,policy in CONFIGS:
                for ci in range(4):
                    res=sample.run(rep,policy,ci,tabs);f.write(json.dumps(dict(sample_id=sid,rep=rep,policy=policy,cost_id=ci,**res),allow_nan=False)+'\n');n+=1
            if (j+1)%100==0:print(f'SF_FROZEN_PREDICT {j+1}/720',flush=True)
    a.req(n==132480,'prediction count');report=dict(protocol=PROTOCOL,freeze_sha256=sha,source_run=public.parent.name,public_sha256=digest(public/'observations.jsonl'),predictions_sha256=digest(out/'predictions.jsonl'),rows=n,samples=720,holdout_private_read_by_predictor=False,note='Programmatic separation, not OS isolation. Only requested RGB is decoded per policy; shared per-sample cache across comparisons.')
    jwrite(out/'prediction_report.json',report);(out/'PREDICTIONS_FROZEN').write_text(digest(out/'prediction_report.json')+'\n',encoding='utf-8');print(f'SF_FROZEN_PRED: PASS rows={n} samples=720 path={out}')

def audited_capture(root,run,b,sha,split):
    audit,hashes=ho.validate(run);a.req(audit['split']==split and audit['freeze_sha256']==sha and audit['capture_commit_supplied']==b['commit'],'capture not tied to freeze')
    for old in (e.DEV,e.SMOKE):
        report,h=cf.validate(root/old)
        expected=e.DIGESTS if old==e.DEV else {'public/observations.jsonl':'33d7817291142a80fea175d0d88be3a4c9e334373c8d353cc36348ae8fb19b5b','private/truth.jsonl':'cb20044b3dc4dffd068d94dabba8325997694913eeee4d1f4fe3327dbaa0e564','private/run.jsonl':'a9b3294c39b45d003e7a65b76c1720fb8901379f4d47f47cb6a3884c4a5f43c4'}
        a.req({k.replace('\\','/'):v for k,v in report['manifest_sha256'].items()}==expected,'accepted capture changed')
        a.req(not hashes&h,'RGB overlap with '+old)
    return audit,hashes

def only_run(root,split):
    pattern='counterfactual_'+split+'_*';runs=[p for p in root.glob(pattern) if (p/'COMPLETE').is_file() and re.fullmatch(pattern.replace('*','[0-9a-f]{32}'),p.name)]
    a.req(len(runs)==1,'exactly one completed '+split+' capture required');return runs[0]

def smoke(root):
    b,sha=get_freeze(root);run=only_run(root,'holdout_smoke');audit,_=audited_capture(root,run,b,sha,'holdout_smoke');target=root/(run.name+'_audit.json')
    if target.exists():a.req(jread(target)==audit,'smoke audit changed')
    else:jwrite(target,audit)
    print('SF_FROZEN_SMOKE: PASS '+json.dumps(dict(samples=audit['samples'],pooled=audit['pooled'],freeze_sha256=sha,path=str(target))))

def summary(rows):
    z=e.summary(rows);z['mean_required_cost']=z['mean_total_cost']+(0 if rows[0]['rep']==LEAN else a.COSTS[rows[0]['cost_id']][0]);return z

def aggregate(records,keys):
    buckets=defaultdict(list)
    for z in records:buckets[tuple(z[k] for k in keys)].append(z)
    return [dict(zip(keys,k),**summary(v)) for k,v in sorted(buckets.items())]

def assess(records):
    metrics=aggregate(records,KEYS);contexts=aggregate(records,(*KEYS,'group'));regimes=aggregate(records,(*KEYS,'mode'));layouts=aggregate(records,(*KEYS,'layout'));novel=aggregate(records,(*KEYS,'layout_family'))
    look={(z['rep'],z['policy'],z['cost_id'],z['mode']):z for z in regimes};worst=[]
    for row in metrics:
        k=tuple(row[x] for x in KEYS);rs=[look[k+(f,)] for f in m.MODES]
        for name,prior in [('nominal_rho50',m.NOMINAL),('uniform_rho50',m.UNIFORM)]:
            vs=r.vertices(prior,.5);worst.append(dict(zip(KEYS,k),uncertainty=name,worst_mixture_cost=float(max(vs@np.array([z['mean_total_cost'] for z in rs]))),worst_required_cost=float(max(vs@np.array([z['mean_required_cost'] for z in rs]))),minimum_mixture_coverage=float(min(vs@np.array([z['coverage'] for z in rs])))))
    lookup={(z['rep'],z['policy'],z['cost_id'],z['group']):z for z in contexts};groups=sorted({z['group'] for z in contexts});rng=np.random.default_rng(SPEC['bootstrap_seed']);indices=rng.integers(0,len(groups),(SPEC['bootstrap_reps'],len(groups)));boot=[]
    for ci in range(4):
        for control in CONTROLS:
            for field in ('mean_total_cost','mean_required_cost','correct_coverage','mean_queries'):
                delta=np.array([lookup[(*MAIN,ci,g)][field]-lookup[(*control,ci,g)][field] for g in groups]);lo,hi=np.quantile(delta[indices].mean(1),[.025,.975]);boot.append(dict(cost_id=ci,control_rep=control[0],control_policy=control[1],metric=field,delta=float(delta.mean()),ci_low=float(lo),ci_high=float(hi),clusters=len(groups),degenerate=bool(np.ptp(delta)<1e-12)))
    return dict(metrics=metrics,context_metrics=contexts,regime_metrics=regimes,layout_metrics=layouts,layout_family_metrics=novel,worst_mixture=worst,paired_bootstrap=boot)

def oracle_rows(sample,group,mode,label):
    images={i:sample.read(i) for i in range(5)};hashes={i:a.sha(im.tobytes()) for i,im in images.items()}
    def hist(initial,bag,shop):return {'initial':initial,'bag':initial+[bag],'shop':initial+[shop],'both':initial+[bag,shop]}
    common=dict(label=label,group=group,scenario=m.SCENARIO[mode]);out={}
    for rep in REPS:
        i,b,s=(model_token(sample.model,images,k,rep) for k in (2,3,4));out[rep]=dict(**common,history=hist([i],b,s))
    out['rgb']=dict(**common,history=hist([hashes[i] for i in (0,1,2)],hashes[3],hashes[4]))
    out['rgb_shopref']=dict(**common,history=hist([hashes[i] for i in (0,2)],hashes[3],hashes[4]))
    return out

def oracle_summary(histories):
    partitions=[];oracle=[]
    for rep,rows in histories.items():
        if rep in REPS:d.check_coarsening(histories['rgb_shopref' if rep==LEAN else 'rgb'],rows)
        partitions.extend(dict(rep=rep,**v) for v in d.partition_stats(rows))
        for ci,cost in enumerate(a.COSTS):
            for name,prior,rho in [('uniform',m.UNIFORM,0.),('nominal_rho50',m.NOMINAL,.5)]:
                sol=d.global_solve(rows,cost,prior,rho);a.req(sol['feasible'] and sol['solver_status']==0,'oracle solve');oracle.append(dict(rep=rep,cost_id=ci,uncertainty=name,**sol))
    ix={(z['rep'],z['cost_id'],z['uncertainty']):z['worst'] for z in oracle}
    for rep in REPS:
        for ci in range(4):
            for name in ('uniform','nominal_rho50'):
                a.req(ix['rgb_shopref' if rep==LEAN else 'rgb',ci,name]<=ix[rep,ci,name]+1e-7,'oracle ordering')
    return partitions,oracle

def evaluate(root,pred,run):
    b,sha=get_freeze(root);pr=jread(pred/'prediction_report.json');a.req((pred/'PREDICTIONS_FROZEN').read_text().strip()==digest(pred/'prediction_report.json') and pr['freeze_sha256']==sha and pr['protocol']==PROTOCOL and pr['source_run']==run.name and pr['public_sha256']==digest(run/'public/observations.jsonl') and pr['predictions_sha256']==digest(pred/'predictions.jsonl'),'prediction provenance')
    out=pred/'evaluation';a.req(not out.exists(),'refusing overwrite evaluation');a.req(run.resolve()==only_run(root,'holdout').resolve(),'unexpected holdout')
    audit,hashes=audited_capture(root,run,b,sha,'holdout');sm,h=audited_capture(root,only_run(root,'holdout_smoke'),b,sha,'holdout_smoke');a.req(not hashes&h,'smoke overlap')
    model,tabs=decode_bundle(b,m.load_ocr(root));data=public_rows(run/'public',720);truth={t['sample_id']:t for t in a.rows(run/'private/truth.jsonl')};records=[];dec=[];hist=defaultdict(list)
    with (pred/'predictions.jsonl').open(encoding='utf-8') as f:
        for j,(sid,paths) in enumerate(data):
            sample=Sample(paths,model);t=truth[sid];g=t['context']['index'];l=t['context']['layout'];mode=t['regime'];label=int(t['expected'])
            for rep,policy in CONFIGS:
                for ci in range(4):
                    row=json.loads(f.readline());res=sample.run(rep,policy,ci,tabs);a.req(row==dict(sample_id=sid,rep=rep,policy=policy,cost_id=ci,**res),'prediction replay mismatch')
                    records.append(dict(sample_id=sid,rep=rep,policy=policy,cost_id=ci,group=g,layout=l,layout_family='seen' if l<3 else 'novel',mode=mode,label=label,**res))
            state=[t['before'],t['before'],t['committed'] if mode=='clean' else t['before'],t['before'] if ho.persistent(mode,'inspect_bag') else t['committed'],t['before'] if ho.persistent(mode,'refresh_shop') else t['committed']];dec.extend(e.decoder_audit(dict(group=g,paths=paths,state=state),model,a.rgb))
            for rep,z in oracle_rows(sample,g,mode,label).items():hist[rep].append(z)
            if (j+1)%100==0:print(f'SF_FROZEN_AUDIT {j+1}/720',flush=True)
        a.req(not f.read().strip(),'extra predictions')
    rs=assess(records);rs['decoder']=e.decoder_summary(dec);rs['partitions'],rs['oracle']=oracle_summary(hist);a.req(len(rs['partitions'])==28 and len(rs['oracle'])==56,'oracle counts');a.req(len(records)==pr['rows']==132480 and [len(rs[k]) for k in ('metrics','context_metrics','regime_metrics','layout_metrics','layout_family_metrics','worst_mixture','paired_bootstrap')]==[184,2208,920,1104,368,368,128],'evaluation counts')
    out.mkdir(exist_ok=False)
    for name,rows in rs.items():e.write_csv(out/(name+'.csv'),rows)
    jwrite(out/'report.json',dict(protocol=PROTOCOL,freeze_sha256=sha,prediction_report_sha256=digest(pred/'prediction_report.json'),audit=audit,smoke_audit=sm,rows=len(records),spec=SPEC,**rs,file_sha256={p.name:digest(p) for p in out.iterdir()},note='Independent contexts and three novel layouts, same controlled fault and request-drop mechanism. Bootstrap resamples 12 contexts; degenerate intervals reported, not a population safety certificate. No tuning on holdout.'))
    (out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8');print(f'SF_FROZEN_EVAL: PASS rows={len(records)} metrics=184 contexts=2208 regimes=920 layouts=1104 bootstrap=128 partitions=28 oracles=56 path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['freeze','check','check-smoke','predict','evaluate']);p.add_argument('--research-root',type=Path,default=ROOT);p.add_argument('--public',type=Path);p.add_argument('--run',type=Path);p.add_argument('--pred',type=Path);args=p.parse_args();root=args.research_root
    if args.command=='freeze':freeze(root)
    elif args.command=='check':print('SF_FROZEN_CHECK: PASS '+get_freeze(root)[1])
    elif args.command=='check-smoke':smoke(root)
    elif args.command=='predict':a.req(args.public is not None,'--public required');predict(root,args.public)
    else:a.req(args.run is not None and args.pred is not None,'--run and --pred required');evaluate(root,args.pred,args.run)
