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

Install only pam-web.service, pam-caddy.service, the stop-only storage guard and the test-expiry timer under ~/.config/systemd/user/. The application scheduler template stays uninstalled, disabled and unstarted. Infrastructure timers perform no collection, business retention/GC, backup or restore. The existing storage guard service invokes host logrotate only after the lifetime/storage check succeeds; its scope is the two fixed private operational output files.

## Build and explicit synthetic initialization

Use Python 3.13.16 with an independent venv and hash-enforced backend/requirements.lock. Record interpreter, SQLite, Django, DRF, Waitress and binary hashes. Node is needed only on the build machine: use reviewed Node/npm, npm ci, npm run lint and npm run build, then transfer the hashed production dist. Do not run Vite or a mock API.

Create a private test-only web.env with a random dedicated secret and actual reviewed roots/origin. With that protected environment, verify the DB path does not exist, create an empty 0600 file, and explicitly run python manage.py migrate --noinput. Save the command, migration hashes, SQLite schema digest, DB SHA-256 and permissions. Never run this operation on an existing database. Bootstrap the single synthetic owner through the existing management command with hidden password input. Passwords do not enter commands, logs, Git or receipts.

From the pinned release backend directory run python -m pam.config.preflight --release-root <exact-release> --config-root <exact-config> --data-root <exact-data> --test-root <exact-test-root>. It binds all unit arguments, the environment, actual module path, working directory and monitored layout; checks ownership/modes, existing SQLite integrity/FK/journal and the exact migration set; and performs no migration. Resolve every template token, validate Caddy configuration, and run systemd-analyze --user verify on rendered units before installation.

## Lifecycle, budgets and expiry

Web is capped at 768 MiB / 69% of one CPU; Caddy at 192 MiB / 25%; the storage/log guard at 32 MiB / 5%; expiry at 16 MiB / 1%. Their summed limits are 1008 MiB and 100% of one CPU. Guard/expiry have bounded task counts and 45-second start timeouts. Code/runtime has a 4 GiB monitored budget, data/config/secrets 2 GiB, and host free space must remain at least 10 GiB. Per-file limit is 1 GiB. A once-per-minute storage guard stops only these test services on over-budget or measurement failure, without deleting data. This is not a filesystem hard quota; short overshoot between checks is possible.

Export PAM_HTTPS_URL and, for host-local verification, PAM_HTTPS_RESOLVE=<public-ip>:443:127.0.0.1. Use sh ops/server/control.sh start|stop|status|health. Start reports success only after both units are active and trusted HTTPS /alive/ returns the exact constant. Failure stops units newly started by that invocation and preserves previously active ones. With Caddy admin off, configuration changes use a controlled restart rather than caddy reload.

Start Web/Caddy explicitly for this first test period; do not enable their automatic boot start. A private test-lifetime.json binds the root, start and expiry timestamps to an interval of at most seven days. Both service entry points reject expired windows; the minute guard also stops expired services, alongside the fixed persistent expiry timer. Expiry preserves data. A later extension requires Owner approval and an explicit updated lifetime binding. These checks prevent accidental restarts; hostile tampering by the same OS account controlling its own user units is outside this test profile's threat model. Two-month observation is not inferred from commits or installation; record actual start and obtain Owner confirmation separately.

## Live verification and handover

Use the real HTTPS origin and API for login/logout, Session/CSRF, all nine pages, DTO parsing, restart persistence, error recovery, honest backup/scheduler/UNKNOWN status and absence of private-directory exposure. Confirm listeners, process identity/capabilities/resource limits and final stop behavior. Preserve policy/pins/lifecycle/body/checkpoint state across restart. No cleanup operation is authorized.

Record local and Linux targeted results separately. Owner requested no full-suite rerun in this phase. Independent code review and fresh candidate push verification remain required. Real source collection, application scheduler activation, actual backup/restore, destructive drills and formal production need separate authorization.


## Operational output rotation and release/status contracts

Precreate only data/logs/web.log and data/logs/caddy.log as 0600 under the existing 0700 private log directory before starting the new units. Render logrotate.conf.in into config/logrotate.conf (0600), keeping its two literal paths, 1 MiB threshold and three archives. The existing once-per-minute guard runs /usr/sbin/logrotate with config/logrotate.state after its check succeeds. Use the existing root-owned host logrotate 3.21.0 and gzip; no package installation or new daemon is required. Both service streams append to these operational files, with stderr sharing stdout. Caddy HTTP access logging stays off. Journald retains unit lifecycle records under the host's existing policy; this change makes no claim to impose a host-wide journal quota.

If the guard unit fails, including an OOM, timeout or logrotate error, its OnFailure handler invokes the existing pam-test-expiry.service to stop only Web/Caddy. OOMPolicy=stop terminates the guard's remaining processes before failure handling. The same expiry service retains its fixed scheduled invocation; no new service or business job is introduced. Verify the failure path using a bounded temporary ExecStart failure override, then remove that exact override, reload and restore healthy services without changing data or lifetime.

copytruncate keeps the open service file descriptor valid, but a short copy/truncate race can lose operational output; these files are diagnostics, never durable business/audit evidence. This is threshold-based rotation, not a hard per-log quota. The existing storage stop guard remains the outer budget boundary. Rotate only these two files and their fixed numbered archives; never point this configuration at SQLite, body, evidence, history, backup, or arbitrary wildcard paths. Do not use forced rotation against live service output for testing. The real rotation acceptance test uses only its own temporary logs and sentinel data.

release-candidate.schema.json defines ReleaseCandidateManifest; linux-test-runtime-status.schema.json defines LinuxTestRuntimeStatus. Deliver their observed JSON artifacts with SHA-256 bindings to separate live backend/frontend refs, migration/calculator/adapter/dist/lock/config files, runtime versions, exact roots/listeners, authorization and unchanged expiry. These are operator artifacts, not public HTTP endpoints. Omit credentials, secret contents, cookies and tokens. Status separates constant liveness, database integrity, authenticated HTTPS API, scheduler NO_LEASE and unactivated source validation. A manifest or healthy page cannot grant any Gate PASS.

Before an operational rollout, snapshot the old unit/config bytes privately, stop Caddy then Web, verify readonly durable-state fingerprints, select the new exact backend root and update only its explicit release binding. Preserve the current frontend dist root unless its artifact actually changes. Run read-only schema preflight, Caddy validate, systemd-analyze --user verify, and guard check-only before daemon-reload/start. Never run migrate or VACUUM on the current database. Verify trusted HTTPS readiness and durable state. For rollback, stop Caddy/Web, restore the previous unit/config bytes and release binding, daemon-reload, run the same preflight and start/verify. Do not restore an old database or downgrade schema. Fail closed on schema mismatch. Preserve original lifetime, data roots, secret, ACL and disabled scheduler.

The nonempty-state acceptance uses an exclusively synthetic scratch database/body tree, disabled job definition, committed batch/checkpoint, durable policy/pin, and interrupted PRUNING intent. It runs real backend processes across old/new/old release roots and compares all rows, schema and body hashes without resuming work. Explicit PRUNING recovery is covered separately by the unchanged retention tests; startup must not perform that recovery automatically.

Record user-systemd process parent/cgroup, linger and a host-side authenticated probe after the SSH launcher disconnects. These prove structural independence. The contract's literal desktop-close manual step remains NOT_PERFORMED until Owner actually closes Codex Desktop, signs in through a separate browser and confirms the result; do not describe structural checks as an executed desktop-close test.
