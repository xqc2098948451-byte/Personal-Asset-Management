# WU-028 Frontend Shell, Login and Common Components

Branch: `wu-028-frontend-shell`. Starting main:
`c5860df5aa049a77caa78900fd84eecda58eef81`.
Authority: frozen Plan V2 WU-028, FE-01/02/05, ADR-002/005, and the user's
continuous execution authorization. WU-002 is integrated. The frozen WU text
is an original planning snapshot; current execution evidence is recorded here.

## Delivered scope

Nine protected routes use the required order: overview, equity, bonds, gold,
cash, strategy, risk, history, settings. Login is outside the main navigation.
The desktop shell uses a dark sidebar, light cards, visible keyboard focus,
skip-to-content navigation and an explicit logout control. Every business view
states that its functionality is unavailable and contains no fabricated holdings,
financial result, transaction control or business form.

The same-origin client consumes WU-002 session/CSRF/login/logout endpoints.
It sends credentials only to explicit relative paths, obtains a memory-only CSRF
token for writes, clears it after successful login rotation and CSRF rejection,
and never retries a rejected write automatically. Authentication-related 403s
return the UI to login; unrelated permission rejection is not session expiry.
Unsaved drafts stay in the current tab's memory on expiry and are cleared after
explicit successful logout. No session/account secrets use browser storage.
The Vite development/preview proxy targets only loopback port 8000 and preserves
the original Host for Django's same-origin CSRF checks; production ingress is
reserved for its later deployment work unit.

Investment risk, data freshness and goal path have distinct TypeScript unions
and independent visual components. Unknown risk is never GREEN, reliable RED
retains incomplete coverage/reasons, and invalid crossed runtime status values
display unavailable. MetricValue displays supplied Decimal strings exactly,
including zero, while null displays an unavailable marker and reason. It shows
the original date and structured provenance identity/version without recalculating.
Vue text interpolation escapes source and reason strings.

ChartPanel uses the existing locked ECharts runtime with SVG rendering. It
preserves null gaps (`connectNulls=false`), exposes an ARIA description and an
original-value table, displays basis/strategy/provenance, and owns its resize
observer and disposal. Input arrays are bounded and aligned; numeric values
are supplied decimal strings, without frontend financial calculations. Shared
components are tested independently and are not populated with fake business
data in placeholders.

## Dependency and compatibility evidence

Vue Router 4.6.4 is pinned as required by the frozen frontend architecture;
its only new transitive lock entry is `@vue/devtools-api` 6.6.4. Existing dependency
versions are unchanged. The official package metadata reports MIT licensing,
Vue ^3.5.0 compatibility, and package integrity
`sha512-Hz9q5sa33Yhduglwz6g9skT8OBPii+4bFn88w6J+J4MfEo4KRRpmiNG/hHHkdbRFlLBOqxN8y8gf2Fb0MTUgVg==`.
Runtime `npm audit --omit=dev` reports zero vulnerabilities; this is not a release
security Gate result. Validation uses the reviewed Node 24.21.0/npm 11.19.0
runtime and Chromium cache, and a worktree-local Python 3.13.16 for real auth.

## Test and manual evidence

- Initial component/client tests failed before implementation; router tests
  separately failed before the router existed. A chart basis/strategy assertion
  failed before the explicit display binding was added.
- Real-session browser validation initially failed without the same-origin
  auth proxy, then passed after the loopback proxy was added.
- Final `npm test -- --run`: 13 passed. Final `npm run build`: PASS (type checking
  and production bundle). Final `npm run test:e2e`: 4 passed in 19.8s, exit 0,
  with no retries. Tests cover the exact nine-link order, every placeholder,
  keyboard navigation, narrow-width overflow, anonymous guard, failed credentials,
  password clearing, CSRF rejection/no write retry, logout and browser storage.
- The real-auth test creates a fresh synthetic owner and SQLite database below
  ignored `ops/local/.artifacts/wu-028-auth-*`, starts only its own loopback
  Waitress process, checks HttpOnly/SameSite session cookies, rotates the CSRF
  secret through real login, and verifies server AUTH_REQUIRED after logout.
  It stops only the process it created and preserves scratch databases. No real
  business database, owner or server deployment was touched.
- The first combined browser run exposed a test timing race: the route URL had
  changed before its navigation links were mounted. Replacing the immediate
  text snapshot with Playwright's retrying exact text assertion preserved all
  nine expected values/order and produced the final four-pass run.
- The original runtime test retains its empty-shell assertion against an explicit
  empty router fixture and its ECharts SVG/dispose assertions. The WU-001
  production-empty smoke assertion advances to the real WU-028 anonymous-login
  contract; it strictly requires no navigation plus the login form.

Logs remain locally under ignored `ops/local/wu-028-*.log`. Desktop 1440x950,
narrow 620x850 and real-session screenshots were visually inspected and copied
to ignored `ops/local/.artifacts/wu-028/evidence/`; keyboard focus and the explicit
unavailable state are visible and no horizontal overflow occurs at 620px.
jsdom emits non-fatal canvas measurement warnings in ECharts tests. Vite retains
the existing >500kB full Element Plus bootstrap chunk warning; build succeeds.

## Boundaries and rollback

No backend schema, auth permission, frozen baseline, manifest, research tree or
governance state was changed by this WU. Independent review and integration are
still required; mock/component validation is not full system acceptance. Source,
release and deployment Gates are NOT RUN and server deployment is NOT AUTHORIZED.
R0 rollback is an ordinary UI correction/revert that retains server authorization
and login protection and deletes no data.
