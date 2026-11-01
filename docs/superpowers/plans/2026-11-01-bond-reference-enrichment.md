# Bond reference enrichment implementation plan

> Execute inline with superpowers:executing-plans; one final independent review.

**Goal:** Current accepted quote codes and protected holding codes automatically enter a durable reference queue, receive bounded official detail lookup, and store exact source facts without implying complete calculation conventions.

**Architecture:** Reuse BondEnrichmentRequest, SOURCE06 job, source reports and BodyStore. Add a separate immutable observed-reference snapshot, because the query response has no proven disclosure date and must not masquerade as a dated legal contract. Keep the existing seven CFETS revisions unchanged. The new code-specific lookup has one fixed ChinaBond official form endpoint and typed, exact code/body binding; no general URL search.

**Tech stack:** Existing Django/SQLite/httpx/Python; no added dependency.

**Spec:** Owner-confirmed conversation: quote → related code → automatic official reference fetch/save; 2026-11-01 explicit implementation authorization.

## Constraints

- Only accepted current quote codes and current protected bond holdings; deduplicated, at most 1024 codes. No whole-market crawl.
- Reuse SOURCE06 daily batch guard; at most 7 HTTP requests in a batch, minimum 5s host spacing, no automatic retries, persistent upstream backoff.
- Preserve quote dates, original bodies, old revisions, budgets, original trial S/E, personal holdings and prior failure audits. No full suite, cleanup or crypto.
- Official detail is observed source facts with per-field provenance, not proof of current legal effectivity; missing calculation inputs stay explicit.
- New source/migration/backup closure and runtime amendment must be reviewed before activation. Existing frozen profile remains historical base; new dynamic scope must be explicit in the actual extension manifest.

## Tasks

- [ ] Queue: remove seven-code quote filter; include protected codes, idempotent persistent references, recover current accepted quote scope after restart; targeted red/green tests.
- [ ] Lookup/storage: strict code-specific official POST adapter, immutable observed snapshots and failure/backoff records; forward migration and current-market backup closure; targeted red/green tests for identity, duplicate JSON, failure, source dates and schema closure.
- [ ] Job: fair pending-first selection within 7 requests/day, no starvation or repeated same-day batch, preserve last good facts on failure; real queue→fetch→DB integration proof in isolated Linux.
- [ ] Review and runtime: exact source/byte/write-set review, then single bounded native deployment/verification if source access and backup closure qualify; publish repository progress with actual results and remaining external gaps.

## Review focus

1. Quote retry/restart must not lose or duplicate enrichment dependencies.
2. Unknown code, wrong response code or unrelated URL never becomes accepted facts.
3. No disclosure date is fabricated from fetch time; no facts become legal conventions by default.
4. Persistent rate/backoff and daily guard still bound failures and deferred codes.
5. New immutable source rows and bodies remain in backup/restore closure.
