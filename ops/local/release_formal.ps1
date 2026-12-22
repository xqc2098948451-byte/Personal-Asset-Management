<#
.SYNOPSIS
  Build and release a version of Personal-Asset-Management to tencent-pam.
.DESCRIPTION
  Use an existing version tag or an explicit full commit SHA.
  Check that commit's VERSION and CI, then build from its tracked files.
  Stage a fresh release, check collection is idle, and verify after switching.
  Keep the current and previous releases after successful verification.
  EnableAnnouncementSplit binds the independent announcement schedules during
  the same switch and restores the old admission if verification fails.
  EnableRollingAnnouncementSplit admits the dividend and gold jobs in the same switch.
  EnableDailyBackup activates the prepared formal backup timer after release verification.
  New and enabled timers require preflight before cutover. Only applied migrations
  authorize a schema refresh for catalog drift or mismatched column privileges.
  SyncAndroid forces an Android release. SkipAndroid takes precedence and deploys Web only.
  With neither switch, frontend changes trigger Android publication after Web verification.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^v[0-9]+\.[0-9]+\.[0-9]+$')]
    [string]$Version,

    [ValidatePattern('^[a-z][a-z0-9_]*$')]
    [string[]]$MigrateApps = @(),

    [switch]$EnableAnnouncementSplit,
    [switch]$EnableRollingAnnouncementSplit,
    [switch]$EnableDailyBackup,
    [switch]$SkipCiCheck,
    [switch]$SkipIdleCheck,
    [switch]$AllowDirty,
    [switch]$SyncAndroid,
    [switch]$SkipAndroid,
    [switch]$ForceFrontendBuild,
    [ValidateRange(0, 2147483647)]
    [int]$AndroidVersionCode = 0,
    [ValidatePattern('^[0-9a-f]{40}\z', Options = 'None')]
    [string]$SourceSha,
    [string]$AndroidNotes
)

$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$WorkRoot = if ($env:PAM_RELEASE_WORK_ROOT) { $env:PAM_RELEASE_WORK_ROOT } else { 'D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6' }

if (-not $AllowDirty) {
    $Changes = git -C $RepoRoot status --porcelain --untracked-files=normal
    if ($LASTEXITCODE -ne 0) { throw 'Failed to check working tree status.' }
    if ($Changes) { throw 'Working tree is dirty. Use -AllowDirty to build only the selected commit.' }
}

$Revision = if ($SourceSha) { $SourceSha } else { "refs/tags/$Version" }
$Sha = git -C $RepoRoot rev-parse --verify "${Revision}^{commit}"
if ($LASTEXITCODE -ne 0 -or $Sha -cnotmatch '^[0-9a-f]{40}$' -or ($SourceSha -and $Sha -cne $SourceSha)) {
    throw "Cannot resolve $Revision. Supply an immutable source commit or an existing version tag."
}
$FileVersion = git -C $RepoRoot show "${Sha}:VERSION"
if ($LASTEXITCODE -ne 0) { throw "Failed to read VERSION at $Sha." }
$FileVersion = ($FileVersion -join "`n").Trim()
if ($FileVersion -cne $Version -and ($SourceSha -or $FileVersion -cne $Version.Substring(1))) {
    throw "VERSION at $Sha must match $Version."
}

function Test-ReleaseDiff([string]$Base, [string[]]$Paths) {
    git -C $RepoRoot diff --quiet "$Base..$Sha" -- @Paths
    if ($LASTEXITCODE -notin 0, 1) { throw "Cannot compare $Base..$Sha for $Paths." }
    return $LASTEXITCODE -eq 1
}

function Assert-ContractCoverage([string]$Workflow, [string[]]$Paths) {
    if ($Runs.workflowName -contains $Workflow) { return }
    if (-not (Test-ReleaseDiff $PreviousWebSha $Paths)) { return }

    # Walk mainline history in order. A green run on a sibling branch is insufficient.
    $Parents = git -C $RepoRoot rev-list --first-parent --skip=1 "$PreviousWebSha..$Sha"
    if ($LASTEXITCODE -ne 0) { throw 'Cannot enumerate contract history.' }
    foreach ($Parent in $Parents) {
        $History = gh run list --commit $Parent --json workflowName,status,conclusion
        if ($LASTEXITCODE -ne 0) { throw "Cannot read CI history at $Parent." }
        $Green = ($History | ConvertFrom-Json) | Where-Object {
            $_.workflowName -eq $Workflow -and $_.status -eq 'completed' -and $_.conclusion -eq 'success'
        }
        if ($Green) {
            if (Test-ReleaseDiff $Parent $Paths) { break }
            Write-Host "$Workflow covered by $Parent."
            return
        }
    }
    throw "Missing cumulative CI coverage for $Workflow at $Sha."
}

$Timer = [Diagnostics.Stopwatch]::StartNew()
function Write-StageTime([string]$Name) {
    Write-Host "[TIMING] $Name $($Timer.ElapsedMilliseconds) ms"
    $Timer.Restart()
}

