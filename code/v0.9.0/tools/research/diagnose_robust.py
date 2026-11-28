"""Evaluator-only diagnostic. Reads v0.5.9 labels, never a deployment predictor.
All oracles are empirical, fixed query tree: stop, shop, bag then optional shop.
"""
from __future__ import annotations
import argparse,json,sys,uuid
from pathlib import Path
from collections import defaultdict
import numpy as np
import scipy
from scipy.optimize import linprog,milp,Bounds,LinearConstraint
from scipy.sparse import coo_matrix,csr_matrix
import evaluate_bidirectional as ev
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import active_policy as a
import robust_policy as r
import bidirectional_policy as b

PROTOCOL='sf-p5-006b-diagnostic-v1'
REF='reg_c7a741429ef64b2da407b4324d585e10'
REPORT='dec2f841e5d3cb0f4c36f1f6f3eb1efd2ef4ce6526cae5fe33a3cab58b48588c'
TABLES='cd858a61d341328dabeb96110ad3db0308066db252c91bdb4f07fa5580990b7f'
TRAIN='64d5916685a185d0086d5899337588ff6caa8a03bab48217f0979d322d793ee0'
UNIFORM=(.2,)*5
SETS=(('uniform',UNIFORM,0.),('nominal',r.NOMINAL,0.),('rho25',r.NOMINAL,.25),('rho50',r.NOMINAL,.5),('rho100',r.NOMINAL,1.))
STAGES=('initial','bag','shop','both')
PARENT={'bag':('initial','bag'),'shop':('initial','shop'),'both':('bag','shop')}
ACTIONS={'initial':('reject','failure','success','bag','shop'),'bag':('reject','failure','success','shop'),'shop':('reject','failure','success'),'both':('reject','failure','success')}

def key(row,s):return tuple(row['history'][s])
def rgb_history(h):return {'initial':list(h[:2]),'bag':list(h[:3]),'shop':[h[0],h[1],h[3]],'both':list(h)}
def buckets(rows):
    d={s:defaultdict(list) for s in STAGES}
    for row in rows:
        for s in STAGES:d[s][key(row,s)].append(row)
    return d

def partition_stats(rows):
    out=[]
    for s,groups in buckets(rows).items():
        n=len(rows);amb=0;err=0;cost=0.
        for g in groups.values():
            pos=sum(z['label'] for z in g);neg=len(g)-pos
            amb+=len(g) if pos and neg else 0;err+=min(pos,neg);cost+=min(pos,5*neg,.2*len(g))
        out.append(dict(stage=s,samples=n,groups=len(groups),ambiguous=amb,forced_error=err/n,zero_error_coverage=1-amb/n,terminal_cost=cost/n))
    return out

def check_coarsening(raw,sym):
    a.req(len(raw)==len(sym),'representation count');maps={s:{} for s in STAGES}
    for x,y in zip(raw,sym):
        a.req(all(x[k]==y[k] for k in ('label','scenario','group')),'representation join')
        for s in STAGES:
            k,z=key(x,s),key(y,s);a.req(maps[s].setdefault(k,z)==z,'same RGB different symbol')

