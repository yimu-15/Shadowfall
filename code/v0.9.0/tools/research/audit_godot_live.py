"""Read-only P6-003 smoke report audit. No RGB replay or label-based refitting."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from collections import Counter
from statistics import median

PROTOCOL = 'sf-p6-003-godot-live-v1'
HASHES = dict(freeze_sha256='6f15e0ae32d4ba39c00f4860c5d9b294171e5e6f52dde40aa213f86629e4e5fa',
              api_sha256='325c6c4154722f0f9c04e3ca2dea6c56f9d42ebe35821927a0bd9b06ebd483ed',
              live_sha256='046f7d78008520b5fd11a343d4aae2bfaf277d66e6046d470c12babe8bcbbad7')
KINDS = ('buy', 'sell', 'equip', 'use_potion')

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def audit(run):
    run = Path(run)
    require((run/'COMPLETE').read_text().strip() == PROTOCOL, 'completion marker')
    report = json.loads((run/'report.json').read_bytes())
    require(report['protocol'] == PROTOCOL and all(report[k] == v for k,v in HASHES.items()), 'protocol or frozen provenance')
    require(report['sessions_sha256'] == sha(run/'sessions.jsonl'), 'sessions hash')
    rows = [json.loads(line) for line in (run/'sessions.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    require(len(rows) == report['sessions'] == 8, 'sample count')
    require(Counter((z['kind'],z['layout']) for z in rows) == Counter((k,l) for k in KINDS for l in (0,2)), 'design')
    require(len({z['session_id'] for z in rows}) == 8, 'session uniqueness')
    for z in rows:
        require(re.fullmatch('[0-9a-f]{32}', z['session_id']) is not None, 'session ID')
        require(z['context']==20 and z['actual'] is True and z['dispatch_count']==1, 'actual action result or count')
        require(type(z['action']) is int and z['action'] in (0,1,2), 'action')
        frames = z['frames']; names = [f['frame'] for f in frames]
        require(names[:3] == ['pre_bag','pre_shop','post_shop'], 'pre/post order')
        require(len(names)==len(set(names)) and set(names[3:]) <= {'inspect_bag','refresh_shop'}, 'query order/duplicate')
        b,s = int('inspect_bag' in names),int('refresh_shop' in names)
        require((z['bag_queries'],z['shop_queries'],z['prebag_reads'])==(b,s,1), 'query counts')
        require(math.isclose(z['observation_cost'],.03*(1+b)+.08*s,abs_tol=1e-9), 'cost')
        require(z['requests']==1+len(names), 'HTTP count')
        require(z['start_us'] <= z['dispatch_us'] <= z['end_us'], 'dispatch chronology')
        require(0 <= z['engine_ns']/1000 <= z['http_us']+10 <= z['end_us']-z['start_us']+10, 'timing')
        last = z['start_us']
        for i,f in enumerate(frames):
            require(re.fullmatch('[0-9a-f]{64}', f['png_sha256']) is not None and 0<f['bytes']<=4194304, 'frame metadata')
            require(last<=f['capture_us']<=f['encode_end_us']<=z['end_us'], 'frame chronology')
            require(f['encode_end_us']<=z['dispatch_us'] if i<2 else f['capture_us']>=z['dispatch_us'], 'dispatch/frame chronology')
            last=f['encode_end_us']
    return dict(sessions=8,frames=sum(len(z['frames']) for z in rows),requests=sum(z['requests'] for z in rows),
                decisions=dict(Counter(z['action'] for z in rows)),median_wall_ms=median((z['end_us']-z['start_us'])/1000 for z in rows),
                median_http_ms=median(z['http_us']/1000 for z in rows),report_sha256=sha(run/'report.json'))

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);args=p.parse_args()
    print('SF_GODOT_LIVE_AUDIT: PASS '+json.dumps(audit(args.run),sort_keys=True))
