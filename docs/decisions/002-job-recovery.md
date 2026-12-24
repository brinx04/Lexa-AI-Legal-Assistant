# 2. Recovering work when a worker dies

**Problem.** With `task_acks_late` alone, killing the job process lost the message for good, and killing the whole worker
left it unacknowledged in Redis for the default hour. Either way the document stayed "processing", and "Read again"
refused to run.

**Options**
- Celery settings only: `task_reject_on_worker_lost` plus a shorter visibility timeout. Little code, but the timeout must
  be longer than the slowest job, so recovery is slow. A shorter one runs live jobs twice. It has no attempt limit, so a
  file that crashes the worker loops forever. It also can't help if Redis loses the message.
- A different broker (SQS, RabbitMQ). Better redelivery, but another service to run, and duplicates still need handling.
- Keep the state in Postgres: a lease per document, renewed while a worker is alive, and a sweep that queues again
  whatever nobody holds.

**Choice.** The lease. Lease 60 s, renewed every 15 s, sweep every 15 s, 3 attempts in total. The sweep runs in a thread
of every worker, so there is no scheduler to deploy. One `UPDATE` decides who gets a document, which makes duplicate
messages and overlapping sweeps harmless. Results are saved only while the lease is still held, so a frozen worker that
wakes up can't overwrite its replacement.

**Trade-off.** Recovery takes up to about 75 seconds plus queueing, not instantly. The analysis starts again from the
saved text, so model calls made before the crash are paid for twice. Attempts are shared between crashes and a busy
model. A document waiting more than five minutes in a long queue gets a second, harmless message.
