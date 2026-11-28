#!/usr/bin/env bash
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
BASE="$HOME/shadowfall_deploy"
SRC=/mnt/d/Shadowfall_Handoff_Backup/deploy_v090_b2
RUN="$BASE/b2_candidate"
WHEELS="$BASE/wheelhouse"
CLI="$BASE/docker-cli"
mkdir -p "$CLI"
docker_cmd() { sudo docker --config "$CLI" "$@"; }
[[ ! -e "$RUN" ]] || { echo "Candidate already exists: $RUN; preserve it and report" >&2; exit 1; }
python3 "$HERE/verify_snapshot.py" "$SRC"
(cd "$WHEELS"; sha256sum -c SHA256SUMS; [[ $(find . -maxdepth 1 -name '*.whl' | wc -l) -eq 25 ]])
mkdir "$RUN"
cp -a "$SRC" "$RUN/snapshot"
python3 "$HERE/verify_snapshot.py" "$RUN/snapshot"
PROJECT="$RUN/snapshot/tree"
git -C "$PROJECT" init --initial-branch=deployment-snapshot
# Fetch only the two accepted tags. No checkout; preserve original Windows file bytes.
git -C "$PROJECT" fetch --no-tags "$RUN/snapshot/accepted.bundle" refs/tags/v0.7.2:refs/tags/v0.7.2 refs/tags/v0.8.4:refs/tags/v0.8.4
git -C "$PROJECT" update-ref refs/heads/deployment-snapshot 9f4f0f61de8e8a4e07b291d352c514e7cd801199
[[ $(git -C "$PROJECT" rev-parse 'v0.7.2^{}') == c7ced5886ea37d7393a5993a6f494b30faecc9aa ]]
[[ $(git -C "$PROJECT" rev-parse 'HEAD') == 9f4f0f61de8e8a4e07b291d352c514e7cd801199 ]]
git -C "$PROJECT" merge-base --is-ancestor 'v0.7.2^{}' HEAD
# Bind the exact pulled base, not the mutable tag.
BASE_IMAGE=$(docker_cmd image inspect python:3.11.9-slim-bookworm --format '{{index .RepoDigests 0}}')
[[ "$BASE_IMAGE" == *@sha256:* ]]
docker_cmd image inspect "$BASE_IMAGE" > "$RUN/base-image.json"
docker_cmd run --rm --pull=never --platform linux/amd64 "$BASE_IMAGE" python --version | tee "$RUN/base-python.txt"
grep -Fx 'Python 3.11.9' "$RUN/base-python.txt"
CTX="$RUN/build-context"
mkdir "$CTX"
cp "$HERE/Dockerfile" "$HERE/requirements-linux.txt" "$CTX/"
mkdir "$CTX/wheelhouse"
cp "$WHEELS/"*.whl "$WHEELS/SHA256SUMS" "$CTX/wheelhouse/"
(cd "$CTX/wheelhouse"; sha256sum -c SHA256SUMS)
IMAGE=shadowfall-semantic-runtime:0.9.0-b2
if docker_cmd image inspect "$IMAGE" >/dev/null 2>&1; then echo 'Image tag already exists; stop to preserve evidence' >&2; exit 1; fi
# Host networking is used only for fetching Debian Git packages during build.
PROXY=http://127.0.0.1:7897
docker_cmd build --platform linux/amd64 --network host --pull=false --progress plain \
  --build-arg "BASE_IMAGE=$BASE_IMAGE" --build-arg "HTTP_PROXY=$PROXY" --build-arg "HTTPS_PROXY=$PROXY" \
  --build-arg "http_proxy=$PROXY" --build-arg "https_proxy=$PROXY" \
  -t "$IMAGE" "$CTX" 2>&1 | tee "$RUN/build.log"
docker_cmd image inspect "$IMAGE" > "$RUN/runtime-image.json"
# Run full original loader in isolated Linux container, before exposing HTTP.
docker_cmd run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" --mount "type=bind,src=$PROJECT,dst=/app/project,readonly" \
  "$IMAGE" python -B -c 'import sys; from pathlib import Path; sys.path.insert(0,"tools/research"); import live_semantic as live; e=live.load_frozen(Path.cwd()); assert len(e.tables)==160; print("SF_LINUX_FROZEN_ENGINE: PASS tables=160")' | tee "$RUN/engine-check.txt"
docker_cmd run --rm --network none "$IMAGE" cat /opt/shadowfall/pip-freeze.txt > "$RUN/pip-freeze.txt"
docker_cmd run --rm --network none "$IMAGE" cat /opt/shadowfall/dpkg-versions.txt > "$RUN/dpkg-versions.txt"
printf 'SF_IMAGE=%s\nSF_PROJECT=%s\nSF_UID=%s\nSF_GID=%s\n' "$IMAGE" "$PROJECT" "$(id -u)" "$(id -g)" > "$RUN/compose.env"
cp "$HERE/compose.yaml" "$RUN/compose.yaml"
sha256sum "$RUN/base-image.json" "$RUN/runtime-image.json" "$RUN/build.log" "$RUN/engine-check.txt" "$RUN/pip-freeze.txt" "$RUN/dpkg-versions.txt" > "$RUN/EVIDENCE_SHA256SUMS"
echo "SF_DEPLOY_BUILD: PASS path=$RUN"
