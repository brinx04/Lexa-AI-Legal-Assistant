#!/usr/bin/env bash
# Copy the database to S3.   backup.sh [nightly|before-deploy]
# Vectors aren't included: Ask Lexa falls back to keyword search without them.
. "$(dirname "$0")/lib.sh"

kind=${1:-nightly}
[ -s "$SECRETS" ] || fetch_secrets # /run is empty after a reboot
version=$(running_version)
file=$(mktemp)
trap 'rm -f "$file"' EXIT

compose "$version" exec -T postgres pg_dump -U lexa -d lexa --format=custom >"$file"
# An empty or cut-off dump must not count as a backup.
contents=$(compose "$version" exec -T postgres pg_restore --list <"$file")
grep -q "TABLE DATA public documents" <<<"$contents"

key="$kind/$(date -u +%Y-%m-%dT%H%M%SZ).dump"
aws s3 cp --only-show-errors "$file" "s3://$BACKUP_BUCKET/$key"
metric BackupSucceeded 1
log "saved $key ($(stat -c %s "$file") bytes)"
