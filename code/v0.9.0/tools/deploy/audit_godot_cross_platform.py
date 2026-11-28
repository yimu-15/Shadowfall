"""Read-only Godot real-rendered cross-platform audit; no private data."""
import argparse, hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CHECKS = {'tools/research_live_game.gd': '7947d37a1a8e5525cb0e211c3fd56ddd4c1e8b178ef969a3c67a18c02a1ef1f6', 'tools/research/godot_semantic_client.gd': '08e8a49902c625c51c40a8f1dd3d57e4020c974da4028bf9979dd862778d32e1', 'tools/research/audit_godot_live.py': 'e238190af1f7f1da08e2c84e524299ab82fcb5500c18a9829b7ad2dc49c8df54', 'tools/deploy/godot_linux_client.gd': 'e221e12a083ece044fd07c160d9b8e4e634d008284d7f627c98d8e1065cfb3c7', 'tools/deploy/research_live_linux.gd': 'da76784727b66e8ee8131934d34b6f9a120694c7aa2a09ba0e9cbb5f93381b90'}
WIN = ROOT / 'data/research/godot_live_runs/run_adf0fde2ad55f9c77de4d91c66ec5578'
WIN_REPORT = '3742335dac4d75da3e88c088914dc9a11b531e7737564d59aa23f79b8dd616c4'

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--linux-run', type=Path)
    args = parser.parse_args()
    for name, digest in CHECKS.items():
        require(sha(ROOT/name)==digest, 'Source fingerprint mismatch: '+name)
    require(sha(WIN/'report.json')==WIN_REPORT, 'Windows reference report changed')
    sys.path.insert(0,str(ROOT/'tools/research'))
    from audit_godot_live import audit
    w = audit(WIN)
    print('SF_GODOT_DUAL_PREFLIGHT: PASS')
    if args.preflight:
        return
    require(args.linux_run is not None, 'Supply --linux-run')
    linux = args.linux_run.resolve()
    require(linux.parent == (ROOT/'data/research/godot_linux_live_runs').resolve(), 'Wrong Linux run directory')
    l = audit(linux)
    report = json.loads((linux/'report.json').read_bytes())
    require(report.get('endpoint')=='http://127.0.0.1:8766', 'Wrong endpoint')
    def rows(folder):
        return {(r['kind'],r['layout']):r for r in map(json.loads,(folder/'sessions.jsonl').read_text(encoding='utf-8').splitlines())}
    a,b=rows(WIN),rows(linux)
    require(a.keys()==b.keys() and len(a)==8,'Pair identities')
    require(len({r['session_id'] for r in list(a.values())+list(b.values())})==16,'Repeated session ID')
    fields=('action','actual','dispatch_count','bag_queries','shop_queries','prebag_reads','observation_cost')
    matched=[]
    for k in sorted(a):
        x,y=a[k],b[k]
        path=lambda r:[f['frame'] for f in r['frames']]
        hashes=lambda r:[f['png_sha256'] for f in r['frames']]
        matched.append(dict(kind=k[0],layout=k[1],decision_equal=x['action']==y['action'],behavior_equal=all(x[f]==y[f] for f in fields) and path(x)==path(y),png_equal=hashes(x)==hashes(y)))
    result=dict(windows=w,linux=l,pairs=matched,behavior_matches=sum(p['behavior_equal'] for p in matched),png_matches=sum(p['png_equal'] for p in matched))
    print(json.dumps(result,indent=2))
    require(result['behavior_matches']==8,'Live behavior mismatch; preserve records')
    print('SF_GODOT_DUAL_BEHAVIOR: PASS pairs=8')
    if result['png_matches']==8:
        print('SF_GODOT_DUAL_RGB: PASS pairs=8')
    else:
        print('SF_GODOT_DUAL_RGB: DIFFERENT; not byte-identical input parity')

if __name__=='__main__':
    main()
