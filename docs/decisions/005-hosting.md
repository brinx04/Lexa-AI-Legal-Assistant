# 5. Where and how Lexa runs

**Status (2026-12-25): the AWS setup was tested on a simulated server, not deployed.** Running it costs money. A demo with sample
readings only is live on Vercel's free plan: https://lexa-ai-legal-assistant.vercel.app/

**Needs.** A page that is always up for a visitor, HTTPS, a database that isn't lost, and a bill of about $25 a month.
Traffic is a few people a day.

**Options** (Mumbai list prices, 2026-12-24)
- Managed containers and databases (ECS Fargate, RDS, ElastiCache, a load balancer). The least to look after, but the load
  balancer and a small database alone cost more than the whole budget.
- Kubernetes (EKS). The control plane costs about $73 a month before any server. The repository had
  manifests described as tested; on a fresh `kind` cluster (2026-12-24) the API and workers never started, because they need a
  volume shared for writing. They were removed.
- One server with Docker Compose: t4g.medium, 30 GB of disk and a fixed address, $22.74 a month.
- Lightsail 4 GB: similar price at $24, but without the server role that lets us avoid storing AWS keys.

**Choice.** One ARM server. Terraform creates it, Compose runs it, and Caddy handles HTTPS.

- **No SSH and no stored AWS keys.** GitHub exchanges its own login token for a short AWS session that can run one
  document on one server, with a commit hash as its only input.
- **Secrets** live in SSM Parameter Store, are written to a file in memory, and never pass through Terraform or GitHub.
- **A deployment proves itself.** The script waits for health checks, then requests a page over HTTPS. If either fails it
  starts the previous version again, and the workflow fails. A backup is made first.
- **Alarms include silence.** The server reports its own health, so a dead server raises the alarm too.
- **CPU credits are set to "standard".** The default would quietly charge extra for long CPU use.

**What doesn't run in production:** Kafka and the notifier (500 MB of memory to replace a 10-second refresh for a handful
of users), and Prometheus, Grafana and Jaeger. They remain in the development stack.

**Trade-offs.** One server is one point of failure: a crash means minutes offline, and losing the disk means losing up to a
day of data. A deployment interrupts the site for about five seconds (measured). The first thing to change with real users would be moving
Postgres to RDS.