$AutoAndroid = -not ($SkipAndroid -or $SyncAndroid)
$PreviousWebSha = $null
$WebBase = 'unchecked'
$AndroidBaseRelease = 'unchecked'
if ($AutoAndroid -or -not $ForceFrontendBuild -or -not $SkipCiCheck) {
    $Probe = 'set -e; if test -e /home/pamtest/pam-formal-current || test -L /home/pamtest/pam-formal-current; then readlink -e /home/pamtest/pam-formal-current; else echo absent; fi'
    if ($AutoAndroid) {
        $Probe += '; if test -f /home/pamtest/pam-formal/downloads/version.json; then cat /home/pamtest/pam-formal/downloads/version.json; fi'
    }
    $Reply = @(ssh tencent-pam $Probe)
    if ($LASTEXITCODE -ne 0 -or !$Reply.Count) { throw 'Failed to probe formal release.' }
    $WebBase = ''
    if ($Reply[0] -cne 'absent') {
        if ($Reply[0] -cnotmatch '^/home/pamtest/pam-formal-releases/(?<release>(?<sha>[0-9a-f]{40})(?:\.candidate-[0-9a-f]{32}(?:/\k<sha>)?)?)\z') {
            throw 'The current formal release path does not identify a commit for Android sync.'
        }
        $PreviousWebSha = $Matches['sha']
        $WebBase = $Matches['release']
    }
    if ($AutoAndroid) {
        $AndroidBaseRelease = $WebBase
        $Metadata = $Reply | Select-Object -Skip 1
    }
}

if (-not $SkipCiCheck) {
    Write-Host "Checking GitHub Actions CI for $Sha ..."
    Push-Location $RepoRoot
    try {
        $RunJson = gh run list --commit $Sha --json workflowName,status,conclusion
        if ($LASTEXITCODE -ne 0) { throw "Failed to read CI runs for $Sha." }
        $Runs = @(($RunJson | ConvertFrom-Json))
        if ($Runs.Count -eq 0) { throw "No GitHub Actions runs found for $Sha." }
        foreach ($Run in $Runs) {
            if ($Run.status -ne 'completed' -or $Run.conclusion -ne 'success') {
                throw "CI check not green: $($Run.workflowName) status=$($Run.status) conclusion=$($Run.conclusion)"
            }
        }
        if ($PreviousWebSha) {
            Assert-ContractCoverage 'Frontend product contracts' @('frontend/', 'backend/tests/fixtures/')
            Assert-ContractCoverage 'Backend product contracts' @('backend/', 'ops/server/', 'ops/tests/')
        }
    } finally {
        Pop-Location
    }
}
Write-StageTime 'CI and baseline'

$ReuseFrontend = $false
if (-not $ForceFrontendBuild -and $PreviousWebSha) {
    $ReuseFrontend = -not (Test-ReleaseDiff $PreviousWebSha @('frontend/', 'backend/pam/market/data/', 'backend/tests/fixtures/'))
}
$PublishAndroid = $false
$AndroidSigningScript = 'D:\AI-Collaboration\secrets\pam-android-signing.ps1'
if (-not $SkipAndroid) {
    if ($SyncAndroid -or -not $PreviousWebSha) {
        $PublishAndroid = $true
    } else {
        # Only a successfully published APK advances the Android baseline.
        $PreviousSha = if ($Metadata) { (($Metadata -join "`n") | ConvertFrom-Json).source_sha }
        if ($null -eq $PreviousSha) {
            # First publication or legacy metadata without a known source.
            $PublishAndroid = $true
        } else {
            if ($PreviousSha -isnot [string] -or $PreviousSha -cnotmatch '^[0-9a-f]{40}\z') {
                throw 'Invalid Android source_sha. Select -SyncAndroid or -SkipAndroid.'
            }
            git -C $RepoRoot diff --quiet "${PreviousSha}^{commit}" $Sha -- frontend/
            if ($LASTEXITCODE -notin 0, 1) {
                throw "Failed to compare frontend changes from $PreviousSha. Fetch the Android commit or select -SyncAndroid or -SkipAndroid."
            }
            $PublishAndroid = $LASTEXITCODE -eq 1
        }
    }
    if ($PublishAndroid -and -not (Test-Path -LiteralPath $AndroidSigningScript -PathType Leaf)) {
        throw "Android signing script not found at $AndroidSigningScript. Use -SkipAndroid to deploy Web only."
    }
}

$Attempt = [guid]::NewGuid().ToString('N')
$StageLocal = Join-Path $WorkRoot "release-$Version-$Attempt"
$BuildRoot = Join-Path $StageLocal 'build'
New-Item -ItemType Directory -Path $BuildRoot -Force | Out-Null
$BuildArchive = Join-Path $StageLocal 'build-input.tar'
$SourceArchive = Join-Path $StageLocal 'source.tar.gz'
$DistArchive = Join-Path $StageLocal 'frontend-dist.tar.gz'

