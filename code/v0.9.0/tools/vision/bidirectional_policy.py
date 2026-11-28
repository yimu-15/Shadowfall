"""Frozen v0.5.8 prediction on opaque, materialized RGB observations only.
No fault scenario, donor, context, pair or label is passed to the verifier.
"""
from __future__ import annotations
import argparse,json,uuid,re,math
from pathlib import Path
import active_policy as a
import holdout_policy as h
import freshness_policy as f

PROTOCOL='sf-p5-005f-bidirectional-v1'
RAW_SCHEMA='sf-active-bidirectional-1'
STRESS_SCHEMA='sf-bidirectional-stress-1'
SCENARIOS=('original','header_swap','receipt_swap','joint_swap','full_post_swap')
VARIANTS=f.VARIANTS
POLICIES=f.POLICIES
NAMES=h.NAMES
FROZEN_RUN='reg_4c46d57f9a054ec7ae36ba3465a6b18d'
FROZEN_REPORT='c9f8004ec3b56363340132b1671f35f6ea98e086182801369b0cfd177b3f27e8'
FROZEN_VALUES='936811471ac3e454ece81794271bc896260df54a105d514c55fe7227735d584c'
FROZEN_SOURCE='57b5b1c849edebc55a6ba61e941786ca82a53e0d1546c4092118dd774b4e786d'
HOLDOUT_SOURCE='24245c7a30d182f9ce4516d7c2ffc0e2869edf8571afe234f67dc4e7155783a6'

def public_rows(run,schema,n):
    a.req((run/'COMPLETE').read_text(encoding='utf-8').strip()==schema,'incomplete or wrong dataset schema')
    base=(run/'public').resolve(); manifest=base/'observations.jsonl'; out=[]; seen=set()
    for o in a.rows(manifest):
        a.req(set(o)=={'sample_id','action','frames','queries'} and o['action']==a.ACTION and set(o['queries'])==set(NAMES[2:]),'public schema')
        sid=o['sample_id']; a.req(isinstance(sid,str) and re.fullmatch('[0-9a-f]{32}',sid) and sid not in seen,'opaque id')
        paths=[f'frames/{sid}/{name}.png' for name in NAMES]
        a.req(o['frames']==paths[:2] and [o['queries'][k] for k in NAMES[2:]]==paths[2:],'public path')
        ps=tuple(base/p for p in paths)
        a.req(all(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(base/'frames') for p in ps),'unsafe path')
        seen.add(sid);out.append((sid,ps))
    a.req(len(out)==n and [sid for sid,_ in out]==sorted(seen),'count/order')
    return out,a.sha(manifest.read_bytes())

def load_values(tables):
    fits={}
    for row in tables:
        v,ci,fixed=row['variant'],row['cost_id'],row['fixed']; key=(v,ci)
        a.req(v in VARIANTS and type(ci) is int and ci in range(4) and key not in fits and fixed in ('reject','confidence_bag','confidence_shop','confidence_bag_then_shop'),'frozen value key')
        obj=object.__new__(f.StatusValue);obj.tables={}
        a.req(set(row['values'])=={'initial','bag'},'value stages')
        for stage,entries in row['values'].items():
            t={}
            for e in entries:
                k=(e['score'],tuple(e['status']) if e['status'] is not None else None)
                a.req(k not in t and k[0] in (0,.5,1) and type(e['groups']) is int and 1<=e['groups']<=6 and len(e['costs'])==(3 if stage=='initial' else 2) and all(math.isfinite(x) and x>=0 for x in e['costs']),'invalid value row')
                t[k]={'groups':e['groups'],'costs':e['costs']}
            obj.tables[stage]=t
        fits[key]=(obj,fixed)
    a.req(set(fits)=={(v,ci) for v in VARIANTS for ci in range(4)},'incomplete frozen value table')
    return fits

def freeze(root):
    a.req(a.sha(Path(f.__file__).read_bytes())==FROZEN_SOURCE and a.sha(Path(h.__file__).read_bytes())==HOLDOUT_SOURCE,'frozen source changed')
    prior=root/'freshness_runs'/FROZEN_RUN; report=(prior/'prediction_report.json').read_bytes(); values=(prior/'value_tables.json').read_bytes()
    a.req(a.sha(report)==FROZEN_REPORT and a.sha(values)==FROZEN_VALUES,'accepted v0.5.8 artifacts changed')
    r=json.loads(report);a.req(r['protocol']==f.PROTOCOL and r['values_sha256']==FROZEN_VALUES and r['regression_label_accessed'] is False,'frozen report mismatch')
    factory,_,_,prov,hashes=h.freeze(root) # source, atlas and development manifest checks only
    train,_=a.load(root/a.RUN,root/('supervision_'+a.RUN+'.json'))
    receipt=f.Receipt().fit(train);a.req(receipt.templates==r['provenance']['receipt_templates'],'receipt prototypes changed')
    models={v:f.ObservedModel(f.Evidence(factory().ocr,receipt,v)) for v in VARIANTS}
    prov.update(frozen_prediction_report_sha256=FROZEN_REPORT,frozen_values_sha256=FROZEN_VALUES,freshness_source_sha256=FROZEN_SOURCE,holdout_source_sha256=HOLDOUT_SOURCE,receipt_templates=receipt.templates)
    return models,load_values(json.loads(values)),values,prov,hashes

