"""Freeze trained semantic policies before any new capture; public-only inference.
The evaluator and capture auditor are separate roles, not an OS sandbox.
"""
import argparse,csv,gzip,json,platform,re,subprocess,uuid
from pathlib import Path
import numpy as np
import cv2,PIL,scipy,sklearn
import evaluate_prior_adaptation as b
import replay_prior as p

ROOT=Path('data/research'); FREEZE='frozen_semantic_v072'; PROTOCOL='sf-p5-009-frozen-semantic-v1'
DEV_RESULT='dev_de4c310c0a2940b4b651c7fe801b0816'; DEV_SHA='b24f7e9cc29b57a027dd2ad1785db679e14cee3131cdb8b78ddeb19ae273c060'
SMOKE_OLD='semantic_action_smoke_16cd667d3b0263a7146c0cc91de38b0e'; OLD_SMOKE_SHA='7d8a8fc5a0f606d4d36f042c2fe0dda7e2a124409660a22c1160eb9f39c7f8ef'
CONFIGS=tuple((rep,pol) for rep in b.REPS for pol in b.POLICIES)+(('constraint_vector','legacy_active'),('constant','reject'),('constant','failure'))
SPEC=dict(protocol=PROTOCOL,primary=dict(rep='constraint_vector',policy='active_gate',prior='uniform_p0.5',cost_id=0,metric='risk_plus_prebag'),controls=[['constant','reject'],['constraint_vector','legacy_active'],['raw_action_fields','active_gate'],['conjunctive','active_gate'],['constraint_vector','fixed_bag'],['constraint_vector','active']],priors={k:v.tolist() for k,v in p.specs().items()},costs=[list(c) for c in p.COSTS],loss=[5,1,.2],configs=[list(x) for x in CONFIGS],holdout_groups=list(range(6,18)),smoke_groups=[18],layouts=[0,1,2,3],novel_layouts=[2,3],target_slots=[0,3,2,6],potion_counts=[1,3,2,4],hp_bases=[25,70,40,60],actions=list(b.e.v.ACTIONS),arms=list(p.ARMS),regimes=list(p.MODES),query_order=['bag','shop'],bootstrap_seed=20261125,bootstrap_reps=2000,bootstrap_unit='context',primary_difference='main minus control',primary_hypothesis='lower complete risk than observation-free rejection',notes='Known externally supplied priors. Full training on six development contexts, no new template fitting. All actions seen; novel layout and context generalization only. All receipts masked; controlled authority interventions, offline query replay. Hypothetical costs. No safety guarantee.')

