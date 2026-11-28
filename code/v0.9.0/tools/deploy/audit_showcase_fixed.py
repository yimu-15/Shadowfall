"""Read-only presentation regression. Compare logged frame hashes, not raw PNG files."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFS = {
    'windows': ('godot_live_runs/run_adf0fde2ad55f9c77de4d91c66ec5578', '3742335dac4d75da3e88c088914dc9a11b531e7737564d59aa23f79b8dd616c4'),
    'linux': ('godot_linux_live_runs/run_154438e86e1cccf196d0713eaba829ad', '08e07ac4eb5c2c501815da3ae74ccb0484ad32fcd9f02208fa2c85398dde5f2c'),
}
FIELDS = ('action', 'actual', 'dispatch_count', 'context', 'bag_queries', 'shop_queries', 'prebag_reads', 'observation_cost', 'requests')


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_log(path):
    data = path.read_bytes()
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16')
    return data.decode('utf-8-sig', errors='strict')


def compare(reference, rows, seen):
    need(len(reference) == len(rows) == 8, 'expected eight rows')
    old = {(r['kind'], r['layout']): r for r in reference}
    new = {(r['kind'], r['layout']): r for r in rows}
    need(len(old) == len(new) == 8 and old.keys() == new.keys(), 'case identities')
    frames = 0
    for key, r in new.items():
        p = old[key]
        need(re.fullmatch(r'[a-f0-9]{32}', r['session_id']) and r['session_id'] not in seen, f'{key}: reused or invalid session')
        seen.add(r['session_id'])
        need(all(p[k] == r[k] for k in FIELDS), f'{key}: behavior mismatch')
        need([(f['frame'],f['bytes'],f['png_sha256']) for f in p['frames']] == [(f['frame'],f['bytes'],f['png_sha256']) for f in r['frames']], f'{key}: RGB mismatch')
        need(0 <= r['engine_ns']/1000 <= r['http_us']+10 <= r['end_us']-r['start_us']+10, f'{key}: timing')
        need(r['start_us'] <= r['dispatch_us'] <= r['end_us'], f'{key}: dispatch timing')
        last = r['start_us']
        for i,f in enumerate(r['frames']):
            need(last <= f['capture_us'] <= f['encode_end_us'] <= r['end_us'], f'{key}: frame timing')
            need(f['encode_end_us'] <= r['dispatch_us'] if i < 2 else f['capture_us'] >= r['dispatch_us'], f'{key}: frame/dispatch timing')
            last = f['encode_end_us']
        frames += len(r['frames'])
    return frames


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--windows-log', type=Path, required=True)
    ap.add_argument('--linux-log', type=Path, required=True)
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT/'tools/research'))
    from audit_godot_live import audit
    refs = {}
    for platform, (rel, digest) in REFS.items():
        run = ROOT/'data/research'/rel
        need(sha(run/'report.json') == digest, 'reference report fingerprint: '+platform)
        audit(run)
        refs[platform] = [json.loads(s) for s in (run/'sessions.jsonl').read_text(encoding='utf-8').splitlines() if s.strip()]
    seen = {r['session_id'] for rows in refs.values() for r in rows}
    need(len(seen) == 16, 'reference IDs')
    evidence = {}
    for platform, path in [('windows', a.windows_log), ('linux', a.linux_log)]:
        log = read_log(path)
        need(log.count('SF_SHOWCASE_READY backend='+platform+' native=true') == 1, 'native ready marker: '+platform)
        need(log.count('SF_SHOWCASE_UI: PASS backend='+platform+' sessions=8') == 1, 'pass marker: '+platform)
        need(not re.search(r'SCRIPT ERROR|SF_GODOT_LIVE_ERROR|\bERROR:', log), 'runtime error: '+platform)
        stages = [line.removeprefix('SF_SHOWCASE_GEOMETRY: PASS stage=') for line in log.splitlines() if line.startswith('SF_SHOWCASE_GEOMETRY: PASS stage=')]
        expected_stages = {'startup'} | {f'before_{kind}_{layout}' for kind, layout in [(r['kind'], r['layout']) for r in refs[platform]]}
        need(len(stages) == 9 and set(stages) == expected_stages, 'geometry checks: '+platform)
        need('SF_SHOWCASE_GEOMETRY_FAIL' not in log, 'geometry failure: '+platform)
        rows = [json.loads(line.split('SF_SHOWCASE_CASE ',1)[1]) for line in log.splitlines() if line.startswith('SF_SHOWCASE_CASE ')]
        frames = compare(refs[platform], rows, seen)
        need(frames == 32, 'frame count: '+platform)
        evidence[platform] = {'rows': len(rows), 'frames': frames, 'log_sha256': sha(path)}
        print(f'SF_SHOWCASE_PARITY: PASS {platform} pairs=8 frames=32')
    print(json.dumps({'evidence': evidence, 'showcase_source_sha256': sha(ROOT/'tools/deploy/research_showcase_fixed.gd'), 'audit_source_sha256': sha(Path(__file__))}, indent=2))
    print('SF_SHOWCASE_AUDIT: PASS pairs=16 frames=64')


if __name__ == '__main__':
    main()
