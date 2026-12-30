# Sourced by cluster-smoke.sh inside its disposable cluster only.
export BUILD_SHA="$GITHUB_SHA" BUILDSET_PORT=17317
export PG_TEST_ADMIN=$(openssl rand -hex 24) PG_TEST_PASS=$(openssl rand -hex 24)
export TEST_INVITE=$(openssl rand -hex 32)
export TEST_OWNER_HASH=$(printf %s "$TEST_INVITE" | sha256sum | cut -d' ' -f1)
stack=(docker compose -p "e18-$GITHUB_RUN_ID" -f compose.yaml -f deploy/rag-compose.yaml -f deploy/ci-compose.yaml)
dbinit(){
  printf "CREATE ROLE team_web LOGIN PASSWORD '%s';\n" "$PG_TEST_PASS"
  cat team/schema.sql team/grant.sql
}
k(){ kubectl -n buildset "$@"; }
deploy_e18(){
  bash scripts/prepare_llm.sh "$work/model"
  docker build --provenance=false -f deploy/Dockerfile.inference -t buildset-qwen:ci "$work/model"
  docker build --provenance=false -f deploy/Dockerfile.team --build-arg WORKSTATION="$image" -t "buildset-team:$BUILD_SHA" .
  "${stack[@]}" up --no-build -d --wait db workstation inference
  dbinit | "${stack[@]}" exec -T db psql -q1 -U postgres -v ON_ERROR_STOP=1
  "${stack[@]}" up --no-build -d --wait team
  for stage in initial recreated; do
    if [[ $stage = recreated ]]; then
      "${stack[@]}" up --no-build --force-recreate -d --wait db
      "${stack[@]}" up --no-build --force-recreate -d --wait workstation team
    fi
    python3 scripts/e18_probe.py workstation 17317 "$work/docker-w"
    python3 scripts/e18_probe.py team 17318 "$work/docker-t"
  done
  python3 scripts/e18_probe.py questions 17317 "$work/docker-w"
  # Recompute the E18 aggregate from public reference outputs in the running team image.
  "${stack[@]}" run --rm --no-deps -T \
    -v "$PWD/scripts/board_suite.py:/app/scripts/board_suite.py:ro" \
    -v "$PWD/team/evaluate.py:/app/team/evaluate.py:ro" \
    -v "$PWD/data/board-suite.json:/app/data/board-suite.json:ro" \
    -v "$PWD/final/e18-trials.json:/app/trials.json:ro" team python - <<'PYTEST'
import json
from team.evaluate import measure
result = measure(json.load(open("team/catalog.json")), json.load(open("/app/trials.json")))
stats = result["stats"]
assert [stats[x] for x in ["nodes","edges","checked","covered","pass","fail","unknown"]] == [33942,63962,11944,18,43,4,39]
assert result["matched"] == len(result["trials"]) == 58
assert result["controlled"] == dict(TP=47,TN=47,FP=0,FN=0)
print("PASS · E18 reference aggregates, 47 boards, 58 recorded trials")
PYTEST
  for db in bs_tests bs_restore; do
    "${stack[@]}" exec -T db createdb -U postgres "$db"
    cat team/schema.sql team/grant.sql | "${stack[@]}" exec -T db psql -q1 -U postgres -d "$db" -v ON_ERROR_STOP=1
  done
  export TEAM_TEST_DSN="postgresql://team_web:$PG_TEST_PASS@db/bs_tests"
  export TEAM_RESTORE_DSN="postgresql://postgres:$PG_TEST_ADMIN@db/bs_restore"
  "${stack[@]}" run --rm --no-deps -T -e TEAM_TEST_DSN -e TEAM_RESTORE_DSN -v "$PWD/team/check_pg.py:/app/team/check_pg.py:ro" team sh -ec '
    python -m pip install --no-cache-dir -t /tmp/testdeps pytest==8.4.2 httpx==0.28.1 >/dev/null
    PYTHONPATH=/tmp/testdeps python -m pytest -p no:cacheprovider -q team/check_pg.py'
  "${stack[@]}" down --volumes
  "$work/kind" load docker-image --name "$cluster" buildset-qwen:ci "buildset-team:$BUILD_SHA"
  umask 077
  printf %s "$PG_TEST_ADMIN" > "$work/pg.pass"
  k create secret generic pg-test --from-file=POSTGRES_PASSWORD="$work/pg.pass"
  printf 'TEAM_LOCAL=1\nTEAM_DSN=postgresql://team_web:%s@pg/postgres\nTEAM_OWNER_HASH=%s\n' "$PG_TEST_PASS" "$TEST_OWNER_HASH" > "$work/team.env"
  k create secret generic team-test --from-env-file="$work/team.env"
  sed "s|buildset-team:ci|buildset-team:$BUILD_SHA|" deploy/ci-team.yaml | k apply -f -
  k rollout status deploy/pg --timeout=120s
  dbinit | k exec -i deployment/pg -- psql -q1 -U postgres -v ON_ERROR_STOP=1
  for stage in initial restarted; do
    if [[ $stage = restarted ]]; then
      k rollout restart deploy/pg
      k rollout status deploy/pg --timeout=120s
      k rollout restart deploy/team
    fi
    k rollout status deploy/team --timeout=120s
    # Use the active pod explicitly. A background shell function would leave
    # kubectl forwarding to a terminating pod when the function is killed.
    local pod
    pod=$(k get pods -l app=team --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
    k wait --for=condition=Ready "pod/$pod" --timeout=60s
    kubectl -n buildset port-forward --address=127.0.0.1 "pod/$pod" 17318:3000 >"$work/team-forward" 2>&1 &
    local pid=$!
    curl --retry 8 --retry-all-errors --retry-delay 1 -fsS http://127.0.0.1:17318/ready | grep '"ready":true'
    python3 scripts/e18_probe.py team 17318 "$work/kube-t"
    kill "$pid"
    wait "$pid" || true
  done
}