if (-not $ReuseFrontend) {
    # vue-tsc also reads the tracked backend JSON fixtures imported by frontend specs.
    git -C $RepoRoot -c core.autocrlf=false archive --format=tar "--output=$BuildArchive" $Sha -- frontend backend/pam/market/data backend/tests/fixtures
    if ($LASTEXITCODE -ne 0) { throw 'Failed to archive frontend build inputs.' }
    tar -xf $BuildArchive -C $BuildRoot
    if ($LASTEXITCODE -ne 0) { throw 'Failed to extract frontend build inputs.' }
    $Frontend = Join-Path $BuildRoot 'frontend'
    $NpmCache = Join-Path $WorkRoot '.npm-cache'
    $SavedOrigin = $env:VITE_API_ORIGIN
    try {
        $env:VITE_API_ORIGIN = $null
        npm.cmd --prefix $Frontend ci --engine-strict=false --prefer-offline --cache $NpmCache
        if ($LASTEXITCODE -ne 0) { throw 'Frontend npm ci failed.' }
        # package.json runs vue-tsc --noEmit followed by vite build.
        npm.cmd --prefix $Frontend run build -- --outDir dist
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $Frontend 'dist\index.html') -PathType Leaf)) {
            throw 'Frontend build failed or did not produce dist/index.html.'
        }
    } finally {
        $env:VITE_API_ORIGIN = $SavedOrigin
    }
}

$RuntimePaths = @(
    'backend/manage.py', 'backend/pam', 'backend/pyproject.toml',
    'backend/requirements.lock', 'backend/requirements-postgresql.lock',
    'ops/server', ':(exclude)ops/server/role_baseline', 'VERSION'
)
git -C $RepoRoot -c core.autocrlf=false archive --format=tar.gz "--output=$SourceArchive" $Sha -- @RuntimePaths
if ($LASTEXITCODE -ne 0) { throw 'Failed to archive release source.' }
$Uploads = @($SourceArchive)
if (-not $ReuseFrontend) {
    tar -czf $DistArchive -C $Frontend dist
    if ($LASTEXITCODE -ne 0) { throw 'Failed to archive the new frontend build.' }
    $Uploads += $DistArchive
}
Write-StageTime 'Local build'

$RemoteStage = "/home/pamtest/pam-formal-staging/$Version-$Sha-$Attempt"
ssh tencent-pam "umask 077 && mkdir -- '$RemoteStage'"
if ($LASTEXITCODE -ne 0) { throw 'Remote staging directory creation failed.' }
scp @Uploads "tencent-pam:$RemoteStage/"
if ($LASTEXITCODE -ne 0) { throw 'SCP upload failed.' }
Write-StageTime 'Upload'

$RemoteTemplate = @'
set -euo pipefail
SHA="__SHA__"
STAGE="__STAGE__"
ATTEMPT="__ATTEMPT__"
RELEASES="/home/pamtest/pam-formal-releases"
CURRENT="/home/pamtest/pam-formal-current"
PY="/home/pamtest/pam-formal-runtime/venv/bin/python"
BOOT_FILE="/home/pamtest/pam-formal-staging/config/bootstrap.private"
MIGRATE_APPS="__MIGRATE_APPS__"
SKIP_IDLE="__SKIP_IDLE__"
ENABLE_ANNOUNCEMENT_SPLIT="__ANNOUNCEMENT_SPLIT__"
ENABLE_ROLLING_ANNOUNCEMENT_SPLIT="__ROLLING_ANNOUNCEMENT_SPLIT__"
ENABLE_DAILY_BACKUP="__DAILY_BACKUP__"
ANDROID_BASE_RELEASE="__ANDROID_BASE_RELEASE__"
WEB_SCHEDULER=(pam-formal-web.service pam-formal-scheduler.service)

WEB_BASE="__WEB_BASE__"
REUSE_FRONTEND="__REUSE_FRONTEND__"
resolve_previous() {
  PREV_REL=""
  if [[ -L "${CURRENT}" ]]; then
    PREV_REL="$(readlink -e -- "${CURRENT}")"
    [[ -d "${PREV_REL}/backend" ]]
  elif [[ -e "${CURRENT}" ]]; then
    echo "The current path must be a release symlink." >&2
    exit 1
  fi
  local previous="${PREV_REL#"${RELEASES}/"}"
  if [[ ( "${WEB_BASE}" != unchecked && "$previous" != "${WEB_BASE}" ) ||
        ( "${ANDROID_BASE_RELEASE}" != unchecked && "$previous" != "${ANDROID_BASE_RELEASE}" ) ]]; then
    echo "The current release changed after preflight. Retry the formal release." >&2
    exit 1
  fi
}

