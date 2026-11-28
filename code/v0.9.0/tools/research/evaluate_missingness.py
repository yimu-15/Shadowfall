"""Read-only replay of accepted v0.6.4 decoded observations; no new image decoding."""
import argparse,csv,hashlib,json,sys,uuid
from collections import defaultdict,Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import missingness_policy as m

RUN='dev_fd73624616f44fc3a04aeaa4c93f3c54'
REPORT='6d1d3f16d41b7d684c7a6fa4c7d5609ff50f70151ca50fa14ac51b876377f27c'
COSTS=((.03,.08),(.08,.03),(.12,.12),(.25,.25))
MODES=('clean','transient','shop_persistent','bag_persistent','global_persistent')
OBJECTIVES=('uniform_active','robust50')
PROTOCOL='sf-p5-007c-missingness-replay-v1'
def req(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(root):
    req(sha(root/'report.json')==REPORT,'accepted report changed');r=json.loads((root/'report.json').read_text(encoding='utf-8'))
    for name,digest in r['file_sha256'].items():req(sha(root/name)==digest,'changed '+name)
    return r,[json.loads(line) for line in (root/'decisions.jsonl').read_text(encoding='utf-8').splitlines()],json.loads((root/'policy_tables.json').read_text(encoding='utf-8'))
def index(records,folds):
    req(len(records)==23040 and len(folds)==6,'record count');by={};meta={};obs={};tables={}
    for f in folds:
        g=f['group'];req(set(f['train_groups'])==set(range(6))-{g},'fold split')
        for t in f['tables']:
            k=(g,t['rep'],t['policy'],t['cost_id']);req(k not in tables,'duplicate table');tables[k]={s:{tuple(z['history']):z for z in v} for s,v in t['stages'].items()}
    req(len(tables)==384,'table count')
    for z in records:
        sid=z['sample_id'];k=(sid,z['rep'],z['policy'],z['cost_id']);req(k not in by,'duplicate prediction');by[k]=z
        v={k:z[k] for k in ('sample_id','group','layout','mode','label')};req(meta.setdefault(sid,v)==v,'sample metadata')
        if z['rep'] in ('fused','gold_receipt') and z['cost_id']==0 and z['policy'] in ('fixed_both','fixed_shop'):
            for tr in z['trace']:
                k=(sid,z['rep'],tr['stage']);h=tuple(tr['history']);req(obs.setdefault(k,h)==h,'inconsistent observed history')
    req(len(meta)==180 and len(obs)==180*2*4,'sample/observation count')
    req(Counter((z['group'],z['mode'],z['label']) for z in meta.values())==Counter({(g,f,y):3 for g in range(6) for f in MODES for y in (0,1)}),'factorial')
    for sid in meta:
        for s in ('initial','bag','shop','both'):
            h=obs[sid,'fused',s];req(m.coarse(s,h)==obs[sid,'gold_receipt',s],'projection mismatch')
        for rep in ('fused','gold_receipt'):
            h={s:obs[sid,rep,s] for s in ('initial','bag','shop','both')};req(h['bag'][:1]==h['shop'][:1]==h['initial'] and h['both'][:2]==h['bag'] and h['both'][-1]==h['shop'][-1],'history consistency')
    return by,meta,obs,tables

def replay(records,folds):
    by,meta,obs,tables=index(records,folds);out=[];refs=0
    for sid,z in sorted(meta.items()):
        for ci,cost in enumerate(COSTS):
            for p in OBJECTIVES:
                fine=tables[z['group'],'fused',p,ci];base=tables[z['group'],'gold_receipt',p,ci]
                for method in m.METHODS:
                    rep='gold_receipt' if method=='gold_receipt' else 'fused';reads=[]
                    def reveal(s):reads.append(s);return obs[sid,rep,s][-1]
                    res=m.execute(method,fine,base,reveal,cost)
                    req(reads==[tr['stage'] for tr in res['trace']],'reveal order')
                    if method in ('gold_receipt','fused'):
                        old=by[sid,rep,p,ci];req(all(res[k]==old[k] for k in ('action','queries','spent')) and [{k:t[k] for k in ('stage','history','action','known')} for t in res['trace']]==old['trace'],'baseline replay mismatch');refs+=1
                    else:
                        old=by[sid,'fused',p,ci];req(res['queries']==old['queries'] and (res['action']==old['action'] or old['action']==2),'nonterminal policy changed')
                    out.append(dict(**z,cost_id=ci,objective=p,method=method,**res))
    req(len(out)==7200 and refs==2880,'replay count');return out,refs

def summary(rows):
    n=len(rows);fp=sum(z['action']==1 and z['label']==0 for z in rows);fn=sum(z['action']==0 and z['label']==1 for z in rows);reject=sum(z['action']==2 for z in rows);q=sum(len(z['queries']) for z in rows);cost=(5*fp+fn+.2*reject+sum(z['spent'] for z in rows))/n
    return dict(samples=n,coverage=(n-reject)/n,correct_coverage=(n-reject-fp-fn)/n,fp=fp,fn=fn,rejected=reject,mean_queries=q/n,mean_total_cost=cost,mean_inclusive_cost=cost+COSTS[rows[0]['cost_id']][0])
def aggregate(rows,keys):
    d=defaultdict(list)
    for z in rows:d[tuple(z[k] for k in keys)].append(z)
    return [dict(zip(keys,k),**summary(v)) for k,v in sorted(d.items())]
def evaluate(records,folds):
    rows,refs=replay(records,folds);keys=('method','objective','cost_id');metrics=aggregate(rows,keys);groups=aggregate(rows,(*keys,'group'));regimes=aggregate(rows,(*keys,'mode'));lookup={tuple(z[k] for k in (*keys,'mode')):z for z in regimes};worst=[]
    for z in metrics:
        k=tuple(z[x] for x in keys);rr=[lookup[k+(f,)] for f in MODES];loss=[v['mean_total_cost'] for v in rr];cov=[v['coverage'] for v in rr];nom=(.8,.05,.05,.05,.05)
        worst.append(dict(zip(keys,k),worst_mixture_cost=.5*sum(w*v for w,v in zip(nom,loss))+.5*max(loss),minimum_mixture_coverage=.5*sum(w*v for w,v in zip(nom,cov))+.5*min(cov)))
    by={(z['sample_id'],z['objective'],z['cost_id'],z['method']):z for z in rows};changes=[]
    for z in rows:
        if z['method'] in ('gold_receipt','fused'):continue
        old=by[z['sample_id'],z['objective'],z['cost_id'],'fused'];t=z['trace'][-1]
        if t['reason']!='original':changes.append(dict(sample_id=z['sample_id'],group=z['group'],layout=z['layout'],mode=z['mode'],label=z['label'],objective=z['objective'],cost_id=z['cost_id'],method=z['method'],original_action=old['action'],action=z['action'],**{k:t[k] for k in ('reason','candidate','conditional_groups','guard_risk')}))
    req((len(metrics),len(groups),len(regimes),len(worst))==(40,240,200,40),'aggregate count')
    return rows,refs,dict(metrics=metrics,fold_metrics=groups,regime_metrics=regimes,worst_mixture=worst,backoff_events=changes)
def write_csv(path,rows):
    with path.open('x',encoding='utf-8',newline='') as f:
        if rows:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main(root,dest):
    report,records,folds=load(root);rows,refs,results=evaluate(records,folds);out=dest/('replay_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    for k,v in results.items():write_csv(out/(k+'.csv'),v)
    with (out/'decisions.jsonl').open('x',encoding='utf-8') as f:
        for z in rows:f.write(json.dumps(z,allow_nan=False)+'\n')
    r=dict(protocol=PROTOCOL,source_report_sha256=REPORT,source_files=report['file_sha256'],source_sha256={p.name:sha(p) for p in (Path(__file__),Path(m.__file__))},rows=len(rows),reference_rows=refs,gamma=m.GAMMA,min_conditional_groups=m.MIN_CONDITIONAL_GROUPS,**results,file_sha256={p.name:sha(p) for p in out.iterdir()},note='Post-hoc replay of development OOF decoded tokens; no new image decoding or independent test. Terminal override only. Empirical missingness sensitivity, not population guarantee. No heldout labels passed into choose/execute; evaluator has labels.')
    (out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8');print(f'SF_MISSING_EVAL: PASS rows={len(rows)} reference={refs} metrics=40 folds=240 regimes=200 worst=40 path={out}')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Path('data/research/relational_runs')/RUN);p.add_argument('--out',type=Path,default=Path('data/research/missingness_runs'));args=p.parse_args();main(args.source,args.out)