def global_solve(rows,cost,prior,rho,min_groups=1,deterministic=False,min_coverage=0.):
    """Sequence-form realization plan. Each x[h,a] is probability of reaching h
    along its query-action path (conditional on observations) AND choosing a.
    Children copy parent query mass; observation probabilities enter cost only.
    For a fixed latent prior, loss is linear. Vertices give exact worst mixture.
    Binary x yields deterministic tree policies; continuous x allows randomization.
    """
    d=buckets(rows);nodes=[(s,k) for s in STAGES for k in sorted(d[s])];idx={};upper=[]
    for s,k in nodes:
        support=len({z['group'] for z in d[s][k]})>=min_groups
        for act in ACTIONS[s]:idx[s,k,act]=len(upper);upper.append(float(support or act=='reject'))
    m=len(upper);risk=np.zeros((5,m));cov=np.zeros((5,m));queries=np.zeros((5,m));ri=[];ci=[];vv=[];rhs=[]
    counts=np.array([sum(z['scenario']==sc for z in rows) for sc in b.SCENARIOS]);a.req(np.all(counts>0),'missing scenario')
    for j,(s,k) in enumerate(nodes):
        rs=d[s][k];n=np.array([sum(z['scenario']==sc for z in rs) for sc in b.SCENARIOS])/counts
        pos=np.array([sum(z['scenario']==sc and z['label']==1 for z in rs) for sc in b.SCENARIOS])/counts
        for act in ACTIONS[s]:
            col=idx[s,k,act];ri.append(j);ci.append(col);vv.append(1.)
            risk[:,col]={'reject':a.REJECT*n,'failure':a.FN*pos,'success':a.FP*(n-pos),'bag':cost[0]*n,'shop':cost[1]*n}[act]
            if act in ('failure','success'):cov[:,col]=n
            if act in ('bag','shop'):queries[:,col]=n
        if s=='initial':rhs.append(1.)
        else:
            ps,pa=PARENT[s];parents={key(z,ps) for z in rs};a.req(len(parents)==1,'history does not identify parent')
            ri.append(j);ci.append(idx[ps,next(iter(parents)),pa]);vv.append(-1.);rhs.append(0.)
    eq=coo_matrix((vv,(ri,ci)),shape=(len(nodes),m+1)).tocsr();vs=r.vertices(prior,rho)
    ub=np.column_stack((vs@risk,-np.ones(len(vs))));br=np.zeros(len(vs))
    if min_coverage>0:
        ub=np.vstack((ub,np.r_[-np.asarray(UNIFORM)@cov,0.]));br=np.r_[br,-min_coverage]
    obj=np.r_[np.zeros(m),1.];hi=np.r_[upper,np.inf]
    if deterministic:
        res=milp(obj,integrality=np.r_[np.ones(m),0],bounds=Bounds(np.zeros(m+1),hi),constraints=[LinearConstraint(eq,rhs,rhs),LinearConstraint(csr_matrix(ub),-np.inf,br)],options={'mip_rel_gap':1e-9})
    else:res=linprog(obj,A_ub=csr_matrix(ub),b_ub=br,A_eq=eq,b_eq=rhs,bounds=list(zip(np.zeros(m+1),hi)),method='highs')
    if res.status==2:return dict(feasible=False,status=int(res.status))
    a.req(res.success,'solver failed: '+str(res.message));x=res.x[:m];costs=risk@x;coverage=cov@x;qs=queries@x;worst=float(max(vs@costs))
    a.req(np.max(np.abs(eq@res.x-rhs))<1e-7 and np.max(ub@res.x-br)<1e-7 and np.min(x)>=-1e-7 and np.max(x-np.array(upper))<1e-7 and abs(worst-res.fun)<1e-7,'solver residual/objective')
    if deterministic:a.req(np.max(np.abs(x-np.round(x)))<1e-7,'noninteger solution')
    return dict(feasible=True,worst=worst,equal_cost=float(np.mean(costs)),equal_coverage=float(np.mean(coverage)),equal_queries=float(np.mean(qs)),scenario_costs=costs.tolist(),scenario_coverage=coverage.tolist(),nodes=len(nodes),variables=m,solver_status=int(res.status),mip_gap=float(getattr(res,'mip_gap',0.) or 0.))

