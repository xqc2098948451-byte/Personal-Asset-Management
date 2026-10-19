# WU014 runtime targeted evidence

Status: `RUNTIME_IMPLEMENTED_TARGETED_VERIFIED_PENDING_INDEPENDENT_CODE_REVIEW`. Implementer did not commit or run the full backend suite.

Final targeted command (cwd `backend`):

```text
.venv-current/Scripts/python.exe -B -m pytest tests/collector/test_fund_universe.py tests/collector/test_retention_foundation.py tests/collector/test_fund_nav.py tests/collector/test_fund_nav_regressions.py -q
```

Actual result: `140 passed in 109.65s (0:01:49)`; exit `0`. WU014 contributes29 tests; total140 includes existing retention/NAV regressions.

TDD evidence:

- RED: missing WU014 modules: exit `1`; `22 failed in 3.62s`; [WU014-IMPLEMENTATION-20261019-targeted-red.txt](WU014-IMPLEMENTATION-20261019-targeted-red.txt).
- GREEN: contracts/adapter: exit `0`; `15 passed, 7 deselected in 5.86s`; [WU014-IMPLEMENTATION-20261019-contracts-green.txt](WU014-IMPLEMENTATION-20261019-contracts-green.txt).
- GREEN: first complete WU014 implementation: exit `0`; `22 passed in 72.96s (0:01:12)`; [WU014-IMPLEMENTATION-20261019-storage-first.txt](WU014-IMPLEMENTATION-20261019-storage-first.txt).
- RED: explicit source artifact version-date semantics absent: exit `1`; `1 failed, 24 deselected in 0.56s`; [WU014-IMPLEMENTATION-20261019-date-semantics-red.txt](WU014-IMPLEMENTATION-20261019-date-semantics-red.txt).
- GREEN: date semantics and staging/byte guards: exit `0`; `3 passed, 22 deselected in 15.84s`; [WU014-IMPLEMENTATION-20261019-guards-dates-green.txt](WU014-IMPLEMENTATION-20261019-guards-dates-green.txt).
- GREEN: intermediate targeted regressions: exit `0`; `136 passed in 111.85s (0:01:51)`; [WU014-IMPLEMENTATION-20261019-targeted-regression.txt](WU014-IMPLEMENTATION-20261019-targeted-regression.txt).
- RED: coverage state, immutable typed proof and Shanghai business date boundary: exit `1`; `3 failed, 26 deselected in 8.82s`; [WU014-IMPLEMENTATION-20261019-coverage-business-date-red.txt](WU014-IMPLEMENTATION-20261019-coverage-business-date-red.txt).
- GREEN: final contract boundary fixes: exit `0`; `3 passed, 26 deselected in 8.36s`; [WU014-IMPLEMENTATION-20261019-coverage-business-date-green.txt](WU014-IMPLEMENTATION-20261019-coverage-business-date-green.txt).
- GREEN: final frozen backend implementation: exit `0`; `140 passed in 109.65s (0:01:49)`; [WU014-IMPLEMENTATION-20261019-targeted-final.txt](WU014-IMPLEMENTATION-20261019-targeted-final.txt).

Migration consistency: `makemigrations --check --dry-run` → `No changes detected`, exit0, ignored scratch DB only. Reproducible input recipe `--check` → exit0. `git diff --check` → exit0. All243 sealed SOURCE02 inputs rehashed unchanged.

Snapshot contract:

- Version: `WU014-SOURCE02-20261018-OWNER-POLICY-20261019-V1`.
- Canonical manifest SHA256: `017fbc806c711da0f8d17a0fbd15731ca7d8c3bb2ce83ad87bb0c8202ddf228f` (1,281,883 bytes).
- Generated resource canonical SHA256: `2373af2918ef0c9dd2c28eba5bb3cf8350974727bd5fdfa5e949db39525b7b8f` (9,303,954 working-tree bytes). Pin uses semantic JSON, independent of checkout LF/CRLF.
- Assessment cutoff2026-10-18; publication/version date2026-10-18 has explicit `ACCEPTED_SOURCE_ARTIFACT_VERSION_DATE` semantics. Actual official publication/effectivity/retrieval vectors remain per field/proof. Policy business effective date2026-10-19 / V1 and actual UTC created_at remain separate.
- 23parents/79exact shares;711business=690official+21Owner;8official-required groups632/632;direct58official+21Owner;29/48/2/0 remains frozen.040047/040048 remainINELIGIBLE.

Storage and retention:

- Source/domain separation, exact accepted membership/field/provenance digest anchor and store revalidation block arbitrary79-tuple self-certification. Immutable snapshots/members/artifact/publication rows and guarded complete current-pointer transitions use forward-only migrations0011/0012.
- 136official archived bodies preserve actual raw hashes/proofs.8accepted local/Owner artifacts and each normalized local manifest have truthful typed provenance; no fake HTTP/EID response records.
- Current+previous and source-validation evidence use explicit existing body pins. Validation window survives process restart and requires explicit persisted Owner closure. Superseded ordinary history keeps logical hashes; released body bytes may legally becomePRUNED. Other owners/shared-body protections and global fail-closed coverage remain effective.

Public interfaces:

- `adapters.fund_universe.load_accepted(root, *, reader=None, snapshot_version=DEFAULT_VERSION)`; `load_packaged(*, snapshot_version=DEFAULT_VERSION)`; `canonical_eid_identity(url, share_code)`.
- `universe.validate_candidate(candidate)`; `canonical_manifest(candidate)`; `decide_direct_sales(share_code, *, assessment_date, official, semantic_field_missing, source_check_succeeded)`.
- `UniverseStore(body_store, owners).publish(candidate, *, reader, created_at=None)`; `current()`; `load_and_publish(loader, *, reader, created_at=None)`; explicit Owner-only lifecycle action `close_validation_window(identity, *, reason, authorization_reference, closed_at=None)`.

Pending parent-owned gates: immutable code commit and actual machine overlay → fresh independent code/security/maintainability review → same-backend-tree full suite after reviewPASS → final candidate report. No scheduler, cleanup, network, frontend, SOURCE01/WU013 or WU016/WU020 work occurred.

Exact file hashes and all test/log receipt details are in [WU014-IMPLEMENTATION-20261019-targeted.json](WU014-IMPLEMENTATION-20261019-targeted.json).
