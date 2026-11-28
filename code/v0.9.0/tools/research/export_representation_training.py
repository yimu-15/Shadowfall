"""Trusted training exporter; private pairing is used only on old pilot."""
import argparse,json,sys
from pathlib import Path
import export_robust_training as old
import validate_active as audit
import prepare_bidirectional as prep
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import representation_policy as p
import active_policy as a
import bidirectional_policy as b

def main(root):
    raw=root/a.RUN;ar=audit.validate(raw);a.req({k.replace('\\','/'):v for k,v in ar['manifest_sha256'].items()}==old.EXPECTED,'pilot changed')
    models,_,_,_,_=b.freeze(root);data,_=a.load(raw,root/('supervision_'+a.RUN+'.json'));paths={sid:ps for sid,_,_,ps in data};supervision={sid:(y,g) for sid,y,g,_ in data};truth=audit.rows(raw/'private/truth.jsonl');rows=[]
    for j,ts in enumerate(prep.pairs(truth).values()):
        ids=[t['sample_id'] for t in ts];imgs=[[a.rgb(q) for q in paths[sid]] for sid in ids]
        for k,sid in enumerate(ids):
            y,g=supervision[sid];a.req(y==int(ts[k]['truth']['true_outcome']) and g==ts[k]['context']['index'],'supervision mismatch')
            for sc in b.SCENARIOS:
                z=[prep.transform(imgs[k][i],imgs[1-k][i],i,sc) for i in range(4)];rows.append(dict(source_id=sid,label=y,group=g,scenario=sc,histories=p.all_histories(tuple(range(4)),models['receipt'],lambda i:z[i])))
        if (j+1)%20==0:print(f'SF_REPR_TRAIN_PAIRS {j+1}/60',flush=True)
    payload=dict(protocol=p.PROTOCOL,source_run=a.RUN,old_training_sha256=p.OLD_TRAIN,feature_sha256=a.sha(Path(p.__file__).read_bytes()),rows=rows);p.check_training(root,payload)
    out=root/'representation_training_v062.json'
    with out.open('x',encoding='utf-8') as f:json.dump(payload,f,indent=2,allow_nan=False);f.write('\n')
    print(f'SF_REPR_TRAIN: PASS rows={len(rows)} representations={len(p.REPS)} path={out}')
if __name__=='__main__':
    q=argparse.ArgumentParser();q.add_argument('--research-root',type=Path,default=Path('data/research'));main(q.parse_args().research_root)
