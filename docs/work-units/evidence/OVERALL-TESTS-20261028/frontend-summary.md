# Frontend full verification — 2026-10-28

> Repository copy with this location note added. Original filenames below refer to `D:/Asset Manage/overall-tests-status-20261028/frontend/`. In this repository, `vitest-junit.xml` is preserved as `frontend-vitest.xml`, and `playwright-junit.xml` as `frontend-playwright.xml`. Other raw logs, JSON reports and screenshots remain in that external directory; see the parent overall-test report for scope and evidence indexing.

Tested HEAD: `520dd56bef85cd7be11b1c1db61d1a3e194efc80`

| Check | Exit | Result |
|---|---:|---|
| typecheck | 0 | passed |
| lint | 0 | passed |
| build | 0 | passed |
| vitest | 0 | 19 files, 311/311 passed, 0 pending, 0 todo |
| playwright | 0 | 59 tests, 59 expected, 0 unexpected, 0 skipped, 0 flaky |

Playwright projects: app=51, manual=8.

## Evidence

- Exact commands, exit codes, timestamps, environment: `static-commands.json`, `playwright-commands.json`.
- Per-test machine evidence: `vitest-results.json`, `vitest-junit.xml`, `playwright-results.json`, `playwright-junit.xml`, `playwright-test-index.json`.
- Raw logs: `typecheck.log`, `lint.log`, `build.log`, `vitest.log`, `playwright.log`.
- Screenshots and attached response evidence: `playwright-artifacts/`.
- Python lock compatibility and dependency consistency: `python-lock-check.json`, `python-pip-check.log`.

## Boundaries and warnings

- Tests run locally on Windows with Node 24.21.0, npm 11.19.0, Chromium 156.0.8078.4 (Playwright revision 1248) and Python 3.13.16.
- Real Django/Waitress and session/CSRF persistence is exercised by auth-real, strategy and manual-confirmation tests using test-created synthetic SQLite databases.
- history.spec.ts browser scenarios use reviewed read-contract fixtures and route.fulfill; they do not establish full real-backend history UI integration.
- No actual Linux server, Caddy, production database, source providers or scheduler were accessed or enabled by this agent.
- No source file, branch or commit was modified by this agent; build/test-generated files are ignored repository artifacts.
- Production build: main JS 2374.84 kB / gzip 772.38 kB exceeds the existing 500 kB chunk-size warning threshold.
- Vitest/jsdom logs missing HTMLCanvasElement.getContext support and an ECharts zero-size DOM notice; all 311 assertions pass and the separate Chromium suite passes.
- Playwright tooling emits NO_COLOR/FORCE_COLOR precedence notices; test assertions are unaffected.

Loopback ports 4173/4174/8000 free after run: {"4173":true,"4174":true,"8000":true}.

Failures/skips: [].