resolve_previous
STAGED_BASE="$PREV_REL"
echo "=== Staging __VERSION__ (${SHA}) ==="
[[ "$SHA" =~ ^[0-9a-f]{40}$ && "$ATTEMPT" =~ ^[0-9a-f]{32}$ ]]
CANDIDATE="${RELEASES}/${SHA}.candidate-${ATTEMPT}"
# Reserve before mkdir so a concurrent pruner never sees an unprotected candidate.
RESERVATION="${CANDIDATE}.staging"
mkdir -- "$RESERVATION"
trap 'rmdir -- "$RESERVATION"' EXIT
mkdir -- "${CANDIDATE}"
trap 'rm -rf -- "$CANDIDATE"; rmdir -- "$RESERVATION"' EXIT
REL="${CANDIDATE}/${SHA}"
mkdir -- "$REL"
tar -xzf "${STAGE}/source.tar.gz" -C "${REL}"
if [[ "$REUSE_FRONTEND" == 1 ]]; then
  [[ -n "$PREV_REL" && -d "${PREV_REL}/frontend" && ! -L "${PREV_REL}/frontend" ]]
  unexpected="$(find "${PREV_REL}/frontend" ! -type f ! -type d -print -quit)"
  [[ -z "$unexpected" ]]
  cp -aT -- "${PREV_REL}/frontend" "${REL}/frontend"
  cmp -s "${PREV_REL}/frontend/index.html" "${REL}/frontend/index.html"
else
  tar -xzf "${STAGE}/frontend-dist.tar.gz" -C "${REL}"
  mv -T -- "${REL}/dist" "${REL}/frontend"
fi
test "$(tr -d '\r' < "${REL}/VERSION")" = "__FILE_VERSION__"
printf '%s\n' "__VERSION__" > "${REL}/VERSION"
test -s "${REL}/frontend/index.html"
test -f "${REL}/ops/server/formal/verify_release.py"
find "${REL}/frontend" -type d -exec chmod 755 {} +
find "${REL}/frontend" -type f -exec chmod 644 {} +

# Serialize link changes, verification and pruning across release attempts.
exec 9>"${RELEASES}/.release.lock"
flock -n 9 || { echo "Another formal release is in progress." >&2; exit 1; }
resolve_previous
[[ "$PREV_REL" == "$STAGED_BASE" ]] || { echo 'Release changed during staging.' >&2; exit 1; }

set -a
source /home/pamtest/pam-formal/config/web.env
set +a
: "${PAM_FORMAL_ORIGIN:?Missing formal HTTPS origin}"
export PAM_ENVIRONMENT=formal
export DJANGO_SETTINGS_MODULE=pam.config.formal
export PAM_FORMAL_OPERATIONS_ROOT=/home/pamtest/pam-formal/operations
export LD_LIBRARY_PATH=/home/pamtest/pam-formal-runtime/postgresql/lib/x86_64-linux-gnu

check_idle() {
  if [[ "${SKIP_IDLE}" == 1 ]]; then
    echo "Formal idle check bypassed by -SkipIdleCheck." >&2
  else
    if [[ "$(systemctl --user show pam-formal-daily-backup.service --property=ActiveState --value)" =~ ^(active|activating|deactivating)$ ]]; then
      echo 'Formal backup is running. Retry after native recovery verification.' >&2
      return 1
    fi
    (cd "${REL}/backend" && "${PY}" -B manage.py check_formal_release_idle)
  fi
}

IRREVERSIBLE="${STAGE}/irreversible-migration"
MIGRATED="${STAGE}/applied-migration"
test ! -e "${MIGRATED}"
if [[ -n "${MIGRATE_APPS}" ]]; then
  check_idle
  if grep -q '=' "${BOOT_FILE}"; then
    BOOT_PASS="$(grep -m 1 -E 'PASSWORD|PASS' "${BOOT_FILE}" | cut -d= -f2- | tr -d '\r\n"\047')"
  else
    BOOT_PASS="$(tr -d '\r\n' < "${BOOT_FILE}")"
  fi
  test -n "${BOOT_PASS}"
  for app in ${MIGRATE_APPS}; do
    (
      cd "${REL}/backend"
      PAM_FORMAL_PG_USER=pam_formal_bootstrap PAM_FORMAL_PG_PASSWORD="${BOOT_PASS}" \
        "${PY}" -B - "${app}" "${IRREVERSIBLE}" "${MIGRATED}" <<'PY'
import sys
from pathlib import Path

import django

django.setup()
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

app, irreversible, migrated = sys.argv[1:]
executor = MigrationExecutor(connection)
targets = executor.loader.graph.leaf_nodes(app)
if not targets:
    raise SystemExit(f"No migration targets for {app}")
plan = executor.migration_plan(targets)
if any(backwards for _, backwards in plan):
    raise SystemExit(f"Refusing backward migrations for {app}")
if any(not operation.reversible for migration, _ in plan for operation in migration.operations):
    # A failed non-atomic migration may have applied some operations.
    Path(irreversible).touch()
call_command("migrate", app, interactive=False)
if plan:
    Path(migrated).touch()
PY
    )
  done
  unset BOOT_PASS
fi

