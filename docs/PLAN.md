# Lexa: audit results and order of work

Audited commit `9c18455` on 2026-12-24, in a fresh clone with throwaway databases. No project file, database or volume was changed. Approved the same day. Finding numbers (A1, B2 and so on) are used in the pull requests.

## Summary

- **The review's findings hold up, some with a different cause, except one that is already fixed in the code.** Items I only read, not ran, are marked "(read)".
- **The most serious problem is one the review missed: "verified" quotes can be wrong.** The source says "30 days", the model says "90 days", and Lexa marks it verified (score 0.988). "Shall not be entitled" against "shall be entitled" also passes (0.956). This is the core promise of the product, so I would fix it first among the bugs.
- **Stored token counts leave out thinking tokens**, so any cost per document worked out from them today would be too low.
- **Recommended hosting: one 4 GB ARM server in Mumbai, without Kafka, about $23/month** before backups, traffic and tax, against the $70 starting idea.

## Baseline today

- Backend: 81 tests pass, 61% coverage (OCR/extraction 15%, worker 38%, document comparison 0%).
- Frontend: type check, lint and build pass on Node 24. There are no tests.
- Images: backend builds (926 MB). Frontend fails. The notifier has no locked dependencies.
- Not run: the eval set (it uses your Gemini key), a full Google login, Kubernetes, and a phone or browser pass.

## Findings from the review

**A. Deployment**
- A1 `npm ci`: confirmed, cause refined twice. npm on Windows leaves optional Linux/WebAssembly packages out of the lockfile, and npm on Linux then refuses it. npm 10 (Node 20, end of life) is stricter still. Fix: Node 24 everywhere and a lockfile generated on Linux.
- A2 missing `public/`: confirmed. On Node 24 the image compiles, then stops at this copy step.
- A3 advisories: confirmed. npm reports 3 critical and 8 high. Current versions are Next.js 16.5.3 and next-auth 4.24.15.
- A4 settings not passed: confirmed for all of them. **Also, the check itself is weak:** with `ENVIRONMENT=production`, the API still starts with the key `k` or `change-me`. Fix: require a minimum length.
- A5 `go.sum`: confirmed; vet and build both fail. Go 1.23 also has 13+ known vulnerabilities that affect this code, so move to a supported Go version.
- A6 wrong probe path: confirmed (read). `/auth/signin` does not exist.

**B. User-facing bugs**
- B1 API freeze: confirmed. The health check took 0.03 s idle and 5.75 s during a simulated 4 s answer. Measured again with a repeatable script, ten runs: 3.5 s before the fix, 1.6 ms after (`docs/measurements`).
- B2 lost documents: confirmed in two ways. If the job process dies, the message is gone for good. If the whole worker dies, a new worker had not received the job after 20 s; Redis's default wait is one hour. Both stay "processing", and "Read again" returns 409.
- B3 incomplete delete: confirmed. After deleting both documents, the comparison still returns their quotes. Deleting mid-analysis left no document rows, but the worker logged a crash. A delete during vector indexing is untested.
- B4 hidden failures: confirmed. One of three sections failed and nothing was reported. **Worse, when assessment fails, a severe penalty is shown at the lowest level, "info".**
- B5 live updates: confirmed. With three notifiers, one browser received 9 of 30 events.

**C. Cost and privacy**
- No daily limits, and rate limits kept in process memory: confirmed (read).
- OCR: confirmed. 4.4 s per page on 2 CPUs, with no page or time limit.
- Pillow 12.2.0: confirmed, 20+ advisories. All but one list 13.0.0 as the fix, which our own version cap blocks. urllib3 and pyasn1 also need updates.
- Free Gemini key: confirmed. Google's terms allow it to use unpaid content, allow human review, and say not to submit personal information.
- Model name: confirmed by a live call. We ask for `gemini-3.5-flash` and `gemini-3.6-flash` answers. Its price doubles on 1 January, to $1.50 input and $7.50 output per million tokens.

**D and E. Tests and recruiter view**
- No CI, six self-written eval cases, misleading "100% verified", missing LICENSE, wrong test count: all confirmed.
- Unused `anthropic` packages: **rejected.** They are already out of `requirements.txt` and remain only in your local venv.

## New findings

