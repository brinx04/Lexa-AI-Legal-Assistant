#!/usr/bin/env bash
# Start one freshly built image on its own and check that it answers.
# Usage: smoke.sh <backend|frontend|notifier> <image>
set -euo pipefail
service=$1 image=$2 name="lexa-smoke-$1"

case $service in
  backend)
    port=8000
    args=(-e POSTGRES_PASSWORD=x -e REDIS_PASSWORD=x -e GEMINI_API_KEY=x -e KAFKA_ENABLED=false -e OTEL_ENABLED=false)
    # Skips migrations: this checks the image, not the database.
    cmd=(uvicorn app.main:app --host 0.0.0.0 --port 8000) path=/healthz ;;
  frontend)
    port=3000 args=(-e NEXTAUTH_SECRET=smoke -e NEXTAUTH_URL=http://localhost:3000) cmd=() path=/signin ;;
  notifier)
    port=8090 args=(-e KAFKA_BOOTSTRAP_SERVERS=localhost:1) cmd=() path=/healthz ;;
  *) echo "unknown service: $service" >&2; exit 2 ;;
esac

trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$name" -p "127.0.0.1::$port" "${args[@]}" "$image" ${cmd[@]+"${cmd[@]}"} >/dev/null
host=$(docker port "$name" "$port" | head -1)

for _ in $(seq 1 40); do
  if curl -fsS -o /dev/null "http://$host$path" 2>/dev/null; then
    echo "$service answers on $path"
    exit 0
  fi
  sleep 1
done
echo "$service did not answer on $path" >&2
docker logs "$name" >&2
exit 1
