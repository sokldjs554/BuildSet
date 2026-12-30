#!/usr/bin/env bash
# Disposable CI-only Kubernetes. Never use a developer's kubeconfig.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "$(uname -m)" = x86_64
work=$(mktemp -d "$RUNNER_TEMP/cluster.XXXXXX")
export KUBECONFIG="$work/kubeconfig"
cluster="bs-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
curl --retry 3 -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64 -o "$work/kind"
echo "aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d  $work/kind" | sha256sum --check
chmod +x "$work/kind"
"$work/kind" create cluster --name "$cluster" --wait 120s
trap '"$work/kind" delete cluster --name "$cluster"' EXIT
test "$(kubectl config current-context)" = "kind-$cluster"
kubectl create namespace buildset
image="buildset-workstation:$GITHUB_SHA"
docker build --provenance=false --build-arg "BUILD_SHA=$GITHUB_SHA" -t "$image" .
"$work/kind" load docker-image --name "$cluster" "$image"
source scripts/e18_ci.sh
deploy_e18
probe(){
  kubectl -n buildset rollout status deployment/buildset --timeout=100s
  kubectl -n buildset port-forward service/buildset 17316:80 >"$work/forward" 2>&1 &
  local pid=$!
  curl --retry 10 --retry-delay 1 --retry-connrefused -fsS http://localhost:17316/api/health | grep -F "$GITHUB_SHA"
  curl -fsS -H 'Content-Type: application/json' -d '{"state":{"supply":2.2}}' http://localhost:17316/api/check |
    python -c 'import sys,json; r=json.load(sys.stdin)["voltage_event"]; assert r["events"]==1 and len(r["conflicts"])==4; print(r)'
  python3 - "$image" <<'PYPROBE'
import json, subprocess, sys
from scripts.field_eks import capture, rollout, tunnel
kube=["kubectl","--namespace","buildset"]
rollout(json.loads(capture(*kube,"get","deployment/buildset","-o","json")),sys.argv[1])
with tunnel(kube) as port:
    subprocess.run([sys.executable,"-m","scripts.field_check","service","--port",str(port)],check=True)
PYPROBE
  python3 scripts/e18_probe.py workstation 17316 "$work/kube-w"
  kill "$pid"
  wait "$pid" || true
}
for profile in onprem eks; do
  echo "Testing $profile manifests on kind"
  kubectl kustomize "deploy/$profile" | sed "s|registry.invalid/$profile/buildset:replace-with-commit|$image|" >"$work/$profile.yaml"
  grep -F "image: $image" "$work/$profile.yaml"
  kubectl apply -f "$work/$profile.yaml"
  k patch deployment/buildset --patch-file=deploy/ci-sidecar.yaml
  probe
  kubectl -n buildset rollout restart deployment/buildset
  probe
done