def rectangular(rows,cost,prior,rho,min_groups):
    tab=r.solve(rows,cost,prior,rho,True,min_groups);per=defaultdict(list)
    for z in rows:
        s='initial';spent=0.;n=0
        while True:
            act=tab[s][key(z,s)]['action']
            if act in r.STOP:break
            spent+=cost[0 if act=='bag' else 1];n+=1;s='bag' if act=='bag' else 'both' if s=='bag' else 'shop'
        loss=spent+({'reject':a.REJECT,'failure':a.FN*z['label'],'success':a.FP*(1-z['label'])}[act]);per[z['scenario']].append((loss,act!='reject',n))
    x=np.array([np.mean(per[sc],axis=0) for sc in b.SCENARIOS]);vs=r.vertices(prior,rho)
    return dict(worst=float(max(vs@x[:,0])),equal_cost=float(x[:,0].mean()),equal_coverage=float(x[:,1].mean()),equal_queries=float(x[:,2].mean()),scenario_costs=x[:,0].tolist())

def diagnose(train,sym,raw):
    check_coarsening(raw,sym);part=[];sol=[];front=[]
    for name,rows,mg in [('train_symbol',train,3),('regression_symbol',sym,1),('regression_rgb',raw,1)]:
        part.extend(dict(dataset=name,**z) for z in partition_stats(rows))
        for ci,cost in enumerate(a.COSTS):
            for label,prior,rho in SETS:
                lp=global_solve(rows,cost,prior,rho,mg);a.req(lp['feasible'],'unconstrained infeasible')
                sol.append(dict(dataset=name,cost_id=ci,uncertainty=label,solver='global_randomized_lp',**lp))
                # RGB deterministic nominal/equal oracle follows from DP; no large RGB MILP.
                if name!='regression_rgb':
                    dm=global_solve(rows,cost,prior,rho,mg,True);rr=rectangular(rows,cost,prior,rho,mg)
                    a.req(dm['feasible'] and lp['worst']<=dm['worst']+1e-7 and dm['worst']<=rr['worst']+1e-7,'global/rectangular ordering')
                    if rho==0:a.req(abs(dm['worst']-rr['worst'])<1e-7,'known-prior DP mismatch')
                    sol.extend([dict(dataset=name,cost_id=ci,uncertainty=label,solver='global_deterministic_milp',**dm),dict(dataset=name,cost_id=ci,uncertainty=label,solver='rectangular_dp_evaluated',feasible=True,**rr)])
                print(f'SF_DIAG_SOLVE {name} C{ci} {label}',flush=True)
        if name!='train_symbol':
            for label,prior,rho in (SETS[0],SETS[3]):
                for cov in (0.,.1,.2,.4,.6,.8,1.):
                    z=global_solve(rows,a.COSTS[0],prior,rho,mg,min_coverage=cov)
                    front.append(dict(dataset=name,uncertainty=label,target_equal_coverage=cov,**z))
    index={(z['dataset'],z['cost_id'],z['uncertainty'],z['solver']):z['worst'] for z in sol};gaps=[]
    for ci in range(4):
        for label,_,_ in SETS:
            o=index['regression_rgb',ci,label,'global_randomized_lp'];s=index['regression_symbol',ci,label,'global_randomized_lp'];d=index['regression_symbol',ci,label,'global_deterministic_milp'];q=index['regression_symbol',ci,label,'rectangular_dp_evaluated'];a.req(o<=s+1e-7,'representation ordering')
            gaps.append(dict(cost_id=ci,uncertainty=label,rgb=o,symbol=s,compression_gap=s-o,randomization_gap=d-s,rectangular_gap=q-d))
    return dict(partitions=part,solutions=sol,frontier=front,gaps=gaps)