1. Changed numbers and negations pass as verified, and the page shows the model's wording, not the source's. Fix: numbers and negations must match exactly, and always show the source text.
2. Capital-letter lines such as "NO REFUNDS OR CANCELLATIONS" are treated as headings and dropped from the text, so they can never be found or quoted.
3. Highlights shift by two characters for every "…" earlier in the text.
4. Missing-information findings whose quote was invented are still shown, with no evidence and no record of the rejection.
5. Thinking tokens are not counted (see summary).
6. If queueing fails on upload, the document can never be retried.
7. Kafka writes to `/tmp/kafka-logs`, not its volume, so events are lost when the container is recreated.
8. Kafka events hold the user's email and file name for 7 days, so "delete everywhere" is untrue there too (read).
9. If OCR fails on some pages, only a log line says so (read).
10. The notifier trusts any `?user=` value, which is safe only while it stays private (read).
11. `.docx` files have no unpacked-size limit (read).

## Order of work (one branch and PR each, failing test first for bugs)

1. Deployment blockers: A1–A6, dependency updates, key length check, Kafka volume.
2. CI: Python, frontend and Go checks, plus all three image builds.
3. Evidence accuracy: new findings 1–4.
4. Honest results: show unread and unassessed parts, with a retry (B4, OCR failures).
5. Reliable jobs: B2 and failed queueing, with time limits, an attempt limit and a recovery sweep.
6. API freeze (B1), then complete deletion (B3 and event contents).
7. Live updates (B5): each notifier reads every event without a shared group, plus a slow safety poll.
8. Limits and privacy: daily user and site limits (in Postgres, not Redis; see decision 4), OCR and file limits, thinking tokens, actual model name, and samples-only mode enforced by the server.
9. Public "Try a sample" page: no login, no model cost, works on a phone.
10. Deployment files: Terraform, Caddy, GitHub OIDC, backups with a tested restore, alerts, rollback, runbook. Done and tested on a simulated server; not deployed.
11. Browser test, Postgres search tests, eval tooling, measurement scripts. Done; reading time, cost and eval scores still need model calls.
12. (Done) README, decision notes, `docs/INTERVIEW.md`, resume bullets.

## Hosting

- Mumbai list prices, checked today: t4g.medium (2 CPUs, 4 GB) $16.35, 30 GB disk $2.74, public IP $3.65. **Total $22.74/month.** The 8 GB version is $39.09.
- Measured idle memory: API 148 MB, worker 155 MB, Qdrant 115 MB, Postgres 42 MB, Kafka 506 MB. OCR peaked at 345 MB. The frontend is not measured yet, and I still need to prove the images build for ARM.
- Change to your starting idea: keep uploads on the server's disk, because they are deleted after reading. Use S3 only for backups.
- AWS offers up to $200 in credits, which expire 12 months after sign-up. A free-plan account may not allow this server size.

## What doesn't earn its place

- **Kafka and the Go notifier:** more than one server needs. Keep them as a tested local option, off in production, and describe them that way on your resume.
- **Kubernetes:** tested on a fresh `kind` cluster, the API and workers never started. Removed.
- **Qdrant:** Postgres could probably do this job. Keep it for now and decide after measuring search quality.

## Feature ideas, best value first

1. **Reading coverage:** a strip showing which pages were read, unclear or failed. Low effort after step 4.
2. **"This is wrong" button:** saves corrections for your review and grows the eval set. Low to medium effort.
3. **Compare two versions of a contract:** what changed, with quotes from both. High effort, strongest demo.
4. **Calendar export** for clearly stated dates. Low effort.
5. **Auto-delete after N days, and data export.** Medium effort.

I suggest 1 and 2 now, and 3 once the site is live.

## Decisions (defaults accepted)

- Kafka off in production? Default: yes.
- Kubernetes: test it or remove it? Default: test it once, remove it if it fails.
- Which features? Default: 1 and 2.
- Open PRs into `feat/evidence-engine`, then ask you before one final merge to `main`? Default: yes.
- Changed on 2026-12-24: nothing that costs money. No AWS, domain or paid Gemini key. Measure with the free key and public texts
  only, and put a samples-only demo on Vercel's free plan.

## Left to do

- Sample demo: built and tested locally; to be deployed once it is on `main`, then linked in the README.
- Reading time, cost at list price and eval scores: scripts ready for the free key, waiting for its real limits.