# Check the candidate before switching services. Only an applied migration
# authorizes a single bootstrap refresh, never a routine backup or idle release.
BACKUP_TIMER=pam-formal-daily-backup.timer
backup_state="$(systemctl --user show "${BACKUP_TIMER}" --property=UnitFileState --value)"
if [[ "${ENABLE_DAILY_BACKUP}" == 1 || "${backup_state}" == enabled || "${backup_state}" == enabled-runtime ]]; then
  (
    cd "${REL}"
    backup_preflight() {
      "${PY}" -B -m ops.server.formal_native_backup preflight &&
        "${PY}" -B -m ops.server.formal.backup_daily check-schema
    }
    if ! receipt="$(backup_preflight 2>&1)"; then
      printf '%s\n' "${receipt}" >&2
      [[ -n "${MIGRATE_APPS}" && -f "${MIGRATED}" ]] || exit 1
      "${PY}" -B - "${receipt}" <<'PY'
import json
import sys

checks = [json.loads(line) for line in sys.argv[1].splitlines()]
if len(checks) == 2 and checks[0].get("status") == "PRECHECK_PASSED":
    checks = checks[1:]
if (len(checks) != 1 or checks[0].get("status") != "PRECHECK_REFUSED"
        or checks[0].get("reason") not in (
            "FORMAL_SOURCE_COLUMN_PRIVILEGES_MISMATCH", "FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED")):
    sys.exit("Backup readiness failed outside the authorized schema refresh scope.")
PY
      "${PY}" -B -m ops.server.formal.backup_daily refresh-schema
      backup_preflight
    else
      printf '%s\n' "${receipt}"
    fi
  )
fi

# Use the canonical directory if it is unused. A repeated SHA keeps its
# original directory intact and uses the same SHA under a unique parent.
CANONICAL="${RELEASES}/${SHA}"
if [[ ! -e "${CANONICAL}" && ! -L "${CANONICAL}" ]]; then
  mv -T -- "${REL}" "${CANONICAL}"
  rmdir -- "${CANDIDATE}"
  REL="${CANONICAL}"
fi
trap - EXIT
rmdir -- "$RESERVATION"

switch_current() {
  local target="$1" next="${CURRENT}.switch-${ATTEMPT}"
  ln -s -- "${target}" "${next}" && mv -Tf -- "${next}" "${CURRENT}"
}

configure_announcement_split() {
  (cd "${REL}/backend" && "${PY}" -B manage.py configure_formal_collection "$1" --database "${PAM_FORMAL_PG_DATABASE}")
}

wait_for_scheduler_lease() {
  (
    cd "${REL}/backend"
    "${PY}" -B manage.py shell --no-imports <<'PY'
from time import monotonic, sleep
from django.utils import timezone
from pam.jobs.models import SchedulerLease

deadline = monotonic() + 45
while SchedulerLease.objects.filter(expires_at__gt=timezone.now()).exists():
    if monotonic() >= deadline:
        raise SystemExit("Previous formal scheduler lease did not expire after stop.")
    sleep(1)
PY
  )
}

VERIFIED=0
SPLIT_NEEDS_ROLLBACK=0
ROLLING_SPLIT_NEEDS_ROLLBACK=0
GUARD_NEEDS_ROLLBACK=0
GUARD_TIMER=pam-formal-storage-guard.timer
GUARD_SERVICE=pam-formal-storage-guard.service
USER_UNITS="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"
BACKUP_SERVICE=pam-formal-daily-backup.service
BACKUP_NEEDS_ROLLBACK=0
CAPITAL_TIMER=pam-formal-capital-services.timer
CAPITAL_SERVICE=pam-formal-capital-services.service
CAPITAL_NEEDS_ROLLBACK=0

install_storage_guard() {
  GUARD_WAS_ACTIVE="$(systemctl --user is-active "${GUARD_TIMER}" || true)"
  GUARD_WAS_ENABLED="$(systemctl --user is-enabled "${GUARD_TIMER}" 2>/dev/null || true)"
  mkdir -- "${STAGE}/prior-storage-guard"
  for unit in "${GUARD_TIMER}" "${GUARD_SERVICE}"; do
    if [[ -e "${USER_UNITS}/${unit}" || -L "${USER_UNITS}/${unit}" ]]; then
      cp -a -- "${USER_UNITS}/${unit}" "${STAGE}/prior-storage-guard/"
    fi
  done
  GUARD_NEEDS_ROLLBACK=1
  for unit in "${GUARD_TIMER}" "${GUARD_SERVICE}"; do
    install -m 644 -T -- "${REL}/ops/server/formal/${unit}" "${USER_UNITS}/${unit}"
  done
  systemctl --user daemon-reload
  systemctl --user enable --now "${GUARD_TIMER}"
  systemctl --user start "${GUARD_SERVICE}"
}

