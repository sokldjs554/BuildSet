#!/bin/sh
# The caller supplies an isolated cluster and a role allowed to create databases.
set -eu
db="team_test_$(date +%s)_$$"
copy="team_copy_$(date +%s)_$$"
: "${PGUSER:?Set PGUSER to the schema owner and create team_web separately}"
for name in "$db" "$copy"; do
  createdb "$name"
  psql -d "$name" -1qv ON_ERROR_STOP=1 -f team/schema.sql -f team/grant.sql
done
export TEAM_TEST_DSN="dbname=$db user=team_web" TEAM_RESTORE_DSN="dbname=$copy"
echo "Test databases: $db $copy"
python "$@" -m pytest -q team/check_pg.py
