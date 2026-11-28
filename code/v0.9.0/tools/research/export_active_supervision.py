"""Trusted pilot evaluator. Exports only label and group; not a model input."""
import argparse,json
from pathlib import Path
import validate_active as a
RUN='active_pilot_c3a305c53455999721d0404c76bf0cfb'

def export(root,out):
    a.require(not out.resolve().is_relative_to(root.resolve()),'output inside capture')
    report=a.validate(root)
    expected={'public/observations.jsonl':'f52408ac2121be581a154b6f3ecdce46a137217725afe5d06d309ffac840e698','private/truth.jsonl':'8d88d358d866586c21b21862640a59692d84ef42d8b57f580a149b9dac14683e','private/run.jsonl':'4fa7517a2d7425564b8f37e935069a7a1d8850408ac23677f71e60f60ab4a056'}
    a.require({k.replace('\\','/'):v for k,v in report['manifest_sha256'].items()}==expected,'accepted pilot manifest changed')
    truth=a.rows(root/'private/truth.jsonl')
    labels=sorted([dict(sample_id=t['sample_id'],label=int(t['truth']['true_outcome']),group=t['context']['index']) for t in truth],key=lambda x:x['sample_id'])
    payload=dict(schema='sf-active-supervision-1',source_run=root.name,public_manifest_sha256=a.digest((root/'public/observations.jsonl').read_bytes()),rows=labels)
    with out.open('x',encoding='utf-8') as f: json.dump(payload,f,indent=2); f.write('\n')
    print(f'SF_ACTIVE_SUPERVISION: PASS rows={len(labels)} groups={len(set(t["group"] for t in labels))} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--research-root',type=Path,default=Path('data/research')); args=p.parse_args(); r=args.research_root
    export(r/RUN,r/('supervision_'+RUN+'.json'))