def read_json(path):return json.loads(path.read_bytes())
def write_json(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
def git(*args):return subprocess.check_output(['git',*args],encoding='utf-8').strip()
def current():
    p.req(not git('status','--porcelain','--untracked-files=all'),'clean committed source required')
    head=git('rev-parse','HEAD');p.req(git('rev-parse','v0.7.1^{}').startswith('d0912ee'),'wrong development tag')
    p.req(subprocess.run(['git','merge-base','--is-ancestor','v0.7.1^{}',head]).returncode==0,'wrong ancestry')
    return head

def sources():
    # All tracked project files outside ignored research data; exact local bytes.
    paths=subprocess.check_output(['git','ls-files','-z'],encoding='utf-8').split('\0')
    return {name:p.sha(Path(name)) for name in sorted(set(paths)) if name and not name.startswith('data/')}
def runtime():return dict(python=platform.python_version(),numpy=np.__version__,opencv=cv2.__version__,pillow=PIL.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__)

def train(data,specs=None,cost_ids=range(4)):
    specs=p.specs() if specs is None else specs;t=b.m.Templates.fit(data);encoded=[(z,b.encode(z,t)) for z in data];tables=[]
    for rep in b.REPS:
        rr=[(b.stratum(z),z['group'],h[rep]) for z,h in encoded]
        for prior,vs in specs.items():
            for ci in cost_ids:
                ta=b.fit(rr,p.COSTS[ci],vs);ts=b.fit(rr,p.COSTS[ci],vs,False);gate,opts=b.gate_fit(rr,ta,p.COSTS[ci],vs)
                tables.append(dict(rep=rep,prior=prior,cost_id=ci,gate=gate,train_gate_options=opts,active=b.serialized(ta),static=b.serialized(ts)))
    return t.export(),tables

def deserialize(bundle):
    templates=b.m.Templates({(x['field'],x['sha256']):tuple(x['value']) if isinstance(x['value'],list) else x['value'] for x in bundle['templates']})
    tables={}
    for x in bundle['tables']:
        k=x['rep'],x['prior'],x['cost_id'];p.req(k not in tables,'duplicate frozen table')
        tables[k]={**x,**{pol:{s:{tuple(z['history']):{k:v for k,v in z.items() if k!='history'} for z in entries} for s,entries in x[pol].items()} for pol in ('active','static')}}
    return templates,tables

def freeze(root):
    head=current();out=root/FREEZE;p.req(not out.exists(),'freeze exists; no overwrite')
    p.req(not any(root.glob('semantic_holdout_*')),'new capture exists before freeze')
    rp=root/'prior_adaptation_runs'/DEV_RESULT/'report.json';p.req(p.sha(rp)==DEV_SHA,'accepted adaptation report changed');ref=read_json(rp)
    p.req((rp.parent/'COMPLETE').read_text().strip()==b.PROTOCOL,'adaptation marker')
    for name,sha in ref['file_sha256'].items():p.req(p.sha(rp.parent/name)==sha,'accepted result changed '+name)
    for mod in (b.e,b.m,b.e.old,b.e.rel,b.r,b.e.v,p,b):p.req(p.sha(Path(mod.__file__))==ref['source_sha256'][Path(mod.__file__).name],'accepted source changed')
    p.req(p.sha(root/(SMOKE_OLD+'_audit.json'))==OLD_SMOKE_SHA,'old smoke report changed')
    data,audit=b.e.load(root);p.req(len(data)==1200 and {z['group'] for z in data}==set(range(6)),'training population')
    templates,tables=train(data);p.req(len(tables)==160,'frozen tables')
    bundle=dict(spec=SPEC,commit=head,runtime=runtime(),source_sha256=sources(),reference_sha256=DEV_SHA,development_audit=audit,old_smoke_sha256=OLD_SMOKE_SHA,train_samples=len(data),train_groups=list(range(6)),templates=templates,tables=tables)
    out.mkdir(parents=True,exist_ok=False);write_json(out/'bundle.json',bundle);sha=p.sha(out/'bundle.json');(out/'COMPLETE').write_text(sha+'\n',encoding='utf-8');print(f'SF_SEM_FREEZE: PASS train=1200 groups=6 tables=160 sha256={sha} path={out}')

def check(root):
    out=root/FREEZE;sha=p.sha(out/'bundle.json');p.req((out/'COMPLETE').read_text().strip()==sha,'freeze SHA mismatch');d=read_json(out/'bundle.json')
    p.req(d['spec']==SPEC and d['commit']==current() and d['source_sha256']==sources() and d['runtime']==runtime(),'frozen protocol/code/runtime changed')
    p.req(d['train_samples']==1200 and d['train_groups']==list(range(6)) and d['reference_sha256']==DEV_SHA and len(d['tables'])==160,'freeze fields')
    _,t=deserialize(d);p.req(set(t)=={(rep,prior,ci) for rep in b.REPS for prior in p.specs() for ci in range(4)},'table factorial');return d,sha

def smoke_check(root,bundle,sha):
    runs=[x for x in root.iterdir() if x.is_dir() and re.fullmatch(r'semantic_holdout_smoke_[0-9a-f]{32}',x.name) and (x/'COMPLETE').is_file()];p.req(len(runs)==1,'one complete smoke required');run=runs[0];d=read_json(root/(run.name+'_audit.json'))
    p.req(d['schema']=='sf-semantic-holdout-1' and d['split']=='smoke' and d['source_run']==run.name and d['freeze_sha256']==sha and d['capture_commit_supplied']==bundle['commit'] and d['samples']==400 and d['public_frames']==2000,'smoke provenance')
    p.req(d['against']==[dict(run=name,exact_rgb_overlap=0) for name in (b.e.DEV,SMOKE_OLD)],'smoke independence')
    for name,h in d['manifest_sha256'].items():p.req(p.sha(run/name)==h,'smoke manifest changed')
    return d

class PublicEvidence:
    def __init__(self,ob,reader,templates,ocr):
        self.ob=ob;self.reader=reader;self.t=templates;self.ocr=ocr;self.images={};self.features={}
    def image(self,i):
        if i not in self.images:self.images[i]=self.reader(i)
        return self.images[i]
    def token(self,i,rep):
        if i not in self.features:
            z=self.ob;pre=self.t.decode(b.m.bag_keys(self.image(1)));after=self.t.decode(b.m.bag_keys(self.image(3))) if i==3 else None
            ev=b.e.old.evidence(self.image(1 if i==3 else 0),self.image(i),'bag' if i==3 else 'shop',z['action']['type'],self.ocr,i==2)
            feat=b.m.tokens(z['action'],ev,pre,after);feat['raw_action_fields']=b.raw_fields(z['action'],ev,pre,after);self.features[i]=feat
        return b.m.token(self.features[i],rep)

def execute(read,rep,pol,prior,ci,tables):
    if rep=='constant':return b.r.STOP[pol],0,0,0
    t=tables[rep,'uniform_p0.2' if pol=='legacy_active' else prior,ci]
    if pol=='active_gate' and t['gate']!='active':return b.r.STOP[t['gate']],0,0,0
    tab=t['static' if pol in ('static','fixed_bag') else 'active'];h=(read(2,rep),);stage='initial';nb=ns=0
    while True:
        act='bag' if pol=='fixed_bag' and stage=='initial' else tab[stage].get(h,{'action':'reject'})['action']
        if act in b.r.STOP:return b.r.STOP[act],nb,ns,1
        p.req(act in p.ACT[stage] and act in ('bag','shop'),'illegal query')
        if act=='bag':h+=(read(3,rep),);stage='bag';nb+=1
        else:h+=(read(4,rep),);stage='both' if stage=='bag' else 'shop';ns+=1

def public_paths(public,o):
    sid=o['sample_id'];p.req(isinstance(sid,str) and re.fullmatch(r'[0-9a-f]{32}',sid),'opaque ID')
    p.req(set(o)=={'sample_id','action','frames','pre_bag','queries'},'public schema')
    act=o['action'];p.req(set(act)=={'type','payload'} and act['type'] in b.e.v.ACTIONS,'public action');k=act['type'];payload=act['payload']
    p.req(payload=={'shop_row':0} if k=='buy' else (set(payload)==({'slot','quick'} if k=='use_potion' else {'slot'}) and type(payload['slot']) is int and payload['slot'] in SPEC['target_slots'] and (k!='use_potion' or payload['quick'] is False)),'action payload')
    p.req(set(o['queries'])=={'inspect_bag','refresh_shop'},'query keys');rels=[o['frames'][0],o['pre_bag'],o['frames'][1],o['queries']['inspect_bag'],o['queries']['refresh_shop']];p.req(len(o['frames'])==2,'frame count')
    expected=[f'frames/{sid}/{n}.png' for n in ('pre','pre_bag','post','inspect_bag','refresh_shop')];p.req(rels==expected,'public path mismatch')
    paths=[public/x for x in rels];p.req(all(x.resolve().is_relative_to(public) for x in paths),'public path escape');return paths

def predict(root,public):
    d,sha=check(root);public=public.resolve();p.req(public.name=='public' and public.parent.parent==root.resolve() and re.fullmatch(r'semantic_holdout_holdout_[0-9a-f]{32}',public.parent.name),'formal public directory only')
    # Never open private, audit, or truth files during prediction. COMPLETE is public-independent run marker.
    p.req((public.parent/'COMPLETE').read_text().strip()=='sf-semantic-holdout-1','capture marker')
    manifest=public/'observations.jsonl';manifest_sha=p.sha(manifest);obs=b.e.a.rows(manifest);p.req(len(obs)==4800 and len({x['sample_id'] for x in obs})==4800 and [x['sample_id'] for x in obs]==sorted(x['sample_id'] for x in obs),'public count/order')
    p.req(not any((root/'frozen_semantic_runs').glob('predict_*/COMPLETE')),'completed independent predictions already exist');templates,tables=deserialize(d);ocr=b.e.rel.Model(b.e.rel.load_ocr(root),b.e.rel.Templates());out=root/'frozen_semantic_runs'/('predict_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False);n=0
    with gzip.open(out/'predictions.csv.gz','xt',encoding='utf-8',newline='') as f,(out/'public_read_hashes.jsonl').open('x',encoding='utf-8') as ledger:
        w=csv.writer(f);w.writerow(('sample_id','rep','prior','cost_id','policy','action','bag_queries','shop_queries','prebag_reads'))
        for i,o in enumerate(obs,1):
            paths=public_paths(public,o);hashes={}
            def reader(j):
                h=p.sha(paths[j]);im=b.e.a.rgb(paths[j]);p.req(p.sha(paths[j])==h,'frame changed during read');hashes[paths[j].relative_to(public).as_posix()]=h;return im
            ev=PublicEvidence(o,reader,templates,ocr)
            for rep,pol in CONFIGS:
                for prior in p.specs():
                    for ci in range(4):w.writerow((o['sample_id'],rep,prior,ci,pol,*execute(ev.token,rep,pol,prior,ci,tables)));n+=1
            ledger.write(json.dumps(dict(sample_id=o['sample_id'],files=hashes),sort_keys=True)+'\n')
            if i%200==0:print(f'SF_SEM_PRED {i}/4800',flush=True)
    p.req(p.sha(manifest)==manifest_sha,'manifest changed');p.req(n==4800*len(CONFIGS)*8*4,'prediction count');write_json(out/'prediction_report.json',dict(protocol=PROTOCOL,freeze_sha256=sha,source_run=public.parent.name,public_manifest_sha256=manifest_sha,rows=n,samples=len(obs),holdout_private_read_by_predictor=False,file_sha256={x.name:p.sha(x) for x in out.iterdir()},note='Per-policy logical reveal; shared lazy RGB/feature cache across configurations. No OS isolation or measured online delay.'))
    (out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8');print(f'SF_SEM_PRED: PASS rows={n} samples=4800 path={out}')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('command',choices=('freeze','check','check-smoke','predict'));ap.add_argument('--public',type=Path);args=ap.parse_args()
    if args.command=='freeze':freeze(ROOT)
    elif args.command=='predict':p.req(args.public is not None,'--public required');predict(ROOT,args.public)
    else:
        d,h=check(ROOT)
        if args.command=='check-smoke':smoke_check(ROOT,d,h)
        print(f'SF_SEM_{"SMOKE_CHECK" if args.command=="check-smoke" else "FREEZE_CHECK"}: PASS {h}')
if __name__=='__main__':main()
