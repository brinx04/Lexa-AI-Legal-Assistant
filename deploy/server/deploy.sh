#!/usr/bin/env bash
# Start a version, check it, and go back to the previous one if it doesn't work.
#   deploy.sh <commit>
# Run by the lexa-deploy SSM document, which has already unpacked the release.
. "$(dirname "$0")/lib.sh"

version=${1:?usage: deploy.sh <commit>}
[[ $version =~ ^[0-9a-f]{40}$ ]] || { echo "not a full commit hash: $version" >&2; exit 2; }
mkdir -p "$STATE"
exec 9>"$STATE/deploy.lock"
flock -n 9 || { echo "another deployment is running" >&2; exit 1; }

previous=$(running_version)

start() {
  compose "$1" up -d --wait --wait-timeout "${WAIT_SECONDS:-240}" --remove-orphans || return 1
  # The first certificate can take a moment.
  for _ in $(seq 1 "${SITE_TRIES:-20}"); do
    if site_answers; then return 0; fi
    sleep 3
  done
  log "https://$DOMAIN does not answer"
  return 1
}

log "deploying $version (running: ${previous:-nothing})"
fetch_secrets
compose "$version" pull --quiet

if [ -n "$previous" ]; then
  # Migrations run when the new API starts, so keep a copy from just before.
  "$HERE/backup.sh" before-deploy
fi

if start "$version"; then
  echo "$version" >"$STATE/version"
  if [ -z "${SKIP_SYSTEMD:-}" ]; then
    ln -sfn "$STATE/releases/$version" "$STATE/current"
    install -m 644 "$HERE"/systemd/* /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable --now lexa-backup.timer lexa-monitor.timer
  fi
  # Keep the running version and the one before it.
  find "$STATE/releases" -mindepth 1 -maxdepth 1 ! -name "$version" ! -name "${previous:-none}" -exec rm -rf {} + 2>/dev/null || true
  # Only this application's own release images, never anything else on the machine.
  docker image ls --format '{{.Repository}}:{{.Tag}}' | grep -E "^$IMAGE_PREFIX/(backend|frontend):[0-9a-f]{40}$" |
    grep -vE ":($version|${previous:-none})$" | xargs -r docker image rm >/dev/null || true
  log "running $version"
  exit 0
fi

log "$version failed; its last log lines:"
compose "$version" logs --tail 30 api worker frontend 2>&1 || true
if [ -n "$previous" ] && [ "$previous" != "$version" ]; then
  log "going back to $previous"
  # Migrations only ever add, so the older code runs on the newer schema.
  if start "$previous"; then log "running $previous again"; else log "THE ROLLBACK FAILED TOO"; fi
fi
exit 1
