# WU-029 reviewed main integration

Reviewed final source: `dc5a3d1444263ea2c8907c52117d5e5bbd54ccff`, following
ordinary candidates `dcd3736` and `f884d14`. All review failures and their logs
remain preserved in `review-repair.md`; no amend, rebase or force push was used.

Independent final increment review passed 42 focused tests and original expiry,
captured-request and uncertain-write boundaries. Complete request semantics,
summary/candidate consistency, valid list normalization and exact original-key
recovery were verified. The author's final 66 unit tests, build and seven browser
tests passed. Root also ran 66 unit tests in 4.21s and the build at the sealed
candidate before integration.

Main ordinary merge: `b55778009e4b52be0cbae9e6f8c4b919df79e354`. The frontend
tracked files match the reviewed candidate exactly. All backend tracked files
remain identical to `0e20c1a6e8a336e7ddd1d3e3132489b5e5133531`, whose complete
tree matches the backend combination that passed 1294 full tests.

Fresh main verification used own Node 24.21.0, npm 11.19.0 and Python 3.13.16:

- Frontend: **66 unit tests passed in 35.35s**, exit 0.
- `vue-tsc` and Vite production build: **PASS**, exit 0.
- Complete browser suite: **7 passed in 22.8s**, exit 0, including real session /
  rotated CSRF and lost accepted response -> read -> explicit same-key replay.
- Root ignored main logs: `.venv/main-b557-unit.log`, `main-b557-build.log`,
  `main-b557-e2e.log` and their `.exit` files.
- Product 5/5, architecture 24/24 and plan 9/9 match; protected trees and locks
  remain unchanged. Existing canvas and bundle-size warnings were retained.

The reviewed shared transport is POST-only `idempotencyKey`, validated before
network access and forwarded only as `Idempotency-Key`. Development/preview
`/api/v1/` proxy is fixed to `http://127.0.0.1:8000`, with `changeOrigin: false`.
WU-030 consumes this integrated contract without adding arbitrary headers,
financial credentials, storage or automatic write retries.

WU-029 integration does not assert source validation, a full production runtime,
user acceptance or server deployment authorization. Saved immutable history is
not changed by rollback; the remaining business pages retain their frozen WUs.
