"""Immutable development replay; fold-conditional hindsight LP, no fitting or RGB access."""
import argparse,csv,hashlib,json,uuid
from collections import defaultdict
from pathlib import Path
import numpy as np
import scipy
from scipy.optimize import linprog
from scipy.sparse import coo_matrix,csr_matrix
PROTOCOL='sf-p5-008f-a-prior-replay-v1'
REF='dev_87d24def8bb841778eec23e7bdaf78df'
SHA='a4bc46d3c9add60a3c6fc6478793aee7aa214ec6c3ba6e899614a6563908b296'
MODES=('clean','transient','shop_persistent','bag_persistent','global_persistent')
ARMS=('success','dropped','partial','wrong','nuisance')
REPS=('generic','conditioned','conjunctive','constraint_vector')
PROTOS=('loco','loao','joint')
POLICIES=('always_failure','reject_all','uniform_static','uniform_active','robust50','fixed_bag','fixed_shop','fixed_both')
COSTS=((.03,.08),(.08,.03),(.12,.12),(.25,.25))
STAGES=('initial','bag','shop','both')
ACT={'initial':('reject','failure','success','bag','shop'),'bag':('reject','failure','success','shop'),'shop':('reject','failure','success'),'both':('reject','failure','success')}
PARENT={'bag':('initial','bag'),'shop':('initial','shop'),'both':('bag','shop')}
UNIFORM=np.full(5,.2); NOMINAL=np.array([.8,.05,.05,.05,.05])
KEYS=('protocol','rep','policy','cost_id')
def req(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def weights(pi,mode):return np.outer(mode,[pi]+[(1-pi)/4]*4).reshape(-1)
def specs():
    d={f'uniform_p{p:g}':weights(p,UNIFORM)[None,:] for p in (.1,.2,.425,.5,.8)}
    d['nominal_p0.2']=weights(.2,NOMINAL)[None,:]
    for name,base in [('uniform',UNIFORM),('nominal',NOMINAL)]:d[name+'_joint_robust']=np.stack([weights(p,.5*base+.5*e) for p in (.2,.5) for e in np.eye(5)])
    return d
def load(run):
    p=run/'report.json';req(run.name==REF and sha(p)==SHA,'accepted report');report=json.loads(p.read_bytes());req((run/'COMPLETE').read_text().strip()==report['protocol'],'marker')
    for n,h in report['file_sha256'].items():req(sha(run/n)==h,'SHA mismatch '+n)
    counts=defaultdict(lambda:np.zeros((25,9),dtype=np.int64));histories={};meta={};seen=set()
    with (run/'decisions.jsonl').open(encoding='utf-8') as f:
        for line in f:
            z=json.loads(line);k=tuple(z[x] for x in KEYS);p,r,pol,c=k;sid=z['sample_id'];u=(*k,sid);req(u not in seen and p in PROTOS and r in REPS and pol in POLICIES and c in range(4),'decision key');seen.add(u)
            s=(z['fold'],z['group'],z['kind'],z['mode'],z['arm'],z['label']);req(meta.setdefault((p,sid),s)==s,'metadata');y=z['label'];req(y==int(z['arm']=='success'),'label');j=5*MODES.index(z['mode'])+ARMS.index(z['arm']);act=z['action'];q=z['queries'];req(act in (0,1,2) and q in ([],['bag'],['shop'],['bag','shop']),'decision')
            cb,cs=COSTS[c];nb,ns=q.count('bag'),q.count('shop');req(abs(z['spent']-cb*nb-cs*ns)<1e-9,'spent')
            counts[k][j]+=[1,int(y and act==1),int(not y and act==0),int(not y and act==1),int(y and act==0),int(act==2),nb,ns,int(y and act==2)]
            if c==0 and pol in ('fixed_both','fixed_shop'):
                tr=z['trace'];expect=('initial','bag','both') if pol=='fixed_both' else ('initial','shop');req(tuple(t['stage'] for t in tr)==expect,'forced path');h=histories.setdefault((p,r,sid),{})
                for t in tr:st=t['stage'];hh=tuple(t['history']);req(h.setdefault(st,hh)==hh,'history conflict')
    req(len(seen)==460800 and len(counts)==384 and len(histories)==14400 and len(meta)==3600,'grid');req(all(np.all(v[:,0]==48) for v in counts.values()),'factorial')
    for (p,r,sid),h in histories.items():
        req(set(h)==set(STAGES) and [len(h[s]) for s in STAGES]==[1,2,2,3] and h['bag'][:1]==h['shop'][:1]==h['initial'] and h['both'][:2]==h['bag'] and h['both'][2]==h['shop'][1],'prefix')
        if r=='constraint_vector':
            def reduce(t):
                x=json.loads(t);return json.dumps('violated' if 'violated' in x else 'unknown' if 'unknown' in x else 'satisfied')
            for st in STAGES:req(tuple(map(reduce,h[st]))==histories[p,'conjunctive',sid][st],'projection')
    for row in report['metrics']:
        k=tuple(row[x] for x in KEYS);v=counts[k];req(abs(loss(v,k[3]).mean()-row['mean_total_cost'])<1e-9 and tuple(v.sum(axis=0)[1:8])==tuple(row[x] for x in ('tp','tn','fp','fn','rejected','bag_queries','shop_queries')),'reference metrics')
    print('SF_PRIOR_INPUT: PASS rows=460800 histories=14400 reference=384',flush=True);return counts,histories,meta
def loss(v,c):
    cb,cs=COSTS[c];return (5*v[:,3]+v[:,4]+.2*v[:,5]+cb*v[:,6]+cs*v[:,7])/v[:,0]
def partition(rows):
    for st in STAGES:
        bins=defaultdict(list)
        for fold,j,h in rows:bins[fold,h[st]].append(j)
        amb=err=0
        for js in bins.values():
            pos=sum(j%5==0 for j in js);neg=len(js)-pos;amb+=len(js) if pos and neg else 0;err+=min(pos,neg)
        yield dict(stage=st,samples=len(rows),groups=len(bins),ambiguous=amb,forced_error=err/len(rows),zero_error_coverage=1-amb/len(rows))
def build(rows,cost):
    b={s:defaultdict(list) for s in STAGES};den=np.bincount([j for _,j,_ in rows],minlength=25);req(np.all(den>0),'missing stratum')
    for fold,j,h in rows:
        for st in STAGES:b[st][fold,h[st]].append((j,h))
    nodes=[(s,k) for s in STAGES for k in sorted(b[s])];idx={}
    for s,k in nodes:
        for act in ACT[s]:idx[s,k,act]=len(idx)
    n=len(idx);risk=np.zeros((25,n));cov=np.zeros_like(risk);rec=np.zeros_like(risk);q=np.zeros_like(risk);ri=[];ci=[];vv=[];rhs=[]
    for i,(s,k) in enumerate(nodes):
        rs=b[s][k];mass=np.bincount([j for j,_ in rs],minlength=25)/den;pos=mass.copy();pos[np.arange(25)%5!=0]=0
        for act in ACT[s]:
            c=idx[s,k,act];ri.append(i);ci.append(c);vv.append(1.);risk[:,c]={'reject':.2*mass,'failure':pos,'success':5*(mass-pos),'bag':cost[0]*mass,'shop':cost[1]*mass}[act]
            if act in ('failure','success'):cov[:,c]=mass
            if act=='success':rec[:,c]=pos
            if act in ('bag','shop'):q[:,c]=mass
        if s=='initial':rhs.append(1.)
        else:
            ps,pa=PARENT[s];parents={h[ps] for _,h in rs};req(len(parents)==1,'parent');ri.append(i);ci.append(idx[ps,(k[0],next(iter(parents))),pa]);vv.append(-1.);rhs.append(0.)
    eq=coo_matrix((vv,(ri,ci)),shape=(len(nodes),n+1)).tocsr();return eq,np.asarray(rhs),risk,cov,rec,q
def oracle(problem,vertices):
    eq,rhs,risk,cov,rec,q=problem;n=risk.shape[1];ub=np.column_stack((vertices@risk,-np.ones(len(vertices))))
    res=linprog(np.r_[np.zeros(n),1.],A_ub=csr_matrix(ub),b_ub=np.zeros(len(vertices)),A_eq=eq,b_eq=rhs,bounds=[(0,1)]*n+[(0,None)],method='highs');req(res.success,'LP '+str(res.message));x=res.x[:-1];worst=float(max(vertices@risk@x));req(np.max(np.abs(eq@res.x-rhs))<1e-7 and np.max(ub@res.x)<1e-7 and abs(worst-res.fun)<1e-7,'LP residual')
    req(np.min(x)>=-1e-7 and np.max(x)<=1+1e-7,'LP bounds')
    return dict(risk=worst,base_risk=float(weights(.2,UNIFORM)@risk@x),min_coverage=float(min(vertices@cov@x)),base_success_recall=float(weights(.2,UNIFORM)@rec@x/.2),base_queries=float(weights(.2,UNIFORM)@q@x),nodes=len(rhs),variables=n,status=int(res.status))
def known_dp(rows,cost,prior):
    den=np.bincount([j for _,j,_ in rows],minlength=25); buckets={st:defaultdict(list) for st in STAGES}
    for fold,j,h in rows:
        for st in STAGES:buckets[st][fold,h[st]].append((j,h))
    values={}
    for st in reversed(STAGES):
        for (fold,h),rs in buckets[st].items():
            w=sum(prior[j]/den[j] for j,_ in rs);pos=sum(prior[j]/den[j] for j,_ in rs if j%5==0)
            options=[.2*w,pos,5*(w-pos)]
            for act,child,c in [('bag','bag',cost[0]),('shop','both' if st=='bag' else 'shop',cost[1])]:
                if act not in ACT[st]:continue
                options.append(c*w+sum(values[child,fold,k] for k in {hh[child] for _,hh in rs}))
            values[st,fold,h]=min(options)
    return sum(v for (st,_,_),v in values.items() if st=='initial')

def analyze(counts,histories,meta):
    fixed=[];part=[];sol=[];spec=specs()
    for k,v in sorted(counts.items()):
        c=k[3];ls=loss(v,c);cov=1-v[:,5]/v[:,0];sr=v[:,1]/v[:,0];fp=v[:,3]/v[:,0]
        for name,vs in spec.items():
            pi=vs[:,::5].sum(axis=1);risk=float(max(vs@ls));fixed.append(dict(zip(KEYS,k),prior=name,risk=risk,min_coverage=float(min(vs@cov)),min_success_recall=float(min((vs@sr)/pi)),max_fpr=float(max((vs@fp)/(1-pi))),max_queries=float(max(vs@((v[:,6]+v[:,7])/v[:,0]))),risk_plus_prebag=risk+(0 if k[2] in ('always_failure','reject_all') else COSTS[c][0])))
    lookup={(z['protocol'],z['rep'],z['policy'],z['cost_id'],z['prior']):z for z in fixed}
    for p in PROTOS:
        for r in REPS:
            rows=[]
            for (pp,rr,sid),h in histories.items():
                if (pp,rr)==(p,r):
                    fold,g,kind,mode,arm,y=meta[p,sid];rows.append((fold,5*MODES.index(mode)+ARMS.index(arm),h))
            part.extend(dict(protocol=p,rep=r,**z) for z in partition(rows))
            for c,cost in enumerate(COSTS):
                prob=build(rows,cost)
                for name,vs in spec.items():
                    z=oracle(prob,vs)
                    if len(vs)==1:req(abs(z['risk']-known_dp(rows,cost,vs[0]))<1e-8,'known prior DP mismatch')
                    baseline=min(lookup[p,r,pol,c,name]['risk'] for pol in POLICIES);req(z['risk']<=baseline+1e-7,'oracle exceeds fixed policy');sol.append(dict(protocol=p,rep=r,cost_id=c,prior=name,best_fixed=baseline,gap=max(0.,baseline-z['risk']),**z))
            print('SF_PRIOR_ORACLE',p,r,flush=True)
    li={(z['protocol'],z['rep'],z['cost_id'],z['prior']):z for z in sol}
    for p in PROTOS:
        for c in range(4):
            for name in spec:req(li[p,'constraint_vector',c,name]['risk']<=li[p,'conjunctive',c,name]['risk']+1e-7,'coarsening order')
    return dict(fixed_prior=fixed,partitions=part,oracle=sol)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--research-root',type=Path,default=Path('data/research'));ap.add_argument('--run',type=Path);ap.add_argument('--output-root',type=Path);args=ap.parse_args();results=analyze(*load(args.run or args.research_root/'constraint_runs'/REF));out=(args.output_root or args.research_root/'prior_replay_runs')/('replay_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    for k,rs in results.items():
        with (out/(k+'.csv')).open('x',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    report=dict(protocol=PROTOCOL,reference=REF,reference_sha256=SHA,scipy=scipy.__version__,counts={k:len(v) for k,v in results.items()},file_sha256={p.name:sha(p) for p in sorted(out.glob('*.csv'))},source_sha256=sha(Path(__file__)),note='Development-only fixed-policy reweighting; equal negative arms and independent success/fault priors; fold-conditional hindsight randomized LP, no refitting, no RGB oracle, no independent labels. Base acquisition cost excluded from LP; fixed policies additionally charged prebag except constant baselines.',prior_vertices={k:v.tolist() for k,v in specs().items()})
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8');print('SF_PRIOR_REPLAY: PASS',report['counts'],f'path={out}')
if __name__=='__main__':main()
