#!/usr/bin/env bash
# Report the site's health to CloudWatch every five minutes. The alarms are in
# deploy/terraform/alarms.tf; no report at all also raises one.
. "$(dirname "$0")/lib.sh"

[ -s "$SECRETS" ] || fetch_secrets
up=0
if site_answers && compose "$(running_version)" exec -T api curl -sf http://127.0.0.1:8000/readyz >/dev/null; then up=1; fi
metric SiteUp $up
metric DiskUsedPercent "$(df --output=pcent / | tail -1 | tr -dc 0-9)"
metric MemoryAvailablePercent "$(awk '/MemTotal/{t=$2} /MemAvailable/{a=$2} END{printf "%d", a*100/t}' /proc/meminfo)"