def main(root):
    base=root/'robust_runs'/REF;trainfile=root/'robust_training_v060.json';reportfile=base/'prediction_report.json';tablesfile=base/'policy_tables.json'
    for p,h in [(trainfile,TRAIN),(reportfile,REPORT),(tablesfile,TABLES)]:a.req(a.sha(p.read_bytes())==h,'accepted artifact changed: '+str(p))
    report=json.loads(reportfile.read_bytes());payload=json.loads(trainfile.read_bytes());train=payload['rows'];r.validate_train(train)
    a.req(report['provenance']['predictor_sha256']==a.sha(Path(r.__file__).read_bytes()),'robust source changed')
    a.req(report['prediction_sha256']==a.sha((base/'predictions.jsonl').read_bytes()) and (base/'evaluation/COMPLETE').read_text().strip()==r.PROTOCOL,'old prediction changed/incomplete')
    frozen=json.loads(tablesfile.read_bytes());fresh=r.serialize(r.freeze_tables(train));a.req(len(frozen)==len(fresh)==28,'table count')
    for x,y in zip(frozen,fresh):
        a.req((x['policy'],x['cost_id'])==(y['policy'],y['cost_id']),'table order')
        for stage in STAGES:
            a.req(len(x['stages'][stage])==len(y['stages'][stage]),'table size')
            for u,v in zip(x['stages'][stage],y['stages'][stage]):
                a.req(all(u[k]==v[k] for k in ('history','action','groups','samples')) and set(u['options'])==set(v['options']),'table identity')
                a.req(np.allclose(u['posterior_interval'],v['posterior_interval'],atol=1e-10,rtol=0) and abs(u['value']-v['value'])<1e-10 and all(abs(u['options'][k]-v['options'][k])<1e-10 for k in u['options']),'table numeric mismatch')
    models,_,_,_,train_hashes=b.freeze(root);stress=root/r.STRESS;data,manifest=b.public_rows(stress,b.STRESS_SCHEMA,1200);a.req(manifest==report['provenance']['stress_manifest_sha256'],'stress manifest changed')
    # Diagnostic only: label access explicitly allowed here, never used for deployment.
    meta=json.loads((stress/'private/meta.json').read_bytes());ar,truth,dig,_=ev.verify_data(root,stress,meta);a.req(dig==report['endpoint_sha256'],'endpoint mismatch')
    sym=[];raw=[]
    for j,(sid,paths) in enumerate(data):
        t=truth[sid];common={k:t[k] for k in ('label','scenario','group')};images=[a.rgb(p) for p in paths];hashes=[a.sha(z.tobytes()) for z in images];a.req(hashes==t['rgb_sha256'] and not set(hashes)&train_hashes,'RGB audit')
        sym.append(dict(**common,history=r.histories(tuple(range(4)),models['receipt'],lambda i:images[i])));raw.append(dict(**common,history=rgb_history(hashes)))
        if (j+1)%100==0:print(f'SF_DIAG_FEATURES {j+1}/1200',flush=True)
    result=diagnose(train,sym,raw)
    # Reproduce previous full RGB equal-mixture active bound before accepting results.
    prev=json.loads((base/'evaluation/report.json').read_bytes())['reference_oracle_bounds']['pooled_hidden_scenario']['adaptive_cost_bounds']
    for z in result['gaps']:
        if z['uncertainty']=='uniform':a.req(abs(z['rgb']-prev[z['cost_id']])<1e-8,'prior RGB oracle mismatch')
    out=root/'robust_diagnostics'/('diag_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    for k,rs in result.items():
        # flatten optional fields safely; JSON remains authoritative.
        import csv
        fields=list(dict.fromkeys(f for z in rs for f in z))
        with (out/(k+'.csv')).open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rs)
    (out/'report.json').write_text(json.dumps(dict(protocol=PROTOCOL,training_rows=len(train),regression_rows=len(sym),reproduced_tables=28,scipy=scipy.__version__,regression_labels_accessed=True,historical_test_accessed=False,source_audit=ar,reference_prediction_report_sha256=REPORT,reference_tables_sha256=TABLES,training_sha256=TRAIN,note='Post-hoc empirical oracles; no deployable policy, no independent test. Fixed bag-first or shop-only tree. Coverage constraint uses equal scenario weights; robust objective uses stated prior vertices.',**result),indent=2,allow_nan=False)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8')
    print(f'SF_ROBUST_DIAG: PASS partitions={len(result["partitions"])} solutions={len(result["solutions"])} frontier={len(result["frontier"])} gaps={len(result["gaps"])} tables=28 path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));main(p.parse_args().research_root)
