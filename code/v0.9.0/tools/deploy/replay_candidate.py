"""Eight fixed public cases, both endpoints, engineering smoke only."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'research'))
import stress_semantic_api as stress


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    cases = stress.workload(8)
    out = Path('data/research/deployment_runs')/('smoke_'+uuid.uuid4().hex)
    out.mkdir(parents=True, exist_ok=False)
    servers = {}
    endpoints = {'windows':'http://127.0.0.1:8765','linux':'http://127.0.0.1:8766'}
    count = 0
    with (out/'sessions.csv').open('x', encoding='utf-8', newline='') as fp:
        fields = ['platform','sample_id','session_id','action','bag_queries','shop_queries','prebag_reads','frames','observation_cost','processing_ns']
        w = csv.DictWriter(fp, fieldnames=fields)
        w.writeheader()
        for platform, base in endpoints.items():
            with stress.client(base, 1) as c:
                servers[platform] = stress.health(c)
                for case in cases:
                    st = stress.checked(c.post('/v1/sessions', json=stress.payload(case['action'])), 201)
                    sid = st['session_id']
                    ep = '/v1/sessions/'+sid
                    frames = []
                    try:
                        while st['state']=='waiting':
                            name = st['next_frame']
                            stress.require(len(frames)<len(case['frames']) and name==case['frames'][len(frames)], 'unexpected frame')
                            st = stress.checked(c.put(ep+'/frames/'+name, headers=stress.HEAD, content=case['data'][name]))
                            frames.append(name)
                            stress.require(st['session_id']==sid and st['frames']==frames, 'session/path mismatch')
                        stress.require(st['state']=='done' and tuple(st[k] for k in stress.FIELDS)==case['result'] and frames==case['frames'] and abs(st['observation_cost']-case['cost'])<1e-12, 'frozen parity failed '+case['sample_id'])
                        w.writerow(dict(platform=platform,sample_id=case['sample_id'],session_id=sid,frames=';'.join(frames),**{k:st[k] for k in (*stress.FIELDS,'observation_cost','processing_ns')}))
                        fp.flush()
                    finally:
                        deleted = stress.checked(c.delete(ep))
                        stress.require(deleted['session_id']==sid, 'delete mismatch')
                    count += 1
                stress.health(c)
            print(f'SF_DEPLOY_SMOKE_PLATFORM: PASS {platform} samples=8', flush=True)
    stress.require(count==16, 'wrong count')
    report = dict(protocol='sf-p6-006-b2-smoke-v1',samples_per_platform=8,rows=count,servers=servers,
                  selected_ids=[x['sample_id'] for x in cases],reference_http_sha256=stress.HTTP_SHA,
                  sessions_sha256=sha(out/'sessions.csv'),client_source_sha256=sha(Path(__file__)),
                  note='Eight fixed public cases per platform; frozen parity smoke only. No new accuracy, speed or deployment reliability claim.')
    rp = out/'report.json'
    rp.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    (out/'COMPLETE').write_text(sha(rp)+'\n',encoding='ascii')
    print(f'SF_DEPLOY_SMOKE: PASS rows={count} path={out}')


if __name__=='__main__':
    main()
