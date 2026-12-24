# Explaining Lexa in an interview

Everything here can be shown in the code. Measured numbers link to a saved result; anything unmeasured says so.

## In one minute

Lexa reads something you're about to agree to and lists what it commits you to. Each finding quotes the document, and plain
code, not a model, checks that the quote is really there. If it isn't, the finding is thrown away.

A Next.js server handles sign-in and is the only thing a browser talks to. It calls a FastAPI service, which stores the
document in Postgres and puts a job on a Redis queue. A Celery worker extracts the text, splits it into numbered segments and
runs the reading steps: understand, detect, **verify**, assess, look for gaps. Qdrant and Postgres full-text search serve
questions about a document. A setup for one ARM server behind Caddy is
written and tested on a simulated server, but not deployed.

## The five hardest problems

### 1. "Verified" quotes that were wrong
A near match was accepted at 86% similarity, to forgive scanning errors. But "90 days" against "30 days" scores 0.988, and
"shall not" against "shall" scores 0.956. No threshold separates those from typos, because the dangerous differences are the
smallest ones. Now numbers must be identical, and negations, conditions and must/may have to match word by word. The page
shows the document's own words, never the model's.

Then a review found a second hole: "be entitled to a refund" is an exact quote from "shall not be entitled to a refund". Exact
isn't the same as honest. If the rest of the sentence holds a "not" or an "unless", the whole sentence is now shown.
→ `services/evidence.py`, `tests/test_evidence.py`, [decision 1](decisions/001-quote-verification.md)

### 2. Documents lost when a worker died
Late acknowledgement sounded sufficient. It wasn't: a killed job process lost the message for good, and a killed worker left
it invisible in Redis for an hour. Redis can't know whether a worker is slow or dead. So the state moved to Postgres: a worker
holds a 60-second lease and renews it, and every worker regularly queues again what nobody holds. One `UPDATE` decides who
gets a document, and a result is saved only while the lease is held, so a frozen worker that wakes up can't overwrite its
replacement. In ten runs with a killed worker,
all ten documents were picked up again, after a median of 63 s and at most 72 s ([result](measurements/recovery-2026-12-24.json)).
→ `workers/jobs.py`, `tests/test_jobs.py`, [decision 2](decisions/002-job-recovery.md)

### 3. One slow answer froze the whole API
Routes were `async def` but called blocking code, so one four-second model call stopped everything: a health check sent
half a second in waited the remaining 3.5 s. Routes are now plain `def` and run in a thread pool. That moves the limit to threads and database connections, so
no connection is held during a model call and at most 12 answers run at once. The health check now takes
1.6 ms during a slow answer and 1 ms without one ([result](measurements/api-freeze-2026-12-24.json), ten runs each).
→ `api/chat.py`, `tests/test_blocking_and_deletion.py`

### 4. Live updates that reached the wrong server
Three notifiers shared one Kafka consumer group, so each event went to one of them, while a browser is connected to one chosen
at random. A browser received 9 of 30 events, and the page still said "Live". A consumer group divides work, but this isn't
work, it's a broadcast. Each notifier now reads everything: 30 of 30, and none for another user.
→ `notifier/`, [decision 3](decisions/003-live-updates.md)

### 5. Limiting cost when requests arrive together
"Count, compare, then add" lets two requests share the last use. One SQL statement now does all three:
`INSERT … ON CONFLICT DO UPDATE … WHERE count < limit`. Forty simultaneous requests against a limit of 10: exactly 10 accepted.
CI repeats this on a real Postgres, because SQLite can't show it.
→ `core/limits.py`, `tests/test_postgres.py`, [decision 4](decisions/004-limits-and-privacy.md)

## Trade-offs I chose

| Choice | What it costs |
| --- | --- |
| One server instead of managed services or Kubernetes | About $23 a month, but one point of failure and about 5 s of interruption per deployment |
| Kafka and the notifier only in development | They use 500 MB to replace a 10-second refresh. I built and tested them, and then decided the site doesn't need them |
| Dropping findings with unlocatable quotes | A real finding with a sloppy quote is lost. A missing finding is bad; an invented one is worse |
| No Kubernetes | I had manifests that claimed to be tested. When I started them on a real cluster, the API never came up: they needed a shared disk the cluster can't provide. I removed them rather than fix something one server doesn't need |
| Restarting an analysis after a crash | Simple and correct, but the model calls made before it are paid twice |
| Samples only until there is a paid key | A visitor can't try their own document. The unpaid terms let Google use the text and people read it |

## Known limits

- No lawyer has reviewed what Lexa says. The CUAD labels are by legal experts, but cover US business contracts.
- A quote can be real and the explanation still wrong. The "This is wrong" button collects such cases.
- The word lists for negations and conditions are English only.
- Whether Qdrant improves answers over Postgres search alone isn't measured. It might not earn its place.
- The full app isn't deployed. Deploying, rolling back and restoring were tested on a simulated server, not in a real AWS account.
- Python packages have version ranges, not a lockfile. A release always runs the image that was tested, but a rebuild later may differ.

## Questions to expect

**Why use a language model at all, if you don't trust it?** It is good at noticing that a clause matters, and bad at being
exact. So it proposes, and code decides what can be decided by code: whether the quote exists, and the attention level.

**Does verification stop hallucination?** Only one kind: made-up quotes. It doesn't prove that the explanation is right or that
nothing was missed. That is why I report recall and dropped findings rather than "100% verified", which is true by design and
means nothing.

**How do you know it works?** There are two evaluation sets, kept apart: ten real contracts labelled by legal experts, and six
texts I wrote myself. The scores aren't measured yet with the
current version, so I have no number to give.

**Why not fine-tune, or train a classifier?** With 69 labels there is nothing to train on. CUAD is large enough for a clause
classifier on US business contracts, but not for leases and checkout pages. I'd start by finding out where recall is lost.

**Why hybrid search?** Embeddings find meaning ("can they keep my money?") but blur "clause 8.2". Rankings from both are merged
by rank, because their scores aren't comparable. If Qdrant is down, keyword search still answers; there is a test for it.

**Why LangGraph for a mostly straight pipeline?** Honestly, plain functions would do. It gives typed state and two steps in
parallel. I wouldn't add it today for that alone.

**Why Postgres for leases and limits, not Redis?** Both must survive a restart. A cost limit that resets itself isn't one.

**What if the worker is slow, not dead?** Its lease runs out, another worker starts, and the slow one finds it has lost the lease
when it tries to save. The work is wasted, but the result is right.

**How do you stop one user reading another's document?** Every route finds documents through one function that filters by
owner and answers 404. Search repeats the filter in the query. Tests try the document, chat,
comparison and obligation routes as another user.

**What about instructions hidden in a document?** The text is marked as data, output must fit a schema, and quotes must exist.
The model has no tools, so the worst case is a wrong reading, not an action. I don't claim it can't be fooled.

**How does a bad deployment get undone?** The script backs up the database, starts the new version, waits for the health checks and
loads a page over HTTPS. If that fails, the old version starts again and the workflow fails. I tested it with an image that
can't start. Migrations aren't undone, so each one must work with the previous version too.

**What breaks first with more users?** On two laptop CPUs one API container served 80 requests a second with a p95 of 25 ms, and
slowed down at 100 ([result](measurements/load-2026-12-24.json)). The server's CPUs are slower. Before that, the model's rate limit and the daily limits. Then the single
worker: documents wait, but none are lost.

**What would you do next?** Get a lawyer to review findings, measure Qdrant against Postgres alone, and move Postgres to a managed
service once real people depend on it.
