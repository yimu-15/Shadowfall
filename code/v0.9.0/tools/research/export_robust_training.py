"""Trusted developer-only exporter. Does not access v0.5.9 private data."""
import argparse,json,sys
from pathlib import Path
import validate_active as audit
import prepare_bidirectional as prep
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import robust_policy as r
import bidirectional_policy as b
import active_policy as a
EXPECTED={'public/observations.jsonl':'f52408ac2121be581a154b6f3ecdce46a137217725afe5d06d309ffac840e698','private/truth.jsonl':'8d88d358d866586c21b21862640a59692d84ef42d8b57f580a149b9dac14683e','private/run.jsonl':'4fa7517a2d7425564b8f37e935069a7a1d8850408ac23677f71e60f60ab4a056'}

def export(root,out):
    raw=root/a.RUN;ar=audit.validate(raw);a.req({k.replace('\\','/'):v for k,v in ar['manifest_sha256'].items()}==EXPECTED,'pilot changed')
    models,_,_,_,_=b.freeze(root);model=models['receipt'];data,_=a.load(raw,root/('supervision_'+a.RUN+'.json'));paths={sid:ps for sid,_,_,ps in data};supervision={sid:(y,g) for sid,y,g,_ in data};truth=audit.rows(raw/'private/truth.jsonl');rows=[]
    for j,ts in enumerate(prep.pairs(truth).values()):
        ids=[t['sample_id'] for t in ts];imgs=[[a.rgb(p) for p in paths[sid]] for sid in ids]
        for k,sid in enumerate(ids):
            y,g=supervision[sid];a.req(y==int(ts[k]['truth']['true_outcome']) and g==ts[k]['context']['index'],'pilot supervision mismatch')
            for sc in b.SCENARIOS:
                z=[prep.transform(imgs[k][i],imgs[1-k][i],i,sc) for i in range(4)]
                rows.append(dict(source_id=sid,label=y,group=g,scenario=sc,history=r.histories(tuple(range(4)),model,lambda i:z[i])))
        if (j+1)%20==0:print(f'SF_ROBUST_TRAIN_PAIRS {j+1}/60',flush=True)
    r.validate_train(rows);payload=dict(protocol=r.PROTOCOL,source_run=a.RUN,frozen_values_sha256=b.FROZEN_VALUES,feature_source_sha256=a.sha(Path(r.__file__).read_bytes()),manifest_sha256=EXPECTED,rows=rows)
    with out.open('x',encoding='utf-8') as f:json.dump(payload,f,indent=2);f.write('\n')
    print(f'SF_ROBUST_TRAIN: PASS rows={len(rows)} groups=6 path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args();export(args.research_root,args.research_root/'robust_training_v060.json')
