# WU-029 strategy settings evidence

Branch: `wu-029-frontend-strategy`. Starting parent: `22a0fc0e9cd4070c783393d5ff4223f73b25b7dc`. Existing isolated worktree: `D:\Asset Manage\Personal-Asset-Management-wu-029`. Root task conveyed the user's standing authorization to execute eligible frozen work units after WU-028/WU-004 review and integration. Frozen planning-stage authorization text is preserved as historical text. Candidate review/integration remains pending; no deployment/source/production/user-acceptance Gate is claimed.

## Scope and authoritative contract

The page consumes the existing WU-004 strategies current/history/detail GET, preview POST and append-only version POST. There are no backend/schema/migration/business-rule changes. The closed frontend schema represents all **65 typed parameters and 10 goal fields**, including top-level/equity intervals and both tolerances, duration, all three YTM modes and reference controls, emergency-denominator choice, six freshness groups, calendar/disclosure identifiers, rebalance interval/months and the complete versioned goal definition. No sample target, tolerance, birth date or planning assumption is supplied at runtime. DCA remains outside strategy goals.

Decimal display/input uses exact decimal shifts with BigInt, displaying fractions as percentages and fraction tolerances as percentage points. Financial values remain canonical decimal strings; optional null remains explicitly unconfigured. The server remains the authority for intervals, feasibility, mode dependencies and date pairs. Closed DTO validation rejects missing/unknown fields, wrong units and floating-decimal responses.

Preview shows authoritative old/new values, units, base version, content hash and expiry. A separate unchecked confirmation is required before publication. The POST binds the exact server-normalized candidate, hash, challenge, preview ID, base version/generation and operation idempotency key. Edits invalidate the preview and confirmation; expired previews cannot be posted. A 409 removes the stale preview, retains the draft and refreshes the current base for a new preview. Failure never announces success or automatically retries a write. Successful saves show the returned immutable version/effective date; history/detail is read-only. Failed refresh preserves the last successful view, its read timestamp and original effective date. Drafts are tab-memory only; challenges/auth material are not persisted in browser storage.

Root explicitly authorized two minimal WU-028 shared-contract extensions:

- `ApiClient.request<T>(path, { method?: 'GET' | 'POST', body?: unknown, idempotencyKey?: string })`: the optional key is accepted only for POST, with runtime string validation and `[A-Za-z0-9._:-]{1,128}` before CSRF/network work. Only the `Idempotency-Key` header is added; no arbitrary header/token/URL surface or automatic write retry is exposed.
- Vite development/preview proxy adds the fixed `/api/v1/` prefix to the existing `/auth/` loopback target `http://127.0.0.1:8000`, retaining `changeOrigin: false`, loopback-only listeners and strict ports. This is local tooling, not deployment configuration.

WU-030 was given this interface agreement only; it must consume the increment after independent review. The existing nine navigation routes, authentication/security checks, other eight placeholders and original four E2E cases remain.

## Fixture provenance and isolation

`frontend/tests/fixtures/strategy-contract.json` is explicitly **SYNTHETIC_ISOLATED_TEST_CONTRACT_NOT_BUSINESS_DATA**. It was generated from the existing parameter/goal registries and immutable initial seed serialization after migration of only this worktree's ignored `ops/local/.artifacts/wu-029/dto.scratch.sqlite3`. Authoritative backend blobs at the parent: `pam/strategy/schema.py` = `fd4c4faffaebfdc0f95e63e324a34c38ee61e674`; `pam/strategy/migrations/0001_initial.py` = `396b91b2491efced98e4cf7d08fae0583b76b49b`. The fixture supplies test DTOs/metadata only; production code contains no seed values. It is not an official market-source fixture or real personal data.

The real E2E starts a fresh synthetic owner in a unique ignored `wu-029-strategy-<UUID>/strategy.scratch.sqlite3`, with a newly generated environment-only Django secret. It uses real migrations, owner bootstrap, Waitress, session cookies, CSRF, existing APIs and immutable SQLite records. It refuses an occupied loopback port and stops only its own known spawned server process. No real owner/business DB, finance login, external service, source collection or production cleanup is used. Synthetic browser-clock advancement tests expiry only; stored business dates and real system clock are not altered.

