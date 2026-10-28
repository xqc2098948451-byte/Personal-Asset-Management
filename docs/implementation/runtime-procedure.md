# WU040 limited Linux test runtime candidate

Status: **code/template candidate only**. This procedure does not authorize a host change, a public listener, TLS trust, a real backup, scheduler activation, source collection, migration of an existing database, or production deployment. The WU039 independent copy and Gate5 remain blocked.

## Admission before any server write

Record the exact main SHA, approved test origin and allowed client addresses, trusted certificate issuer/profile, test period, storage quota, resource ceiling, dedicated account, and rollback owner. Verify host firewall **and** cloud security group with the authorized administrator. UDR-001 and the specific sudo/account/systemd/Caddy permissions must be explicit. Stop if any item is unknown. Existing `nginx` must not be reconfigured or replaced implicitly.

The templates in `ops/server/` contain `@...@` tokens. Resolve them to reviewed absolute paths and an HTTPS origin with a trusted certificate. `Caddyfile.in` binds only `127.0.0.1`; an SSH tunnel may be used after TLS trust is approved. The origin, certificate SAN, `PAM_TEST_ORIGIN`, browser URL, and `PAM_HTTPS_URL` must agree. Do not use `curl -k`, `tls internal`, or a global CA import as a shortcut. A public listener needs a separate approved change.

## Isolated topology and permissions

Choose actual paths only after host review. Use separate `release`, `data`, and `config` roots owned by the dedicated non-root test account. Suggested **roles**, not approved paths:

| Role | Owner / mode | Web access |
| --- | --- | --- |
| Release and `frontend/dist` | test account, read-only after build | Caddy reads only `dist` |
| Data root and `sqlite/`, `evidence/body/`, `backup-staging/`, `restore-tests/`, `logs/` | test account, `0700` | none |
| Test SQLite | test account, `0600` | none |
| Config root, `web.env`, certificate key | test account, `0700` root / `0600` files | none |

The three unit templates cap web at 768 MiB/one CPU and Caddy at 192 MiB/half CPU, with bounded tasks and file size. A total data quota and free-space threshold must be configured and verified at the host filesystem level before deployment; the unit file's `LimitFSIZE` is only a per-file bound. Record the numeric quota and monitoring/stop policy in the deployment evidence. Do not derive it from the host's currently free space.

## Build and initialize a **new** synthetic test database

Use Python 3.13 in an independent venv. Install `backend/requirements.lock` with `pip install --require-hashes -r requirements.lock`; record Python, pip, Django, DRF and Waitress exact versions and binary hashes. Build with the version of Node/npm declared in `frontend/package.json`, `npm ci`, `npm run lint`, `npm run build`; record `dist` hashes. Do not serve Vite or a mock API.

Create `web.env` outside the release with a new random test-only secret. Set `DJANGO_SETTINGS_MODULE=pam.config.production`, `PAM_ENVIRONMENT=isolated_linux_test`, the reviewed roots and test origin. The configuration rejects a missing/short key, non-HTTPS origin, missing/relative DB, and colocated release/data. The preflight rejects root, wrong private owner/mode, SQLite corruption/FK error, a non-DELETE journal, and a migration set different from the pinned code. It opens SQLite read-only and does not migrate.

Only for a **verified new empty file** under the approved data root, create the file mode `0600`, then explicitly run `python manage.py migrate --noinput` using the test environment. Record the command, migration file hashes, `sqlite_master` schema digest, DB file SHA-256, owner/mode, and result in `synthetic-database-init.json`. Use `python manage.py bootstrap_owner` with hidden interactive input and a unique synthetic password. Never put it in shell arguments or evidence. No runtime unit or start script invokes either command. Never point these commands at an existing or production database.

Run `python -m pam.config.preflight` from `backend/` with the same environment. Review `caddy validate` and `systemd-analyze verify` results for the resolved templates before installing any user units. The scheduler template has no install target, refuses manual start, and requires a separately approved activation marker; leave it uninstalled. Install and start only the approved web/Caddy user units. `ops/server/control.sh start|stop|status|health` controls those units; `health` uses the trusted TLS chain. After testing, stop services and verify ports/processes, retaining the authorized synthetic DB and evidence. Rollback means stop services and restore the prior release/config binding without changing data; a schema mismatch stops rather than downgrades the DB.

## Verification boundaries

Browser smoke must use the live HTTPS origin and real test API: login/logout, session/CSRF, all nine navigation pages, core DTOs, persistence across service restart, honest backup/scheduler/UNKNOWN status, and absence of data/log exposure. Confirm Caddy only listens on the approved loopback port and Waitress only on loopback. Save component versions, release/config/topology hashes, service start/stop/restart and negative test results. Linux runtime smoke is separate from Gate1–9 acceptance. WU039 Phase 2, independent backup/restore, source collection, scheduler activation, retention/GC and destructive recovery each require their own authorization.
