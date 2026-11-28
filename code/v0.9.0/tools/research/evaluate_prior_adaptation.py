"""Fold-local prior-weighted policy fitting on accepted semantic development data.
No new capture; no historical independent test access. RGB oracle is hindsight only.
"""
import argparse,csv,gzip,json,uuid
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import evaluate_constraints as e
import replay_prior as p
from evaluate_constraints import m,a,r

PROTOCOL='sf-p5-008f-b-prior-adaptation-v1'
REPS=(*m.REPS,'raw_action_fields')
POLICIES=('static','active','fixed_bag','active_gate')
COLS=('n','tp','tn','fp','fn','reject','bag','shop','prebag')
REPLAY_RUN='replay_107b974e7efc4a9d8d6079893dd5e444'
REPLAY_SHA='1b3b7c1747d494e054e1b73f03c9e1e328b0e30efd35002cece0fdc93c7f2b13'
SOURCES={'evaluate_constraints.py':'1b7372419bd314b9464e80fb89b2a8aed40b008950d4f6c4b003d6daafa5415a','constraint_policy.py':'7d3c37d208c972c9941e1bcd9124136cbe54fcddc2987687234feb95f29f7b18','action_conditioned_policy.py':'c4d2aa3615997f672a169e718b6cfd613d43a5fe0212c17cd32a678c0385152b','relational_policy.py':'1bf89a92ecfe432ee7435e8c90ed3fc6de53f68456feac10e6d7196002d67963','robust_policy.py':'b9a72193ec4b71d9c61c0c30384aaa67946d889c134172d54421e076824a052e','validate_semantic_action.py':'6b92cf09505299e6f3c37cc4bbf6bc008bb607605f7c456bc88e997ec1132d34','replay_prior.py':'d8ca482d6d8f2656707baf50b1ca3736ecb1346f023735363b77016b3d13abbb'}

def raw_fields(request,x,pre,post):
    # Exactly the source fields required by the constraint function, before the semantic tests.
    # No absolute gold, sample/context identity, fault/arm or hidden-state labels.
    k=request['type'];g=m.diff(x['gold_before'],x['gold_after']);q=m.diff(m.count_potions(pre),m.count_potions(post))
    if k in ('buy','sell'):return [k,g,q]
    if k=='use_potion':return [k,g,x['hp_before'],x['hp_after'],q]
    slot=request['payload']['slot'];return [k,g,pre.get(f'row{slot}'),None if post is None else post.get(f'row{slot}'),pre.get('weapon'),pre.get('armor'),None if post is None else post.get('weapon'),None if post is None else post.get('armor')]

def encode(z,t):
    pre,post=(t.decode(z['bag_keys'][i]) for i in (1,3));feat={}
    for i in (2,3,4):
        after=post if i==3 else None
        feat[i]=m.tokens(z['request'],z['base'][i],pre,after)
        feat[i]['raw_action_fields']=raw_fields(z['request'],z['base'][i],pre,after)
    return {rep:{s:tuple(h) for s,h in m.histories(feat,rep).items()} for rep in REPS}

def stratum(z):return 5*p.MODES.index(z['mode'])+p.ARMS.index(z['arm'])

def fit(rows,cost,vs,active=True,min_groups=3):
    """Rectangular closure for multiple prior vertices; ordinary weighted DP for one."""
    den=np.bincount([j for j,g,h in rows],minlength=25);p.req(np.all(den>0),'training strata absent')
    weight=vs/den[None,:];b={s:defaultdict(list) for s in p.STAGES}
    for j,g,h in rows:
        for s in p.STAGES:b[s][h[s]].append((j,g,h))
    tab={}
    for s in ('both','shop','bag','initial'):
        tab[s]={}
        for h,rr in b[s].items():
            js=np.array([j for j,g,x in rr]);w=weight[:,js];w=w[w.sum(axis=1)>0];w=w/w.sum(axis=1,keepdims=True);ng=len({g for j,g,x in rr});y=(js%5==0).astype(float);opts={'reject':.2}
            if ng>=min_groups and len(w):
                opts.update(failure=float(max(w@y)),success=float(max(w@(5*(1-y)))))
                for q,child,c in [('bag','bag',cost[0]),('shop','both' if s=='bag' else 'shop',cost[1])]:
                    if not active or q not in p.ACT[s]:continue
                    opts[q]=float(c+max(w@np.array([tab[child][x[child]]['value'] for j,g,x in rr])))
            act=min(opts,key=lambda k:(round(opts[k],12),r.ACTIONS.index(k)))
            tab[s][h]=dict(action=act,value=opts[act],options=opts,groups=ng,samples=len(rr))
    return tab

