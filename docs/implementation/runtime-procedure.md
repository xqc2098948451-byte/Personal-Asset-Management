# WU040 limited Linux test runtime

This is a non-production candidate. WU039 Phase 2, the independent copy and Gate5 remain blocked. A running test instance does not complete WU040 or Gate1–9.

## Owner-approved profile

Use the existing tencent-pam host, its public IPv4 on TCP 443, a free publicly trusted IP certificate and automatic renewal. No domain is required. The cloud firewall permits TCP 443 for ACME TLS-ALPN validation; Caddy restricts application HTTP requests to the approved current owner address and loopback. Bind Caddy only to the verified local IPv4 carrying the cloud NAT mapping and 127.0.0.1, not a wildcard/IPv6 listener. Waitress listens only on 127.0.0.1:18000. No HTTP redirect listener or HTTP/3 UDP listener is created. Actual addresses and the seven-day expiry are recorded in the private deployment manifest.

Use pamtest and /home/pamtest/pam-wu040. The browser receives a public certificate, without private CA installation or certificate-warning bypass. Caddy uses the explicit ACME shortlived profile with only tls-alpn-01. Verify issuance, chain, IP SAN, validity and renewal configuration before handing over the URL. The monthly traffic allowance is 500 GB as reported by Owner. No new cloud instance, disk, domain or paid subscription is authorized. Preserve the existing nginx service and unrelated configuration.

## Paths and permissions

| Role | Binding / permissions |
| --- | --- |
| Release | releases/<candidate-sha>/, pinned code and production frontend/dist; read-only after preparation |
| Runtime | runtime/, independent Python 3.13 venv and verified Caddy 2.11.7 |
| Data | data/, including sqlite/, evidence/body/, logs/, tmp/, backup-staging/, restore-tests/; private directories 0700 |
| Config | separate config/ root 0700; web.env, Caddy configuration and manifests 0600 |
| Secrets | separate secrets/ root 0700, files 0600; outside the static web root |
| SQLite | new synthetic data/sqlite/pam-test.sqlite3, 0600, FK enabled, DELETE journal |

Existing data is never migrated, replaced or imported. Rollback stops services and selects a previous reviewed release/config while preserving data. A schema mismatch stops instead of downgrading the database.

## Bounded administrator preparation

admin-prepare.sh inspect reads linger, UFW/nft and port 443. After Caddy is at the exact approved runtime path, prepare opens the destination directory by stable file descriptor, checks a bounded snapshot of the binary against the pinned SHA-256, and stages the verified bytes in a root-private temporary directory. Only there does it set root ownership/0755 and cap_net_bind_service=ep; atomic same-filesystem replacement into the held destination directory finishes installation. No privileged path mutation follows the replacement. It also enables lingering and adds TCP 443 only if UFW is already active; it never enables an inactive firewall, alters SSH, grants sudo, changes system Python or modifies nginx.

Caddy runs as pamtest using a user service. Its unit needs NoNewPrivileges=no to acquire the binary's sole file capability at exec; do not add namespace/seccomp options that prevent acquisition. Verify the process UID and effective capability set after start. The API and storage guard keep NoNewPrivileges=yes. No application process runs as root.

Install only pam-web.service, pam-caddy.service, the stop-only storage guard and the test-expiry timer under ~/.config/systemd/user/. The application scheduler template stays uninstalled, disabled and unstarted. Infrastructure timers perform no collection, retention/GC, backup or restore.

## Build and explicit synthetic initialization

Use Python 3.13.16 with an independent venv and hash-enforced backend/requirements.lock. Record interpreter, SQLite, Django, DRF, Waitress and binary hashes. Node is needed only on the build machine: use reviewed Node/npm, npm ci, npm run lint and npm run build, then transfer the hashed production dist. Do not run Vite or a mock API.

Create a private test-only web.env with a random dedicated secret and actual reviewed roots/origin. With that protected environment, verify the DB path does not exist, create an empty 0600 file, and explicitly run python manage.py migrate --noinput. Save the command, migration hashes, SQLite schema digest, DB SHA-256 and permissions. Never run this operation on an existing database. Bootstrap the single synthetic owner through the existing management command with hidden password input. Passwords do not enter commands, logs, Git or receipts.

From the pinned release backend directory run python -m pam.config.preflight --release-root <exact-release> --config-root <exact-config> --data-root <exact-data> --test-root <exact-test-root>. It binds all unit arguments, the environment, actual module path, working directory and monitored layout; checks ownership/modes, existing SQLite integrity/FK/journal and the exact migration set; and performs no migration. Resolve every template token, validate Caddy configuration, and run systemd-analyze --user verify on rendered units before installation.

## Lifecycle, budgets and expiry

Web is capped at 768 MiB and 75% of one CPU; Caddy at 192 MiB and 25%. Total budget is below 1 GiB and one CPU. Code/runtime has a 4 GiB monitored budget, data/config/secrets 2 GiB, and host free space must remain at least 10 GiB. Per-file limit is 1 GiB. A once-per-minute storage guard stops only these test services on over-budget or measurement failure, without deleting data. This is not a filesystem hard quota; short overshoot between checks is possible.

Export PAM_HTTPS_URL and, for host-local verification, PAM_HTTPS_RESOLVE=<public-ip>:443:127.0.0.1. Use sh ops/server/control.sh start|stop|status|health. Start reports success only after both units are active and trusted HTTPS /alive/ returns the exact constant. Failure stops units newly started by that invocation and preserves previously active ones. With Caddy admin off, configuration changes use a controlled restart rather than caddy reload.

Start Web/Caddy explicitly for this first test period; do not enable their automatic boot start. A private test-lifetime.json binds the root, start and expiry timestamps to an interval of at most seven days. Both service entry points reject expired windows; the minute guard also stops expired services, alongside the fixed persistent expiry timer. Expiry preserves data. A later extension requires Owner approval and an explicit updated lifetime binding. These checks prevent accidental restarts; hostile tampering by the same OS account controlling its own user units is outside this test profile's threat model. Two-month observation is not inferred from commits or installation; record actual start and obtain Owner confirmation separately.

## Live verification and handover

Use the real HTTPS origin and API for login/logout, Session/CSRF, all nine pages, DTO parsing, restart persistence, error recovery, honest backup/scheduler/UNKNOWN status and absence of private-directory exposure. Confirm listeners, process identity/capabilities/resource limits and final stop behavior. Preserve policy/pins/lifecycle/body/checkpoint state across restart. No cleanup operation is authorized.

Record local and Linux targeted results separately. Owner requested no full-suite rerun in this phase. Independent code review and fresh candidate push verification remain required. Real source collection, application scheduler activation, actual backup/restore, destructive drills and formal production need separate authorization.
