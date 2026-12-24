# 4. Limiting cost, and what may be sent to the model

**Problem.** Per-minute limits were counted inside each API process and nothing limited a whole day, so one visitor could
run up the model bill. A scan with many pages, or a small Word file that unpacks to gigabytes, could occupy a worker.
Separately, Google may use what is sent with an unpaid Gemini key to improve its products, and people may read it.

**Daily limits: where to count**
- Redis: the usual choice. But a cost limit that resets when Redis loses its data isn't one, and requiring Redis would
  block uploads that otherwise just wait for the queue (note 2).
- Counting rows in `documents`: no new table, but deleting a document would give the allowance back.
- A counter row in Postgres, raised by one `INSERT … ON CONFLICT DO UPDATE … WHERE count < limit`.

**Choice.** The counter row. The check and the count are one statement, so simultaneous requests can't share the last
use: 40 at once against a limit of 10 accepted exactly 10. Per-minute limits moved to Redis, where every process sees
them, and fall back to counting per process if Redis is down.

**Samples only.** The server refuses every request that would reach the model unless `SAMPLES_ONLY=false`. That is the
default in production, so forgetting a setting closes the door instead of opening it. A test reads the list of routes
from the app itself, so a new one can't be left out.

**Files.** At most 300 pages, 30 scanned pages and four minutes of text recognition. Scanned pages beyond that are listed
as unread rather than failing the document. Word files and images are measured before they are unpacked.

**Trade-off.** Every upload updates one shared site row. At this scale that costs nothing; at hundreds of uploads a
second it would need splitting. A question that fails because the model is busy still counts. The limits cap the number
of documents, not money directly, because the cost per document varies.