## TDD and verification

Runner: this worktree's `backend/.venv-current` Python **3.13.16**, installed from the reviewed WU-001 runtime using both backend hash-locked requirements; frontend Node **24.21.0** / npm **11.19.0**, `npm ci --ignore-scripts`, existing locked dependencies and reviewed Playwright cache. No lock/dependency changes. Logs are under ignored `ops/local/.artifacts/wu-029/`.

| Check | Actual result / evidence |
| --- | --- |
| Existing frontend unit baseline | 13 PASS; `baseline-unit.log` |
| Tests-first strategy/client contract | RED: missing strategy module and missing Idempotency-Key header; `red-unit.log` (two failed files, one failed existing client test, three passed) |
| Non-string operation-key regression | RED: a coerced numeric key caused a third network call; `red-key-type.log`; strict runtime type guard repaired it |
| Failed-refresh timestamp regression | RED: absent successful read timestamp; `red-cache-time.log` (1 failed, 9 passed); timestamp preserved by minimal implementation |
| All final frontend unit tests | **24 PASS**, exit 0, `npm test -- --run`; `green-all-unit-2.log` |
| Typecheck and production build | **PASS**, exit 0, `npm run build`; `build-4.log` |
| Complete existing/new browser suite | **6 PASS in 24.3s**, exit 0, `npx playwright test`; `e2e-final-evidence.log` (after persisting actual response evidence; earlier full-six PASS retained in `e2e-final-all.log`) |
| Frozen checks | Product **5/5**, architecture **24/24**, plan **9/9** Git/working-file blobs match their manifests and parent; three manifests/status/archived framework/research unchanged; `frozen-check.log` |

Real server checks include complete-field render, modifying equity upper bound `65% → 60%`, goal target and disclosure reference, checking old/new before an independent confirmation, actual new version parent/hash, original immutable detail equality, CSRF/idempotency headers, 620px no-overflow/read-only history, sum(lower)>100% rejection, a genuine concurrent generation bump returning 409 with draft retained, and browser expiry causing **zero commit requests**. Unit negative controls also cover storage unavailable, invalid DTOs and no success/write retry; exact field metadata matches the existing backend registry. No assertion was deleted/skipped/weakened.

## Technical visual and response evidence

The implementation inspected the generated preview and narrow read-only history screenshots: old/new values and unconfigured fields are visible, confirmation begins unchecked with save disabled, and narrow history wraps UUID/hash/date without horizontal overflow. Screenshots remain ignored under `frontend/test-results/strategy-*/`: `strategy-preview.png`, `strategy-preview-viewport.png`, `strategy-saved-history-narrow.png`, `strategy-history-narrow-viewport.png`, `strategy-409-draft.png`. Actual synthetic before/new/original version responses and the actual stale-generation 409 JSON are persisted and attached as `synthetic-strategy-version-responses.json` and `synthetic-stale-generation-response.json` in the same test-result directories. No authentication token or challenge is attached. This is technical validation, not user Gate 8 acceptance.

## Diagnosis counts and remaining limits

First build reported three TypeScript inference errors (mixed list union, fixture's null-only parent inference and test element type). One minimal typing repair passed the next build without changing assertions. First real E2E reported two fixture faults: disclosure identifier used hyphens rejected by the existing server identifier contract, and the browser clock was installed after the component captured Date.now. Each had one successful fixture repair; all original behavior assertions remain. The next complete browser run failed test collection because Node 24 JSON import lacked an import attribute; one repair added `with { type: 'json' }`, and all six then passed. Initial RED failures are retained in `e2e-1.log`, `e2e-2-all.log`, `build-1.log`, with passing follow-ups. No root has three failed repairs.

Build retains the existing non-blocking large bundle warning; jsdom retains the existing canvas-context warning. Neither is hidden or worked around by dependency/test changes. Real source/business acceptance, full release Gates and server authorization remain pending. Independent candidate review is required before integration. R0 rollback is a normal source revert; existing immutable strategy versions can only be rolled back by reviewed appended activation, never editing/deleting history.
