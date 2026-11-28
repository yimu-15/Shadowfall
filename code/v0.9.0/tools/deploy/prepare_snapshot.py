"""SF-P6-006-B2: exact-byte, public runtime snapshot; no training or data traversal."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

TAG = 'v0.8.4'
COMMIT = '9f4f0f61de8e8a4e07b291d352c514e7cd801199'
FROZEN = 'c7ced5886ea37d7393a5993a6f494b30faecc9aa'
FREEZE = '6f15e0ae32d4ba39c00f4860c5d9b294171e5e6f52dde40aa213f86629e4e5fa'
API = {'tools/research/semantic_api.py': '325c6c4154722f0f9c04e3ca2dea6c56f9d42ebe35821927a0bd9b06ebd483ed',
       'tools/research/live_semantic.py': '046f7d78008520b5fd11a343d4aae2bfaf277d66e6046d470c12babe8bcbbad7'}


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def git(*args):
    return subprocess.check_output(['git', *args])


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', required=True, type=Path)
    args = ap.parse_args()
    root = Path.cwd().resolve()
    dest = args.output.resolve()
    need(not dest.is_relative_to(root) and not dest.exists(), 'Output must be new and outside repository')
    need(git('rev-parse', 'HEAD').decode().strip() == COMMIT, 'Unexpected HEAD')
    need(git('rev-parse', TAG+'^{}').decode().strip() == COMMIT, 'Unexpected accepted tag')
    need(git('rev-parse', 'v0.7.2^{}').decode().strip() == FROZEN, 'Unexpected frozen tag')
    subprocess.run(['git', 'diff', '--exit-code', TAG, '--'], check=True)
    # Only accepted history is exported; refuse unexpected tracked research data.
    history_data = set(git('log', '--full-history', '--format=', '--name-only', TAG, '--', 'data/').decode('utf-8').splitlines()) - {''}
    need(history_data <= {'data/research/.gdignore'}, 'Unexpected data path in Git history; review before exporting')
    sys.path.insert(0, str(root/'tools/research'))
    import live_semantic as live
    engine = live.load_frozen(root)
    need(len(engine.tables) == 160, 'Frozen table count')
    del engine
    bundle = root/'data/research/frozen_semantic_v072/bundle.json'
    need(sha(bundle) == FREEZE, 'Freeze mismatch')
    frozen = json.loads(bundle.read_bytes())
    tracked = set(git('ls-tree', '-r', '--name-only', '-z', TAG).decode('utf-8').split('\0')) - {''}
    tracked = {x for x in tracked if not x.startswith('data/')}
    need(set(frozen['source_sha256']) <= tracked, 'Frozen paths missing in accepted tag')
    resources = {'data/research/frozen_semantic_v072/'+x for x in ('bundle.json','COMPLETE')}
    resources |= {'data/research/gold_atlas_v056_hotfix01/'+x for x in ('bag.png','bag_check.png','bag_single.png','shop.png','shop_check.png','shop_single.png','COMPLETE')}
    files = sorted(tracked | resources)
    for name in files:
        p = root/name
        need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root), 'Unsafe/missing path: '+name)
    dest.mkdir(parents=True, exist_ok=False)
    tree = dest/'tree'
    tree.mkdir()
    hashes = {}
    for name in files:
        src, dst = root/name, tree/name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)  # byte-for-byte, never Git checkout normalization
        hashes[name] = sha(dst)
        need(hashes[name] == sha(src), 'Copy mismatch: '+name)
    for name, h in {**frozen['source_sha256'], **API}.items():
        need(hashes[name] == h, 'Accepted source mismatch: '+name)
    subprocess.run(['git', 'bundle', 'create', str(dest/'accepted.bundle'), 'refs/tags/v0.7.2', 'refs/tags/v0.8.4'], check=True)
    meta = dict(protocol='sf-p6-006-b2-snapshot-v1', commit=COMMIT, frozen_commit=FROZEN,
                freeze_sha256=FREEZE, frozen_sources=len(frozen['source_sha256']),
                git_bundle_sha256=sha(dest/'accepted.bundle'), files=hashes)
    manifest = dest/'snapshot.json'
    manifest.write_text(json.dumps(meta, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    (dest/'COMPLETE').write_text(sha(manifest)+'\n', encoding='ascii')
    print(f'SF_DEPLOY_SNAPSHOT: PASS files={len(files)} frozen_sources={len(frozen["source_sha256"])} path={dest}')


if __name__ == '__main__':
    main()
