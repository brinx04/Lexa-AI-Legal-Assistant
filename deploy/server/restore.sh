#!/usr/bin/env bash
# Prove that a backup works, or bring it back.
#   restore.sh [key]             restore into a scratch database, compare row counts, remove it
#   restore.sh <key> --replace   replace the live database (a copy of it is saved first)
# Without a key, the newest nightly backup is used.
. "$(dirname "$0")/lib.sh"

key=${1:-}
if [ -z "$key" ]; then
  key=nightly/$(aws s3 ls "s3://$BACKUP_BUCKET/nightly/" | awk '{print $NF}' | sort | tail -1)
fi
[ -s "$SECRETS" ] || fetch_secrets
version=$(running_version)
file=$(mktemp)
trap 'rm -f "$file"' EXIT
aws s3 cp --only-show-errors "s3://$BACKUP_BUCKET/$key" "$file"

psql_() { compose "$version" exec -T postgres psql -U lexa -v ON_ERROR_STOP=1 -qtA "$@"; }
counts() { # one line per table, for the tables that hold people's data
  for t in documents source_segments analysis_runs findings evidence chat_history; do
    echo "$t $(psql_ -d "$1" -c "select count(*) from $t")"
  done
}
load() {
  psql_ -d postgres -c "drop database if exists $1" -c "create database $1"
  compose "$version" exec -T postgres pg_restore -U lexa -d "$1" --no-owner --exit-on-error <"$file"
}

log "restoring $key"
if [ "${2:-}" = --replace ]; then
  "$HERE/backup.sh" before-restore
  load lexa_restored
  compose "$version" stop api worker
  psql_ -d postgres -c "alter database lexa rename to lexa_replaced_$(date -u +%s)" -c "alter database lexa_restored rename to lexa"
  compose "$version" up -d --wait api worker
  counts lexa
  log "restored; the old database is still there as lexa_replaced_…"
else
  load lexa_restore_test
  paste -d' ' <(counts lexa_restore_test) <(counts lexa | cut -d' ' -f2) | awk 'BEGIN{print "table backup live"} {print}' | column -t
  psql_ -d postgres -c "drop database lexa_restore_test"
  log "the backup is readable"
fi
