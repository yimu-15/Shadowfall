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

import argparse
import re
import shutil

FINAL_FILES = {'docs/CAREER_PORTFOLIO_V090.md': '01880842f2fc636725a520d5b76098c24eb281c1aec62f8be923c8c081e6c46e',
 'docs/PAPER_HANDOFF_V090.md': 'bbfbbadbeabac039612c50a6396759f2df7eb422e605ca4734e237aee917f411',
 'docs/RELEASE_EVIDENCE_V090.md': 'a14411570dd4c981d2749fd3497d600695f6b01945bdaf21575431280b0ab914',
 'docs/RELEASE_V090.md': '218486fa24e0eab317c0ce46ae3c22c2fb1a3f85f4a9ffc1d7511d21535adcd4',
 'docs/SF-P6-006_B2_ACCEPTANCE.md': 'b9e20e7f2c063c601b1ed41921d5e62424973155302915d3c65610b2572288bf',
 'docs/SF-P6-006_C_ACCEPTANCE.md': '837052c20d6a71f0b0dd40f32af1424af2ecaf5b3459fc0df022d42b1c707279',
 'docs/SF-P6-006_D_ACCEPTANCE.md': '7e1db923c2c8191ab6cbe17a93a95075d7cafb1dd96aafdd647c48a67fd621a8',
 'docs/SF-P6-006_E_ACCEPTANCE.md': '63652feaaa177746c0984b932f09fd9f0e500a2232e1b4126992d1899b95937f',
 'docs/SF-P6-007_A_ACCEPTANCE.md': '2b4723440520319e992ffd2b9e7f24fc052d5f604e8427235dc6a2ee004b9305',
 'docs/SF-P6-007_B2A_ACCEPTANCE.md': '247e88baabd0afd538f88f3bd443d6c88d7625f17d3f6daa074d22de289cc3c8',
 'docs/SF-P6-007_B2B_UI_ACCEPTANCE.md': '2d13f704e2ea0b4d6c8f3119969f6354d67c3be67d8fe0e6638113fe111f7a3e',
 'docs/SF-P6-007_B2B_UI_HOTFIX01.md': '8073d82de6b2a75a32a43560d6e25a6e78e26f6d7f8feef81e1d514f60d0c6dd',
 'docs/SF-P6-007_B2B_UI_HOTFIX02.md': '5b590fdc809878fda3a9895e43552e265b0711e9ed25b3b33aaf9f70f7e26369',
 'tools/deploy/Dockerfile': 'b358145fdad4935272b3edc7b6dfec3e8eed5a628c53725f68e1f22a3b87ae73',
 'tools/deploy/audit_godot_cross_platform.py': 'c121947b75b6ec978e3bb6f2e0ae69ac9f56a052b05f4f4112fc078cf5a1b9a5',
 'tools/deploy/audit_release_candidate.py': 'e0cffa06fb0811f91c93e90ca185698b64488f68f901468aabe1a77a261937d1',
 'tools/deploy/audit_showcase.py': 'b4d2d318fd3f4b9a982802b9126de267f34aa1a7ca175a913b48e204ee130ca9',
 'tools/deploy/audit_showcase_fixed.py': '6106042829367026ac211518cb775dafab3d5c7593e776db8bfdf70e2f74a63f',
 'tools/deploy/build_candidate.sh': 'adbf29445d2eea31cc51d36b886b9712003f5de9d50d53df26f1b05d581fa720',
 'tools/deploy/compose.yaml': '2e7fe721c7ba3be6470e2f3034f14859a6ffc88c78429a5a502917cf832a6b35',
 'tools/deploy/godot_linux_client.gd': 'e221e12a083ece044fd07c160d9b8e4e634d008284d7f627c98d8e1065cfb3c7',
 'tools/deploy/performance_candidate.py': '257c1500115dd2501ad7f8e034ba03aff23b38897cc57eea9be7c42ccf86508d',
 'tools/deploy/prepare_snapshot.py': 'a0580f2c23bf2ea4f56831eb3274aad5655fe846ded32be6cd3c06289f3fcc56',
 'tools/deploy/recovery_candidate.py': 'c0a97d13c9609ab2b3146e5a4354ba5cacf61058f964fc22d7a4c0ea30bc8e4e',
 'tools/deploy/replay_candidate.py': '2baa74b643eae54f512c83672a67113bba149b2fa7dd3502e079f15cb9f7a3dd',
 'tools/deploy/replay_parity.py': '499b3327b27e3e7f9a861626ca43a58e1de13d7ab13aff6ab022af281e0151ed',
 'tools/deploy/requirements-linux.txt': 'fd6be27f4716a823b53530bf97bad8be0614f882aec6399eb3dff92946853d13',
 'tools/deploy/research_live_linux.gd': 'da76784727b66e8ee8131934d34b6f9a120694c7aa2a09ba0e9cbb5f93381b90',
 'tools/deploy/research_showcase.gd': 'bc45a98f8b8888781b4682ff708096f3f925731038bf057c054a908e75fe52c2',
 'tools/deploy/research_showcase_diagnostic.gd': 'a09a7b713c9c0045cb73152bcdbf1b29c12c9e5accad8e8fefdbe2ab36523e48',
 'tools/deploy/research_showcase_fixed.gd': 'b142cef2912076d1d0ca03e318a3e65431ecc45e28488ebf5ba843ba5eb252ea',
 'tools/deploy/sample_linux_resources.py': '8c61034b8c1cad17b155929e0a7639bc08e24ae9bf2df501ea816e1eddfc5127',
 'tools/deploy/verify_snapshot.py': '842284f6fafd3884326722ff09cd78afedc4c335e4add9a4b717d6038127ff01'}
