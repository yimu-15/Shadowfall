"""Validate exact staged files and Git bundle before materialization."""
import hashlib
import json
from pathlib import Path
import sys


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    base = Path(sys.argv[1]).resolve()
    meta_path = base/'snapshot.json'
    if (base/'COMPLETE').read_text().strip() != sha(meta_path):
        raise ValueError('Snapshot marker mismatch')
    meta = json.loads(meta_path.read_bytes())
    if meta['protocol'] != 'sf-p6-006-b2-snapshot-v1' or meta['commit'] != '9f4f0f61de8e8a4e07b291d352c514e7cd801199' or meta['freeze_sha256'] != '6f15e0ae32d4ba39c00f4860c5d9b294171e5e6f52dde40aa213f86629e4e5fa':
        raise ValueError('Snapshot provenance')
    tree = base/'tree'
    actual = {p.relative_to(tree).as_posix() for p in tree.rglob('*') if p.is_file()}
    if actual != set(meta['files']):
        raise ValueError('Snapshot file list mismatch')
    for name, digest in meta['files'].items():
        p = tree/name
        if p.is_symlink() or not p.resolve().is_relative_to(tree) or sha(p) != digest:
            raise ValueError('Snapshot file mismatch: '+name)
    if sha(base/'accepted.bundle') != meta['git_bundle_sha256']:
        raise ValueError('Git bundle mismatch')
    print('SF_DEPLOY_COPY: PASS files='+str(len(actual)))


if __name__ == '__main__':
    main()
