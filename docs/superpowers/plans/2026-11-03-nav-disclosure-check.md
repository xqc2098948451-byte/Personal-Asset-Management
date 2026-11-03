# Remove unavailable NAV disclosure deadline judgment

Owner instruction: inspect official disclosure schedules; if unavailable, remove this judgment. Official fund documents provide partial calculation/publication principles, including delay exceptions, but a complete current per-fund deadline calendar for the 58 CNY targets has not been obtained. No guessed T+n deadlines will be introduced.

**Goal:** The nonproduction assessment no longer reports missing NAV disclosure schedules as missing market trading calendars. Accepted business dates remain unchanged.

**Architecture:** Introduce a closed, optional captured NAV policy. The trial input provider explicitly disables only NAV deadline assessment. Missing observations, future dates, conflicts, configured cash/manual/bond age checks and collector failures remain effective. Legacy captures and the strict formal NAV adapter retain their behavior.

**Tech stack:** Django/Python, immutable calculation manifests, existing native overlay and original single scheduler.

## Scope and validation

- [x] First demonstrate failing tests: policy capture/hash, policy-aware input deduplication, valid/old/missing/future/conflicting NAV selection, unchanged bond calendar behavior and read-only calendar metadata.
- [x] Modify `jobs/trial_runtime.py`, `calculation/inputs.py`, closed policy constants and calendar API metadata. Successful new SOURCE01 reports retain dates without claiming an unknown disclosure calendar.
- [x] Run only affected regression tests; independently review code and exact native operation. Preserve original historical captures, failures and source receipts.
- [x] Build and probe a new sealed overlay. In a serial deployment window forward the four existing entry units; no migration, personal input, source request, crypto, new job or timer.
- [x] Verify the next natural valuation, captured policy and actual API issue reasons, database/service health and unchanged dates/anchors. Repository publication and serial-window release are recorded in the external completion receipt.

## Review focus

Unknown/malformed policy must be rejected; old policy must not suppress a future input or conflict. Removal is not proof that a NAV is up to date: the explicit `NAV_DISCLOSURE_NOT_ASSESSED` reason and metadata record the omitted check. Genuine calendar coverage/age failures outside this NAV deadline check remain visible. Existing captures must replay without adding a new policy. Same-valued inputs after this policy change must still publish a new assessment once.