FINAL_SELF = 'tools/deploy/audit_final_v090.py'
UID_ALLOWED = ['tests/active_query_smoke.gd.uid', 'tools/deploy/godot_linux_client.gd.uid', 'tools/deploy/research_live_linux.gd.uid', 'tools/deploy/research_showcase.gd.uid', 'tools/deploy/research_showcase_diagnostic.gd.uid', 'tools/deploy/research_showcase_fixed.gd.uid', 'tools/research/godot_semantic_client.gd.uid', 'tools/research/query_ui.gd.uid', 'tools/research/render_gold_atlas.gd.uid', 'tools/research/test_godot_semantic_client.gd.uid', 'tools/research/test_semantic_holdout_recorder.gd.uid', 'tools/research_active_bidirectional.gd.uid', 'tools/research_active_capture.gd.uid', 'tools/research_active_holdout.gd.uid', 'tools/research_counterfactual.gd.uid', 'tools/research_counterfactual_holdout.gd.uid', 'tools/research_live_game.gd.uid', 'tools/research_multi_action.gd.uid', 'tools/research_semantic_action.gd.uid', 'tools/research_semantic_holdout.gd.uid']

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ui-evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    require(not output.is_relative_to(ROOT) and not output.exists(), "Output must be new and outside repository")
    evidence = args.ui_evidence.resolve()
    require(evidence.is_dir() and evidence.is_relative_to(BACKUP.resolve()), "Use original UI evidence directory under backup")
    require(Path.cwd().resolve() == ROOT, "Run from project root")
    require(git("branch", "--show-current") == "engineering/docker-deploy-v0.9.0", "Wrong branch")
    require(git("rev-parse", "HEAD") == HEAD and git("rev-parse", "v0.8.4^{}") == HEAD, "Accepted HEAD/tag changed")
    require(git("rev-parse", "v0.7.2^{}") == FROZEN, "Frozen tag changed")
    require(not git("diff", "HEAD", "--name-only"), "Tracked changes present")
    require(not git("diff", "--cached", "--name-only"), "Unexpected staged changes")
    extra = {"tools/deploy/audit_release_candidate.py", "docs/SF-P6-007_A_ACCEPTANCE.md"}
    untracked = set(git("ls-files", "--others", "--exclude-standard").splitlines())
    expected_sources = set(FINAL_FILES) | {FINAL_SELF}
    uids = untracked - expected_sources
    require(expected_sources <= untracked and uids <= set(UID_ALLOWED),
            f"Unexpected scope: missing={sorted(expected_sources-untracked)} extra={sorted(uids-set(UID_ALLOWED))}")
    uid_values = set()
    for name in sorted(uids):
        require((ROOT / name[:-4]).is_file(), "UID companion missing: " + name)
        value = (ROOT / name).read_text(encoding="utf-8").strip()
        require(re.fullmatch(r"uid://[a-z0-9]+", value) and value not in uid_values, "Invalid/duplicate generated UID: " + name)
        uid_values.add(value)
    for name, digest in FINAL_FILES.items():
        check(ROOT / name, digest)
    print(f"SF_FINAL_SOURCE_SCOPE: PASS files={len(expected_sources)} uids={len(uids)}")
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
    # Verify additional accepted live records and original UI evidence.
    live_runs = {
        "windows": ("godot_live_runs/run_adf0fde2ad55f9c77de4d91c66ec5578",
                    "3742335dac4d75da3e88c088914dc9a11b531e7737564d59aa23f79b8dd616c4",
                    "40286211e928b776c1c82053dbb14f114a08a344fe83bd232a38b72819755f5f"),
        "linux": ("godot_linux_live_runs/run_154438e86e1cccf196d0713eaba829ad",
                  "08e07ac4eb5c2c501815da3ae74ccb0484ad32fcd9f02208fa2c85398dde5f2c",
                  "2efd148f3e2a3a249e80d92e73a8d916a753c71ab7004fa3f23c53a2f2d516c1"),
    }
    for platform, (rel, report_sha, session_sha) in live_runs.items():
        folder = ROOT / "data/research" / rel
        check(folder / "report.json", report_sha)
        check(folder / "sessions.jsonl", session_sha)
        require((folder / "COMPLETE").read_text().strip() == "sf-p6-003-godot-live-v1", "Live marker changed")
        print("SF_FINAL_LIVE: PASS", platform)
    logs = {
        "windows.log": "61ab32aa78e9dd7dc75160b277ee6f7c58a834b9ee521f5f51080b9e33d8de71",
        "linux.log": "381454a3b34854b1416e800b820b16392f9aa9935486d0545b9c78ab92c64706",
    }
    for name, digest in logs.items():
        check(evidence / name, digest)
    subprocess.run([sys.executable, "-B", str(ROOT/"tools/deploy/audit_showcase_fixed.py"),
                    "--windows-log", str(evidence/"windows.log"),
                    "--linux-log", str(evidence/"linux.log")], cwd=ROOT, check=True)
    print("SF_FINAL_UI: PASS")
    export = ROOT / "exports/release_candidate_20261126-100320"
    player = {
        "Shadowfall.exe": (109268480, "d34d36f3be1a6c49c56525ae86469b92e4f417ddf0b43cf00dd80c385c4b0562"),
        "Shadowfall.pck": (263244, "f6c5a2ea4c0e8848d0f13319a0639040531410f399e8ffafe674099f5018d65f"),
        "PLAYER_GUIDE.md": (1888, "cf2cead20749cc91ae93a7f8c8aebf87e46e0c674849810f7839b380bda22f26"),
    }
    for name, (size, digest) in player.items():
        check(export / name, digest)
        require((export / name).stat().st_size == size, "Player file size changed: "+name)
    print("SF_FINAL_PLAYER: PASS files=3")
    # No changes to repository or original evidence. Write a new external audit receipt.
    manifest = {n: sha(ROOT / n) for n in sorted(untracked)}
    require(not output.exists(), "Output appeared during audit")
    output.mkdir(parents=True, exist_ok=False)
    stage = output / "stage_paths.txt"
    stage.write_bytes(("\n".join(sorted(untracked))+"\n").encode("utf-8"))
    for name in logs:
        shutil.copyfile(evidence / name, output / name)
        check(output / name, logs[name])
    result = {
        "protocol": "sf-p6-007-c-final-v1", "base_commit": HEAD, "frozen_commit": FROZEN,
        "freeze_sha256": FREEZE, "sources": manifest, "historical_runs": RUNS,
        "build_evidence": BUILD, "snapshot_sha256": SNAPSHOT_SHA, "live_runs": live_runs,
        "ui_logs": logs, "ui_original_directory": str(evidence),
        "player_files": player, "stage_paths_sha256": sha(stage),
        "limitations": ["manual full offline playthrough not recorded", "P5 scientific effect sizes not re-audited here",
                        "ONNX microbenchmark inherited, not re-audited here", "raw live PNG bytes not independently re-read"],
    }
    report = output / "report.json"
    report.write_bytes((json.dumps(result, indent=2, sort_keys=True)+"\n").encode("utf-8"))
    (output / "COMPLETE").write_bytes((sha(report)+"\n").encode("ascii"))
    print("SF_FINAL_REPORT:", report)
    print("SF_P6_007_C: PASS")


if __name__ == "__main__":
    main()
