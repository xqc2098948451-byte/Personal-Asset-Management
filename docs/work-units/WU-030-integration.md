# WU-030 reviewed integration

Date: 2026-10-13 (Asia/Shanghai).

Final ordinary candidate: `ac3b5fad1cb3ddc1a875d27fa1f5fff43915cf3b`,
parent `b2114823c51b59e0592253c9a80f7799345b747a`; clean when sealed.
The earlier candidate, shared-interface merge and failed calendar counterexamples
remain in ordinary history. No amend, rebase or force push was used.

Independent final review passed 71 targeted unit tests and two real SQLite
browser cases (20.6s). Constructor, context, candidate and receipt dates/periods
reject the original year-zero and invalid-calendar counterexamples. Valid years
0001/9999 and the backend-generated previous-period sentinel `0000-12` remain
accepted. Required high-impact confirmation and unknown-save original key/body
retention also passed. The earlier overall b211 approval was withdrawn when its
period counterexample was found; after two residual calendar failures, the final
third correction passed. There was no third failed correction or fourth repair.

Main merge `852d0c5e018aadaaf635a04d62d35ccf1d7148cd` has parents
`4e391ec4752623200dbe9bd847c4ec8801dc14eb` and the final candidate. Mechanical
comparison confirms its complete `frontend` and `backend` trees equal that
candidate. Backend production code is unchanged from the independently reviewed
combination with 1294 full backend tests; that historical result is not relabelled
as a new backend run.

Fresh main validation used Node 24.21.0/npm 11.19.0 and the main worktree's
Python 3.13.16 environment:

| Command | Fresh result | Ignored log under main |
| --- | --- | --- |
| `npm test -- --run` | 137 passed, 46.65s, exit 0 | `.venv/main-852d-unit.log` |
| `npm run build` | PASS, exit 0 | `.venv/main-852d-build.log` |
| `npx vue-tsc --noEmit -p tsconfig.manual.json` | PASS, exit 0 | `.venv/main-852d-fixture-types.log` |
| `npm run test:e2e` | Original app 7 + manual 8 = 15 passed, 1.7m, exit 0 | `.venv/main-852d-e2e.log` |

Each log has a separate `.exit` value. The preflight and completion JSON bind the
main SHA, runtime, UTC times and clean tracked state. Existing canvas, bundle-size
and color-environment warnings remain visible. Browser cases use isolated
synthetic owners and scratch SQLite files with real session, CSRF and API calls;
they do not read or alter a user's business database.

The frozen product 5/5, architecture 24/24 and implementation 9/9 manifests
matched on the final candidate; protected trees and diff checks passed. This WU
supplies shared confirmation components, not the later complete business pages.
No real public-source checkpoint, actual-account acceptance, release Gate,
production cleanup or deployment authorization is implied.