restore_storage_guard() {
  systemctl --user stop "${GUARD_TIMER}" "${GUARD_SERVICE}" 2>/dev/null || true
  systemctl --user disable "${GUARD_TIMER}" 2>/dev/null || true
  for unit in "${GUARD_TIMER}" "${GUARD_SERVICE}"; do
    rm -f -- "${USER_UNITS}/${unit}" || return
    if [[ -e "${STAGE}/prior-storage-guard/${unit}" || -L "${STAGE}/prior-storage-guard/${unit}" ]]; then
      cp -a -- "${STAGE}/prior-storage-guard/${unit}" "${USER_UNITS}/" || return
    fi
  done
  systemctl --user daemon-reload || return
  if [[ "${GUARD_WAS_ENABLED}" == enabled ]]; then systemctl --user enable "${GUARD_TIMER}" || return; fi
  if [[ "${GUARD_WAS_ACTIVE}" == active ]]; then systemctl --user start "${GUARD_TIMER}" || return; fi
}

rollback_announcement_settings() {
  if (( SPLIT_NEEDS_ROLLBACK == 0 && ROLLING_SPLIT_NEEDS_ROLLBACK == 0 )); then return 0; fi
  systemctl --user stop pam-formal-scheduler.service || return
  if (( ROLLING_SPLIT_NEEDS_ROLLBACK == 1 )); then
    configure_announcement_split disable-rolling-announcement-split || return
  fi
  if (( SPLIT_NEEDS_ROLLBACK == 1 )); then
    (
      cd "${REL}/backend" &&
      "${PY}" -B manage.py shell --no-imports -c "from pam.market.fund_announcements import CURRENT_PARSER_VERSION; from pam.market.models import FundDisclosure; raise SystemExit(1 if FundDisclosure.objects.filter(payload__parser_version=CURRENT_PARSER_VERSION).exists() else 0)"
    ) && configure_announcement_split disable-announcement-split || return
  fi
}

rollback_on_failure() {
  local status=$?
  if (( status == 0 || VERIFIED == 1 )); then return; fi
  if [[ "$(readlink -f -- "${CURRENT}" || true)" != "${REL}" ]]; then return; fi
  if (( CAPITAL_NEEDS_ROLLBACK == 1 )); then
    systemctl --user disable --now "${CAPITAL_TIMER}" 2>/dev/null || true
    rm -f -- "${USER_UNITS}/${CAPITAL_TIMER}" "${USER_UNITS}/${CAPITAL_SERVICE}"
    systemctl --user daemon-reload || true
  fi
  if (( BACKUP_NEEDS_ROLLBACK == 1 )); then
    systemctl --user disable --now "${BACKUP_TIMER}" 2>/dev/null || true
    rm -f -- "${USER_UNITS}/${BACKUP_TIMER}" "${USER_UNITS}/${BACKUP_SERVICE}"
    systemctl --user daemon-reload || true
  fi
  if (( GUARD_NEEDS_ROLLBACK == 1 )) && ! restore_storage_guard; then
    echo 'Could not restore the previous storage guard units.' >&2
  fi
  if [[ -e "${IRREVERSIBLE}" || -z "${PREV_REL}" ]]; then
    echo "Automatic rollback unavailable: an irreversible migration may have run or no previous release exists." >&2
  elif ! rollback_announcement_settings; then
    systemctl --user start pam-formal-scheduler.service || true
    echo "Announcement split rollback failed before switching to the previous release." >&2
  elif switch_current "${PREV_REL}" && systemctl --user restart "${WEB_SCHEDULER[@]}"; then
    echo "Restored previous release: ${PREV_REL}" >&2
  else
    echo "Rollback failed; inspect the current link and web/scheduler units." >&2
  fi
  return "${status}"
}

echo "=== Checking idle and switching release ==="
check_idle
trap rollback_on_failure EXIT
switch_current "${REL}"
if [[ -f "${REL}/ops/server/formal/${GUARD_TIMER}" ]]; then
  install_storage_guard
fi
if [[ "${ENABLE_ANNOUNCEMENT_SPLIT}" == 1 || "${ENABLE_ROLLING_ANNOUNCEMENT_SPLIT}" == 1 ]]; then
  systemctl --user stop pam-formal-scheduler.service
  if [[ "${ENABLE_ANNOUNCEMENT_SPLIT}" == 1 ]]; then
    split_before="$(
      cd "${REL}/backend"
      "${PY}" -B manage.py shell --no-imports -c "from pam.jobs.formal_collection_scope import require_collection; from pam.core.values import utc_now; print(int(require_collection(utc_now()).announcement_split_from is not None))"
    )"
    [[ "${split_before}" == 0 || "${split_before}" == 1 ]]
    SPLIT_NEEDS_ROLLBACK=$(( 1 - split_before ))
    configure_announcement_split enable-announcement-split
  fi
  if [[ "${ENABLE_ROLLING_ANNOUNCEMENT_SPLIT}" == 1 ]]; then
    rolling_before="$(
      cd "${REL}/backend"
      "${PY}" -B manage.py shell --no-imports -c "from pam.jobs.formal_collection_scope import require_collection; from pam.core.values import utc_now; print(int(require_collection(utc_now()).rolling_announcement_from is not None))"
    )"
    [[ "${rolling_before}" == 0 || "${rolling_before}" == 1 ]]
    ROLLING_SPLIT_NEEDS_ROLLBACK=$(( 1 - rolling_before ))
    configure_announcement_split enable-rolling-announcement-split
  fi
  systemctl --user restart pam-formal-web.service
  wait_for_scheduler_lease
  systemctl --user start pam-formal-scheduler.service
