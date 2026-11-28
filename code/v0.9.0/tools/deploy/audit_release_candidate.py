"""SF-P6-007-A: read-only release evidence audit. No experiment replay."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
BACKUP = ROOT.parent / "Shadowfall_Handoff_Backup"
HEAD = "9f4f0f61de8e8a4e07b291d352c514e7cd801199"
FROZEN = "c7ced5886ea37d7393a5993a6f494b30faecc9aa"
FREEZE = "6f15e0ae32d4ba39c00f4860c5d9b294171e5e6f52dde40aa213f86629e4e5fa"
SOURCES = {'docs/SF-P6-006_B2_ACCEPTANCE.md': 'b9e20e7f2c063c601b1ed41921d5e62424973155302915d3c65610b2572288bf',
 'docs/SF-P6-006_C_ACCEPTANCE.md': '837052c20d6a71f0b0dd40f32af1424af2ecaf5b3459fc0df022d42b1c707279',
 'docs/SF-P6-006_D_ACCEPTANCE.md': '7e1db923c2c8191ab6cbe17a93a95075d7cafb1dd96aafdd647c48a67fd621a8',
 'docs/SF-P6-006_E_ACCEPTANCE.md': '63652feaaa177746c0984b932f09fd9f0e500a2232e1b4126992d1899b95937f',
 'tools/deploy/Dockerfile': 'b358145fdad4935272b3edc7b6dfec3e8eed5a628c53725f68e1f22a3b87ae73',
 'tools/deploy/build_candidate.sh': 'adbf29445d2eea31cc51d36b886b9712003f5de9d50d53df26f1b05d581fa720',
 'tools/deploy/compose.yaml': '2e7fe721c7ba3be6470e2f3034f14859a6ffc88c78429a5a502917cf832a6b35',
 'tools/deploy/performance_candidate.py': '257c1500115dd2501ad7f8e034ba03aff23b38897cc57eea9be7c42ccf86508d',
 'tools/deploy/prepare_snapshot.py': 'a0580f2c23bf2ea4f56831eb3274aad5655fe846ded32be6cd3c06289f3fcc56',
 'tools/deploy/recovery_candidate.py': 'c0a97d13c9609ab2b3146e5a4354ba5cacf61058f964fc22d7a4c0ea30bc8e4e',
 'tools/deploy/replay_candidate.py': '2baa74b643eae54f512c83672a67113bba149b2fa7dd3502e079f15cb9f7a3dd',
 'tools/deploy/replay_parity.py': '499b3327b27e3e7f9a861626ca43a58e1de13d7ab13aff6ab022af281e0151ed',
 'tools/deploy/requirements-linux.txt': 'fd6be27f4716a823b53530bf97bad8be0614f882aec6399eb3dff92946853d13',
 'tools/deploy/sample_linux_resources.py': '8c61034b8c1cad17b155929e0a7639bc08e24ae9bf2df501ea816e1eddfc5127',
 'tools/deploy/verify_snapshot.py': '842284f6fafd3884326722ff09cd78afedc4c335e4add9a4b717d6038127ff01'}
RUNS = {'data/research/deployment_runs/parity_fbdeabd89bed4ac4829407480ab50a12': {'report.json': '7555f8b41e94127c73264657deafef4d15a53cd013a284ba2b19c974b09a6b50',
                                                                           'sessions.csv': 'a107bd81a48c5509903077e22af6b89d627beaaa2cd1a58cde17f929ccec0ec9'},
 'data/research/deployment_runs/perf_8d8680c836df4e429d347996a9775e79': {'groups.jsonl': 'cfa2655ebd404c2ff05a62df52a9d8649dc36786f23c0657ec51280d67217ea9',
                                                                         'linux-sampler.stderr.log': '07090860873f95f234ab14837bb137ec3379388128c614cbedd4e7f28cfeab76',
                                                                         'preflight.json': '6e60ce1743d189e70a1fd788c56bf7b77af456820cf2548d1dff343122d239a5',
                                                                         'report.json': '5b24bc1ab028073f21baab85f8cb6588492f093a07390f8671bc6f0747ef8e2c',
                                                                         'resources.jsonl': '711e1311ab6412e7cb4948eb3f34271b983d0d6ba10ad1be342c7b4d5690436c',
                                                                         'sessions.csv': '1ff6e02ad9d289d6ccc06ec57aab2ed724d2257ff40ff72e0a3d7a9b6b446f5f'},
 'data/research/deployment_runs/recovery_04716c8e95c344daae4532d51305117f': {'events.jsonl': 'd1e661a873f12434f2c4ffa67dde49ffce6aad508c4109e165c52b908f2e5f23',
                                                                             'report.json': 'ac401c048925ad3cee49a76f58b3007d8318a1b66227fc9f1778a73cf1e8885c'},
 'data/research/deployment_runs/smoke_33d45c54fec54ae3a2006fc24e1e7296': {'report.json': '65039eda938ae83a7396adc1b648e66e5aa0732e3b8f285d4a716bde59592727',
                                                                          'sessions.csv': '956b9e180b97660f2a8fac7f5b743f6fa7814ab1fea6692132fab5491ab1106e'},
 'data/research/semantic_load_runs/load_93603941e05e408aa0106b9b09a268f1': {'probes.json': 'd7f090e1947914aaab347acbd215b69c0df68edb8b9a77d92171252d6988cae0',
                                                                            'report.json': 'c82bb54dfbc6af09cd92763654c7834461f1d8b4997e00530b9bc75291f3b0b7',
                                                                            'sessions.csv': '1866e7b05a00bc3537db453e132a355736f961579cece3ed863149925f867dbe'}}
BUILD = {'EVIDENCE_SHA256SUMS': '120a5a321e89ba36f1ec237dca0016412952115337566056386389003c6eca45',
 'base-image.json': '0aaec9f5cc3e3d3d6a95ac570f1426041729467f8c6933dcf9a60adc1a02c754',
 'build.log': 'a3b4389c41c67d4d5825a9766b91c74f8dbd3986915764daa592bc5c394047e0',
 'dpkg-versions.txt': '66735c58bba505134bb87234181269567edc545fc5997629602380fc598d42d6',
 'engine-check.txt': '9a8a347210c16429155bd421753c5761a73cadf7897bff08a7b703b98a9c6b2b',
 'pip-freeze.txt': 'dd4d8a2827b3ae440289a3b11ba57ff4501b6a2d07167f65978a638336cd7d80',
 'runtime-image.json': '2a44c2e7adace316c605663f7d05a0b31ecb3d2181e45447bc8005c7ba330918'}
SNAPSHOT_SHA = "e81a9415d291f97079f119873f5e4be0b1b1427eb6986f406bbc61dae5c6af7f"

def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def check(path, digest):
    require(path.is_file() and sha(path) == digest, f"Missing or changed: {path}")

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args]).decode("utf-8").strip()

def main():
    require(Path.cwd().resolve() == ROOT, "Run from project root")
    require(git("branch", "--show-current") == "engineering/docker-deploy-v0.9.0", "Wrong branch")
    require(git("rev-parse", "HEAD") == HEAD and git("rev-parse", "v0.8.4^{}") == HEAD, "Accepted HEAD/tag changed")
    require(git("rev-parse", "v0.7.2^{}") == FROZEN, "Frozen tag changed")
    require(not git("diff", "HEAD", "--name-only"), "Tracked changes present")
    require(not git("diff", "--cached", "--name-only"), "Unexpected staged changes")
    extra = {"tools/deploy/audit_release_candidate.py", "docs/SF-P6-007_A_ACCEPTANCE.md"}
    untracked = set(git("ls-files", "--others", "--exclude-standard").splitlines())
    require(untracked == set(SOURCES) | extra, f"Unexpected untracked scope: {sorted(untracked ^ (set(SOURCES) | extra))}")
    for name, digest in SOURCES.items():
        check(ROOT / name, digest)
    print(f"SF_RELEASE_SOURCE: PASS files={len(SOURCES)}")

    for path, files in RUNS.items():
        folder = ROOT / path
        for name, digest in files.items():
            check(folder / name, digest)
        require((folder / "COMPLETE").read_text().strip() == files["report.json"], "Bad COMPLETE: " + path)
        print("SF_RELEASE_RUN: PASS", folder.name)
    for name, digest in BUILD.items():
        check(BACKUP / "B2_Evidence" / name, digest)
    print(f"SF_RELEASE_BUILD_EVIDENCE: PASS files={len(BUILD)}")

    snapshot = BACKUP / "deploy_v090_b2"
    check(snapshot / "snapshot.json", SNAPSHOT_SHA)
    require((snapshot / "COMPLETE").read_text().strip() == SNAPSHOT_SHA, "Bad snapshot marker")
    meta = json.loads((snapshot / "snapshot.json").read_bytes())
    require(meta["commit"] == HEAD and meta["frozen_commit"] == FROZEN and meta["freeze_sha256"] == FREEZE, "Snapshot provenance changed")
    require(len(meta["files"]) == 379 and meta["frozen_sources"] == 348, "Snapshot count changed")
    check(snapshot / "accepted.bundle", meta["git_bundle_sha256"])
    for name, digest in meta["files"].items():
        check(snapshot / "tree" / name, digest)
        check(ROOT / name, digest)
    print("SF_RELEASE_SNAPSHOT: PASS files=379")

    freeze = ROOT / "data/research/frozen_semantic_v072/bundle.json"
    check(freeze, FREEZE)
    frozen = json.loads(freeze.read_bytes())
    require(len(frozen["source_sha256"]) == 348, "Frozen source count")
    for name, digest in frozen["source_sha256"].items():
        check(ROOT / name, digest)
    sys.path.insert(0, str(ROOT / "tools/research"))
    import live_semantic
    engine = live_semantic.load_frozen(ROOT)
    require(len(engine.tables) == 160, "Frozen table count")
    print("SF_RELEASE_FROZEN: PASS sources=348 tables=160")

    import httpx
    expected = json.loads((ROOT / "data/research/deployment_runs/perf_8d8680c836df4e429d347996a9775e79/report.json").read_bytes())["post_health"]
    with httpx.Client(trust_env=False, timeout=10) as client:
        for platform, port in (("windows", 8765), ("linux", 8766)):
            response = client.get(f"http://127.0.0.1:{port}/health")
            response.raise_for_status()
            require(response.json() == expected[platform], "Health provenance changed: " + platform)
            print("SF_RELEASE_HEALTH: PASS", platform)
    print("SF_P6_007_A: PASS")

if __name__ == "__main__":
    main()