def execute(h,tab,policy,gate='active'):
    if policy=='active_gate' and gate!='active':return r.STOP[gate],0,0,0
    stage='initial';nb=ns=0
    while True:
        act='bag' if policy=='fixed_bag' and stage=='initial' else tab[stage].get(h[stage],{'action':'reject'})['action']
        if act in r.STOP:return r.STOP[act],nb,ns,1
        p.req(act in p.ACT[stage] and act in ('bag','shop'),'invalid query')
        if act=='bag':nb+=1;stage='bag'
        else:ns+=1;stage='both' if stage=='bag' else 'shop'

def stat(j,out):
    act,nb,ns,pre=out;y=j%5==0
    return np.array([1,int(y and act==1),int(not y and act==0),int(not y and act==1),int(y and act==0),int(act==2),nb,ns,pre],dtype=np.int64)

def summarize(c,cost,vs):
    p.req(np.all(c[:,0]>0),'evaluation strata absent');q=c/c[:,0,None];cb,cs=cost
    ls=5*q[:,3]+q[:,4]+.2*q[:,5]+cb*q[:,6]+cs*q[:,7];inc=ls+cb*q[:,8];pi=vs[:,::5].sum(axis=1)
    return dict(risk=float(max(vs@ls)),risk_plus_prebag=float(max(vs@inc)),constant_failure_risk=float(max(pi)),constant_reject_risk=.2,min_coverage=float(min(vs@(1-q[:,5]))),min_correct_coverage=float(min(vs@(q[:,1]+q[:,2]))),min_success_recall=float(min((vs@q[:,1])/pi)),max_fpr=float(max((vs@q[:,3])/(1-pi))),max_queries=float(max(vs@(q[:,6]+q[:,7]))),max_prebag_rate=float(max(vs@q[:,8])),samples=int(c[:,0].sum()),tp=int(c[:,1].sum()),tn=int(c[:,2].sum()),fp=int(c[:,3].sum()),fn=int(c[:,4].sum()),rejected=int(c[:,5].sum()),bag_queries=int(c[:,6].sum()),shop_queries=int(c[:,7].sum()),prebag_reads=int(c[:,8].sum()))

def gate_fit(rows,tab,cost,vs):
    c=np.zeros((25,9),dtype=np.int64)
    for j,g,h in rows:c[j]+=stat(j,execute(h,tab,'active'))
    risk=summarize(c,cost,vs)['risk_plus_prebag'];pi=vs[:,::5].sum(axis=1)
    opts={'reject':.2,'failure':float(max(pi)),'success':float(5*(1-min(pi))),'active':risk}
    gate=min(opts,key=lambda k:(round(opts[k],12),('reject','failure','success','active').index(k)))
    return gate,opts

def serialized(tab):return {s:[dict(history=list(h),**v) for h,v in sorted(t.items())] for s,t in tab.items()}

def check_projection(rows,fine,coarse):
    # All histories within fold must map deterministically, including unseen rows.
    mapping={}
    for rec in rows:
        for s in p.STAGES:
            h=rec[fine][s];c=rec[coarse][s];p.req(mapping.setdefault((s,h),c)==c,'non-deterministic projection '+fine+' '+coarse)