else
  systemctl --user restart "${WEB_SCHEDULER[@]}"
fi

echo "=== Verifying formal release before pruning ==="
curl -kfsS --retry 4 --retry-connrefused --max-time 10 "${PAM_FORMAL_ORIGIN%/}/alive/"
echo
curl -kfsS --max-time 10 "${PAM_FORMAL_ORIGIN%/}/" -o "${STAGE}/served-index.html"
if ! cmp -s "${REL}/frontend/index.html" "${STAGE}/served-index.html"; then
  echo "HTTPS is not serving this release's frontend build." >&2
  exit 1
fi
for unit in pam-formal-db.service pam-formal-https.service "${WEB_SCHEDULER[@]}"; do
  unit_ready=0
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    state="$(systemctl --user is-active "${unit}" || true)"
    if [[ "${state}" == "active" ]]; then
      echo "${unit}: active"
      unit_ready=1
      break
    fi
    if [[ "${state}" == "failed" ]]; then
      echo "${unit}: failed" >&2
      exit 1
    fi
    sleep 1
  done
  if (( unit_ready != 1 )); then
    echo "${unit}: timed out waiting for active (last=${state})" >&2
    exit 1
  fi
done
if [[ "${ENABLE_ANNOUNCEMENT_SPLIT}" == 1 ]]; then
  split_ready=0
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if (
      cd "${REL}/backend"
      "${PY}" -B manage.py shell --no-imports -c "from pam.jobs.collection_schedule import ANNOUNCEMENT_GROUP_JOBS; from pam.jobs.models import JobDefinition; raise SystemExit(0 if JobDefinition.objects.filter(job_key__in=ANNOUNCEMENT_GROUP_JOBS, enabled=True).count() == len(ANNOUNCEMENT_GROUP_JOBS) else 1)"
    ); then
      split_ready=1
      break
    fi
    sleep 1
  done
  if (( split_ready != 1 )); then
    echo "Formal scheduler did not create both announcement definitions." >&2
    exit 1
  fi
fi
if [[ "${ENABLE_ROLLING_ANNOUNCEMENT_SPLIT}" == 1 ]]; then
  split_ready=0
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if (
      cd "${REL}/backend"
      "${PY}" -B manage.py shell --no-imports -c "from pam.core.values import utc_now; from pam.jobs.collection_schedule import ROLLING_ANNOUNCEMENT_JOBS; from pam.jobs.formal_collection_scope import require_collection; from pam.jobs.models import JobDefinition; profile = require_collection(utc_now()); rows = dict(JobDefinition.objects.filter(job_key__in=ROLLING_ANNOUNCEMENT_JOBS, enabled=True, start_at=profile.rolling_announcement_from).values_list('job_key','config')); raise SystemExit(0 if rows == {key: {'group': group} for key, group in ROLLING_ANNOUNCEMENT_JOBS.items()} else 1)"
    ); then
      split_ready=1
      break
    fi
    sleep 1
  done
  if (( split_ready != 1 )); then
    echo "Formal scheduler did not enable the dividend and gold announcement definitions." >&2
    exit 1
  fi
fi
VERIFY="${REL}/ops/server/formal/verify_release.py"
if [[ "${REL}" == "${CANONICAL}" ]]; then
  "${PY}" -B "${VERIFY}" "${SHA}"
else
  # Run the same verifier and SHA validation with this attempt's release root.
  "${PY}" -B - "${VERIFY}" "${SHA}" "${CANDIDATE}" <<'PY'
from pathlib import Path
import runpy
import sys

script, sha, release_root = sys.argv[1:]
sys.argv = [script, sha]
verify = runpy.run_path(script)
verify["verify_release"].__globals__["RELEASES"] = Path(release_root)
verify["main"]()
PY
fi

(
  cd "${REL}/backend"
  "${PY}" -B -c "
import django
django.setup()
from django.utils import timezone
from pam.jobs.health import record_maintenance
record_maintenance(release_ref='${SHA}', event='RELEASE', occurred_at=timezone.now())
"
)
systemctl --user start pam-formal-observer.service
test -s "${PAM_FORMAL_OPERATIONS_ROOT}/runtime.json"
if (( GUARD_NEEDS_ROLLBACK == 1 )); then
  "${PY}" -B - "${PAM_FORMAL_OPERATIONS_ROOT}/runtime.json" <<'PY'
import json
import sys
from pathlib import Path

row = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if row.get("storage_guard") != "active" or type(row.get("stop_requested")) is not bool:
    raise SystemExit("Formal runtime receipt does not confirm storage protection and collection stop state.")