def predict(data,out,models,fits,values,prov,train_hashes,reader=a.rgb):
    out.mkdir(parents=True,exist_ok=False);(out/'value_tables.json').write_bytes(values)
    n=0;endpoints=set();initial={};middle={};final={}
    with (out/'predictions.jsonl').open('x',encoding='utf-8') as stream:
        for j,(sid,paths) in enumerate(data):
            cache={}
            def read(p):
                if p not in cache:cache[p]=reader(p)
                return cache[p]
            for v,model in models.items():
                for ci,cost in enumerate(a.COSTS):
                    val,fixed=fits[v,ci]
                    for policy in POLICIES:
                        actual='value_sequential' if policy=='status_value' else fixed if policy=='train_fixed_best' else policy
                        class Adapter:
                            def choose(self,stage,key,allowed):return val.pick(stage,(model.p,model.status),allowed)
                        r=a.execute(paths,model,actual,cost,Adapter() if policy=='status_value' else None,reader=read)
                        q=r['queries'];a.req(r['reads']==[0,1]+[2 if x=='bag' else 3 for x in q],'query isolation')
                        k=(v,ci,policy,r['initial_key']);x=(r['initial_p'],q[0] if q else None)
                        a.req(initial.setdefault(k,x)==x,'initial decision inconsistency')
                        if q and q[0]=='bag':
                            k=(v,ci,policy,r['final_key'][:3]);x=(r['stage_probabilities'][1],len(q)==2)
                            a.req(middle.setdefault(k,x)==x,'second query inconsistency')
                        k=(v,ci,policy,tuple(q),r['final_key']);x=(r['p'],r['action'])
                        a.req(final.setdefault(k,x)==x,'final decision inconsistency')
                        # Do not expose the true fault type in the policy or prediction rows.
                        stream.write(json.dumps(dict(sample_id=sid,variant=v,cost_id=ci,policy=policy,executed_policy=actual,evidence=model.last,**r),allow_nan=False)+'\n');n+=1
            # Fingerprint all public frames only after this sample's policy decisions.
            endpoints.update(a.sha(read(p).tobytes()) for p in paths)
            if (j+1)%100==0:print(f'SF_BIDIR_PREDICT {j+1}/{len(data)}',flush=True)
    a.req(not endpoints & train_hashes,'exact RGB overlaps development')
    r=dict(protocol=PROTOCOL,samples=len(data),rows=n,variants=VARIANTS,policies=POLICIES,costs=a.COSTS,provenance=prov,endpoint_sha256=a.sha('\n'.join(sorted(endpoints)).encode()),prediction_sha256=a.sha((out/'predictions.jsonl').read_bytes()),values_sha256=a.sha(values),new_label_accessed=False,historical_test_accessed=False,note='Frozen v0.5.8 values and verifiers; fault and donor metadata excluded; read isolation is a software protocol, not OS sandbox. Fixed offline query order.')
    (out/'prediction_report.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');(out/'PREDICTIONS_FROZEN').write_text(PROTOCOL+'\n',encoding='utf-8');return r

def main(root,stress):
    a.req(re.fullmatch('bidir_stress_[0-9a-f]{32}',stress.name) and stress.resolve().parent==root.resolve(),'only new stress dataset accepted')
    models,fits,values,prov,hashes=freeze(root)
    data,m=public_rows(stress,STRESS_SCHEMA,1200);prov.update(stress_run=stress.name,stress_manifest_sha256=m,predictor_sha256=a.sha(Path(__file__).read_bytes()))
    out=root/'bidirectional_runs'/('eval_'+uuid.uuid4().hex);r=predict(data,out,models,fits,values,prov,hashes)
    print(f'SF_BIDIR_PREDICTIONS: PASS samples={r["samples"]} rows={r["rows"]} new_label_accessed=false path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stress',type=Path);p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args();main(args.research_root,args.stress)