def grid(data,reference=None,rgb=None,specs=None,cost_ids=range(4),emit=lambda _:None,emit_features=lambda _:None,emit_table=lambda _:None,progress=True):
    specs=p.specs() if specs is None else specs
    buckets=defaultdict(lambda:np.zeros((25,9),dtype=np.int64));gates=[];orows=defaultdict(list);seen=Counter();n=0
    for proto,fold,train,test in e.folds(data):
        p.req(not {z['sid'] for z in train}&{z['sid'] for z in test},'fold overlap')
        t=m.Templates.fit(train); tr=[(z,encode(z,t)) for z in train];te=[(z,encode(z,t)) for z in test]
        all_h=[h for z,h in tr+te];check_projection(all_h,'raw_action_fields','constraint_vector');check_projection(all_h,'constraint_vector','conjunctive')
        for z,h in te:
            seen[proto,z['sid']]+=1
            if reference is not None:
                for rep in m.REPS:p.req(h[rep]==reference[proto,rep,z['sid']],'v0.7.0 token replay mismatch')
            if rgb is not None:h['rgb_request']=rgb[z['sid']]
            for rep,hh in h.items():orows[proto,rep].append((fold,stratum(z),hh))
        if rgb is not None:
            for rep in REPS:check_projection([h for z,h in te],'rgb_request',rep)
        for split,recs in [('train',tr),('test',te)]:
            for z,h in recs:emit_features(dict(protocol=proto,fold=fold,split=split,sample_id=z['sid'],group=z['group'],kind=z['kind'],mode=z['mode'],arm=z['arm'],history=h))
        for rep in REPS:
            rr=[(stratum(z),z['group'],h[rep]) for z,h in tr]
            for prior,vs in specs.items():
                for ci in cost_ids:
                    cost=p.COSTS[ci];ta=fit(rr,cost,vs);ts=fit(rr,cost,vs,False);gate,opts=gate_fit(rr,ta,cost,vs)
                    k0=(proto,rep,prior,ci);gates.append(dict(protocol=proto,fold=fold,rep=rep,prior=prior,cost_id=ci,gate=gate,**{'train_'+k:v for k,v in opts.items()}))
                    emit_table(dict(protocol=proto,fold=fold,rep=rep,prior=prior,cost_id=ci,gate=gate,train_gate_options=opts,active=serialized(ta),static=serialized(ts)))
                    # Execute only from the visited history prefix.
                    for z,h in te:
                        hh=h[rep];j=stratum(z);g=z['group']
                        outs=(execute(hh,ts,'static'),execute(hh,ta,'active'),execute(hh,ts,'fixed_bag'),execute(hh,ta,'active_gate',gate))
                        for pol,out in zip(POLICIES,outs):
                            k=(*k0,pol);s=stat(j,out);buckets[k+('all',) ][j]+=s;buckets[k+(str(g),)][j]+=s
                            emit((proto,fold,z['sid'],rep,prior,ci,pol,*out));n+=1
        if progress:print(f'SF_PRIOR_FIT {proto} {fold} train={len(tr)} test={len(te)}',flush=True)
    p.req(len(seen)==3*len(data) and set(seen.values())=={1},'OOF coverage')
    metrics=[];contexts=[];strata=[]
    for (proto,rep,prior,ci,pol,g),c in sorted(buckets.items()):
        row=dict(protocol=proto,rep=rep,prior=prior,cost_id=ci,policy=pol);met=summarize(c,p.COSTS[ci],specs[prior])
        if g=='all':
            metrics.append(dict(**row,**met));strata.extend(dict(**row,mode=p.MODES[j//5],arm=p.ARMS[j%5],**dict(zip(COLS,map(int,cc)))) for j,cc in enumerate(c))
        else:contexts.append(dict(**row,group=int(g),**met))
    return n,metrics,contexts,strata,gates,orows

def oracle_rows(orows,specs,cost_ids):
    out=[];parts=[]
    for (proto,rep),rr in sorted(orows.items()):
        parts.extend(dict(protocol=proto,rep=rep,**x) for x in p.partition(rr))
        for ci in cost_ids:
            prob=p.build(rr,p.COSTS[ci])
            for prior,vs in specs.items():
                x=p.oracle(prob,vs)
                if len(vs)==1:p.req(abs(x['risk']-p.known_dp(rr,p.COSTS[ci],vs[0]))<1e-8,'LP DP mismatch')
                out.append(dict(protocol=proto,rep=rep,cost_id=ci,prior=prior,**x))
        print('SF_PRIOR_RGB_ORACLE',proto,rep,flush=True)
    idx={(x['protocol'],x['rep'],x['cost_id'],x['prior']):x['risk'] for x in out}
    for (proto,rep,ci,prior),risk in idx.items():
        if (proto,'rgb_request',ci,prior) in idx:p.req(idx[proto,'rgb_request',ci,prior]<=risk+1e-7,'RGB coarsening bound')
        if rep=='conjunctive':p.req(idx[proto,'constraint_vector',ci,prior]<=risk+1e-7,'vector coarsening bound')
        if rep=='constraint_vector':p.req(idx[proto,'raw_action_fields',ci,prior]<=risk+1e-7,'raw coarsening bound')
    return out,parts

def write_csv(path,rows):
    with path.open('x',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main(root):
    refs=root/'prior_replay_runs'/REPLAY_RUN;rp=refs/'report.json';p.req(p.sha(rp)==REPLAY_SHA,'accepted v0.7.1A report mismatch');report=json.loads(rp.read_bytes())
    p.req((refs/'COMPLETE').read_text().strip()==p.PROTOCOL,'prior replay marker')
    for name,sha in report['file_sha256'].items():p.req(p.sha(refs/name)==sha,'prior replay file changed')
    for mod in (e,m,e.old,e.rel,r,e.v,p):p.req(p.sha(Path(mod.__file__))==SOURCES[Path(mod.__file__).name],'accepted source changed '+Path(mod.__file__).name)
    _,ref,_=p.load(root/'constraint_runs'/p.REF);data,audit=e.load(root)
    rgb={};requests={z['sid']:z['request'] for z in data}
    # hashes from private manifest are ONLY used in hindsight oracle; e.load revalidated every RGB hash.
    # Public request is included to match the information provided to all action-aware policies.
    for z in a.rows(root/e.DEV/'private/truth.jsonl'):
        req=requests[z['sample_id']];pre,post=z['capture'];key=json.dumps([req,pre['rgb_sha256'],z['pre_bag']['rgb_sha256'],post['rgb_sha256']],sort_keys=True,separators=(',',':'));b=z['queries']['inspect_bag']['frame']['rgb_sha256'];s=z['queries']['refresh_shop']['frame']['rgb_sha256'];rgb[z['sample_id']]=dict(initial=(key,),bag=(key,b),shop=(key,s),both=(key,b,s))
    p.req(len(rgb)==len(data),'RGB oracle coverage')
    out=root/'prior_adaptation_runs'/('dev_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    with gzip.open(out/'decisions.csv.gz','xt',encoding='utf-8',newline='') as f,gzip.open(out/'fold_histories.jsonl.gz','xt',encoding='utf-8') as h,gzip.open(out/'policy_tables.jsonl.gz','xt',encoding='utf-8') as t:
        w=csv.writer(f);w.writerow(('protocol','fold','sample_id','rep','prior','cost_id','policy','action','bag_queries','shop_queries','prebag_reads'))
        n,metrics,contexts,strata,gates,orows=grid(data,ref,rgb,emit=w.writerow,emit_features=lambda x:h.write(json.dumps(x,separators=(',',':'),allow_nan=False)+'\n'),emit_table=lambda x:t.write(json.dumps(x,separators=(',',':'),allow_nan=False)+'\n'))
    p.req(n==2304000 and len(metrics)==1920 and len(contexts)==11520 and len(strata)==48000 and len(gates)==5440,'grid counts')
    # Refit p=.2 uniform must reproduce accepted legacy active/static/fixed_bag risk & counts.
    old=json.loads((root/'constraint_runs'/p.REF/'report.json').read_bytes());oldidx={(x['protocol'],x['rep'],x['policy'],x['cost_id']):x for x in old['metrics']}
    checks=0
    for x in metrics:
        if x['rep'] not in m.REPS or x['prior']!='uniform_p0.2' or x['policy']=='active_gate':continue
        y=oldidx[x['protocol'],x['rep'],{'static':'uniform_static','active':'uniform_active','fixed_bag':'fixed_bag'}[x['policy']],x['cost_id']]
        p.req(abs(x['risk']-y['mean_total_cost'])<1e-9 and all(x[k]==y[k] for k in ('tp','tn','fp','fn','rejected','bag_queries','shop_queries')),'original policy refit mismatch');checks+=1
    p.req(checks==144,'legacy check count')
    oracle,part=oracle_rows(orows,p.specs(),range(4));p.req(len(oracle)==576 and len(part)==72,'oracle count')
    # Hindsight LP bound (base acquisition excluded) is no greater than actual learned risk.
    oi={(x['protocol'],x['rep'],x['cost_id'],x['prior']):x['risk'] for x in oracle}
    for x in metrics:p.req(oi[x['protocol'],x['rep'],x['cost_id'],x['prior']]<=x['risk']+1e-7,'oracle exceeds learned risk')
    # Recheck old hindsight risks (not potentially nonunique LP policy statistics).
    previous={(x['protocol'],x['rep'],int(x['cost_id']),x['prior']):float(x['risk']) for x in csv.DictReader((refs/'oracle.csv').open(encoding='utf-8',newline=''))}
    p.req(len(previous)==384 and all(abs(oi[k]-risk)<1e-8 for k,risk in previous.items()),'v0.7.1A oracle mismatch')
    # Same learned predictions, balanced per-arm evaluation; no refit on these subsets.
    combined=defaultdict(lambda:np.zeros((25,9),dtype=np.int64))
    for z in strata:
        key=tuple(z[k] for k in ('protocol','rep','prior','cost_id','policy'));j=5*p.MODES.index(z['mode'])+p.ARMS.index(z['arm']);combined[key][j]=[z[k] for k in COLS]
    contrasts=[]
    for key,c in combined.items():
        for i,arm in enumerate(p.ARMS[1:],1):
            vs=np.zeros((1,25));vs[0,::5]=.1;vs[0,i::5]=.1
            x=summarize(c,p.COSTS[key[3]],vs)
            contrasts.append(dict(zip(('protocol','rep','prior','cost_id','policy'),key),contrast=arm,**{k:x[k] for k in ('risk','risk_plus_prebag','min_coverage','min_correct_coverage','min_success_recall','max_fpr','max_queries','max_prebag_rate')},samples=int(c[::5,0].sum()+c[i::5,0].sum())))
    p.req(len(contrasts)==7680,'balanced contrast count')
    outputs=dict(metrics=metrics,context_metrics=contexts,stratum_metrics=strata,gate_choices=gates,oracle=oracle,partitions=part,balanced_contrasts=contrasts)
    for name,rows in outputs.items():write_csv(out/(name+'.csv'),rows)
    meta=dict(protocol=PROTOCOL,reference_sha256=p.SHA,prior_replay_sha256=REPLAY_SHA,audit_sha256=e.AUDIT,rows=n,folds=34,legacy_checks=checks,prior_oracle_checks=384,counts={k:len(v) for k,v in outputs.items()},source_sha256={**SOURCES,Path(__file__).name:p.sha(Path(__file__))},file_sha256={x.name:p.sha(x) for x in out.iterdir()},prior_vertices={k:v.tolist() for k,v in p.specs().items()},historical_test_accessed=False,note='Development only. Train-fold templates and prior-weighted DP; multi-vertex rectangular conservative DP, not exact global minimax. Gate trained only on training folds; standardized prebag acquisition charged to every nonconstant policy, not measured latency. Raw action fields use same constraint inputs without semantic normalization, exact empirical frequency table; unseen action type unsupported. Hindsight fold-conditional RGB+public request and token randomized LP, no deployable RGB policy. Offline logical query isolation. No new data or independent test access.')
    (out/'report.json').write_text(json.dumps(meta,indent=2,allow_nan=False)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8');print(f'SF_PRIOR_ADAPT: PASS rows={n} folds=34 legacy={checks} counts={meta["counts"]} path={out}')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--research-root',type=Path,default=Path('data/research'));main(ap.parse_args().research_root)
