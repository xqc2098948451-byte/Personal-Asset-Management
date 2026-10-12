# WU-012 exact public GET request-target supplement

Date: 2026-10-13 (Asia/Shanghai).

Branch: `wu-012-exact-public-query`. Base/parent:
`852d0c5e018aadaaf635a04d62d35ccf1d7148cd`. Final ordinary candidate:
`24c05e0e5fc60137465be8d0b199146f2a8efd8b`; clean when sealed.
Only `backend/pam/market/registry.py` and
`backend/tests/collector/test_exact_public_query.py` changed.

The retained official South public JavaScript exposed a historical NAV download
with a complete fixed target
`/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452`.
The old registry rejected every query. Independent frozen-authority assessment
confirmed MD-03/SEC-04 require reviewed anonymous GET and exact allowlisting,
without a blanket query prohibition. This is an implementation correction within
WU-012, not a source substitution, collection licence or source approval.

The unchanged ten-field `SourceSpec.paths` stores complete literal targets.
Declared queries accept only unambiguous ASCII unreserved key/value syntax;
duplicate keys, encoding, fragments, separators/control characters and dot
segments are rejected. Resolution compares the complete literal HTTPS URL;
it never decodes, normalizes, trims, reorders or merges caller parameters.
Default old specs still reject undeclared queries; old stored version payloads
remain immutable and legal old Unicode paths remain supported.

PublicHTTP, public-DNS/SSRF, TLS trust, redirect refusal, host budget, MIME/size
limits, credentials, evidence archive, core/schema/migrations and retention/GC
code are unchanged. Tests exercise the actual HTTPX request URL/raw target and
immutable evidence in isolated disk SQLite. No real endpoint request was made
by this supplement; `BUSINESS_SOURCES` stays empty and source state is
`NOT_VALIDATED`.

| Validation | Actual result |
| --- | --- |
| Targeted RED before implementation | 35 failed / 37 passed, 6.05s, exit 1 |
| First GREEN | 1 failed / 71 passed, 5.44s; new test's outer transaction conflicted with the required evidence archive guard |
| Corrected isolated test fixture | 72 passed, 7.08s; core outermost-transaction guard unchanged |
| Author collector/security/dev-entrypoint regression | 184 passed, 36.48s, exit 0 |
| Django system / migration checks | Both exit 0; no new migration |
| Independent sealed-candidate review | PASS; original 20 + new 72 = 92 passed, 6.42s, plus separate disk-SQLite/evidence/legacy-version checks |
| Root sealed-candidate regression | 184 passed, 37.71s, exit 0 |
| Main merge original/new tests | 92 passed, 8.12s, exit 0 |

Independent checks included FK/integrity and DELETE journal mode, immutable
legacy ten-field JSON and row identity, append-only new version, exact requested
target/evidence binding, rejection before DNS/HTTP, and credential/cookie absence.
All seven author log hashes bind to `sealed-evidence.json` under ignored
`ops/local/.artifacts/wu-012-exact-public-query`. Root's first command named a
nonexistent dev-entrypoint test path, collected no tests and exited 4; that
original log remains separate. The corrected command used
`backend/tests/test_dev_entrypoint.py`; its passing log and completion JSON bind
the sealed SHA and clean tracked state. No product failure was hidden.

Main merge `1706784a26be910df90d0a51af2cfc8490149a32` has parents
`852d0c5e018aadaaf635a04d62d35ccf1d7148cd` and the final candidate; the complete
tracked tree equals the candidate. Main's fresh query log is
`.venv/main-1706-query.log`, with a separate exit-0 file. No full-backend run is
claimed for this supplement: the previous 1294 result belongs to its earlier
combination. Frontend is unchanged from independently reviewed WU-030 and its
fresh 137-unit/build/type/15-browser integration validation.

The frozen 5 product, 24 architecture and 9 implementation blobs matched; all
three manifests and protected archive/research trees were unchanged. No amend,
rebase or force push was used. SOURCE-01 requires separate real response,
semantics, permission, calendar and repeated collection validation before its
adapter/source checkpoint can pass. No release Gate or production cleanup is
implied.