print(f"Storage protection active, collection stop requested: {row['stop_requested']}")
PY
fi
if [[ "${ENABLE_DAILY_BACKUP}" == 1 ]]; then
  if [[ "$(systemctl --user is-enabled "${BACKUP_TIMER}" 2>/dev/null || true)" != enabled ]]; then
    for unit in "${BACKUP_TIMER}" "${BACKUP_SERVICE}"; do
      [[ ! -e "${USER_UNITS}/${unit}" && ! -L "${USER_UNITS}/${unit}" ]]
    done
    BACKUP_NEEDS_ROLLBACK=1
    for unit in "${BACKUP_TIMER}" "${BACKUP_SERVICE}"; do
      install -m 644 -T -- "${REL}/ops/server/formal/${unit}" "${USER_UNITS}/${unit}"
    done
    systemctl --user daemon-reload
    systemctl --user enable --now "${BACKUP_TIMER}"
  fi
  systemctl --user is-active "${BACKUP_TIMER}"
fi
if [[ -f "${REL}/ops/server/formal/${CAPITAL_TIMER}" ]]; then
  if [[ "$(systemctl --user is-enabled "${CAPITAL_TIMER}" 2>/dev/null || true)" != enabled ]]; then
    for unit in "${CAPITAL_TIMER}" "${CAPITAL_SERVICE}"; do
      [[ ! -e "${USER_UNITS}/${unit}" && ! -L "${USER_UNITS}/${unit}" ]]
    done
    CAPITAL_NEEDS_ROLLBACK=1
    for unit in "${CAPITAL_TIMER}" "${CAPITAL_SERVICE}"; do
      install -m 644 -T -- "${REL}/ops/server/formal/${unit}" "${USER_UNITS}/${unit}"
    done
    systemctl --user daemon-reload
    systemctl --user enable --now "${CAPITAL_TIMER}"
  fi
  systemctl --user is-active "${CAPITAL_TIMER}"
fi
VERIFIED=1

echo "=== Pruning superseded release directories ==="
test "$(readlink -e -- "${CURRENT}")" = "${REL}"
for d in "${RELEASES}/"*; do
  [[ -d "$d" && ! -L "$d" ]] || continue
  [[ "${d##*/}" =~ ^[0-9a-f]{40}(\.candidate-[0-9a-f]{32})?$ ]] || continue
  [[ ! -d "${d}.staging" ]] || continue
  [[ "${REL}" == "$d" || "${REL}" == "$d/"* || "${PREV_REL}" == "$d" || "${PREV_REL}" == "$d/"* ]] && continue
  echo "Pruning superseded release: ${d##*/}"
  rm -rf -- "$d"
done
rm -rf -- "${STAGE}"
echo "CURRENT=${REL}"
echo "VERSION=$(cat "${REL}/VERSION")"
df -h /
'@

$RemoteScript = $RemoteTemplate.
    Replace('__SHA__', $Sha).
    Replace('__VERSION__', $Version).
    Replace('__FILE_VERSION__', $FileVersion).
    Replace('__STAGE__', $RemoteStage).
    Replace('__ATTEMPT__', $Attempt).
    Replace('__WEB_BASE__', $WebBase).
    Replace('__REUSE_FRONTEND__', ([int]$ReuseFrontend).ToString()).
    Replace('__MIGRATE_APPS__', ($MigrateApps -join ' ')).
    Replace('__SKIP_IDLE__', ([int]$SkipIdleCheck.IsPresent).ToString()).
    Replace('__ANNOUNCEMENT_SPLIT__', ([int]$EnableAnnouncementSplit.IsPresent).ToString()).
    Replace('__ROLLING_ANNOUNCEMENT_SPLIT__', ([int]$EnableRollingAnnouncementSplit.IsPresent).ToString()).
    Replace('__DAILY_BACKUP__', ([int]$EnableDailyBackup.IsPresent).ToString()).
    Replace('__ANDROID_BASE_RELEASE__', $AndroidBaseRelease)

$RemoteScript | ssh tencent-pam "tr -d '\r' | bash -s"
if ($LASTEXITCODE -ne 0) { throw "Remote deploy failed with exit code $LASTEXITCODE." }
Write-Host "Formal Web release $Version ($Sha) completed and verified."
Write-StageTime 'Remote release'

if ($PublishAndroid) {
    $AndroidArgs = @{
        Version = $Version
        AndroidVersionCode = $AndroidVersionCode
        SigningScript = $AndroidSigningScript
        Notes = $AndroidNotes
        SourceSha = $Sha
        ExpectedFormalSha = $Sha
    }
    if (-not $ReuseFrontend) { $AndroidArgs.PreparedFrontendPath = $Frontend }
    try {
        & (Join-Path $PSScriptRoot 'release_android.ps1') @AndroidArgs
    } catch {
        throw "Web release $Version was verified, but Android sync failed. Retry with -SyncAndroid. $($_.Exception.Message)"
    } finally {
        Write-StageTime 'Android release'
    }
}
