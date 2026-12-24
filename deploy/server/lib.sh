# shellcheck shell=bash
# Shared by the server scripts. Source it; don't run it.
#
# /etc/lexa/config   not secret, written by Terraform: DOMAIN, AWS_REGION, BACKUP_BUCKET, IMAGE_PREFIX
# /run/lexa.env      secrets from SSM Parameter Store, in memory only
# /opt/lexa/version  the version now running
set -euo pipefail
umask 077

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
STATE=${LEXA_STATE:-/opt/lexa}
CONFIG=${LEXA_CONFIG:-/etc/lexa/config}
SECRETS=${LEXA_SECRETS:-/run/lexa.env}
REQUIRED="POSTGRES_PASSWORD REDIS_PASSWORD GEMINI_API_KEY LEXA_SECRET_API_KEY NEXTAUTH_SECRET GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET"

set -a
# shellcheck source=/dev/null
. "$CONFIG"
set +a
export AWS_DEFAULT_REGION=$AWS_REGION

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

fetch_secrets() {
  local json name
  json=$(aws ssm get-parameters-by-path --path /lexa/prod --with-decryption --output json)
  for name in $REQUIRED; do
    jq -e --arg n "/lexa/prod/$name" 'any(.Parameters[]; .Name == $n)' <<<"$json" >/dev/null ||
      { log "missing from Parameter Store: /lexa/prod/$name"; return 1; }
  done
  # Single quotes, so that Compose takes the value literally.
  jq -r '.Parameters[] | "\(.Name | split("/") | last)='"'"'\(.Value)'"'"'"' <<<"$json" >"$SECRETS"
}

# compose <version> <arguments…>
compose() {
  local version=$1
  shift
  VERSION=$version docker compose --env-file "$SECRETS" -f "$(release_dir "$version")/compose.yml" "$@"
}

release_dir() {
  local dir=$STATE/releases/$1/deploy/server
  if [ -d "$dir" ]; then echo "$dir"; else echo "$HERE"; fi
}

running_version() { cat "$STATE/version" 2>/dev/null || true; }

metric() { # metric <name> <value>
  aws cloudwatch put-metric-data --namespace Lexa --metric-name "$1" --value "$2"
}

# The site as a visitor reaches it, through Caddy and HTTPS.
site_answers() {
  # shellcheck disable=SC2086 # several options, so it must split
  curl -fsS ${CURL_OPTIONS:-} --max-time 10 -o /dev/null "https://$DOMAIN${HTTPS_SUFFIX:-}/sample/offer"
}
