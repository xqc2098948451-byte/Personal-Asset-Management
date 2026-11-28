<#
.SYNOPSIS
  Standardized formal release script for Personal-Asset-Management (tencent-pam).
.DESCRIPTION
  1. Verifies GitHub Actions CI runs for HEAD are all green.
  2. Archives source (git archive) + frontend/dist and uploads to tencent-pam staging.
  3. Extracts to /home/pamtest/pam-formal-releases/<sha>.
  4. Optionally runs Django migrations with pam_formal_bootstrap (-MigrateApps).
  5. Switches /home/pamtest/pam-formal-current, restarts web & scheduler, prunes old releases (keeping 2).
  6. Runs post-deploy health checks (/alive/, systemd units, observer, disk).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^v\d+\.\d+\.\d+$')]
    [string]$Version,

    [string[]]$MigrateApps = @(),

    [switch]$SkipCiCheck
)

$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $RepoRoot

$Sha = (git rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or -not $Sha) { throw 'Failed to resolve HEAD commit SHA.' }

$VersionFile = Join-Path $RepoRoot 'VERSION'
$FileVersion = if (Test-Path $VersionFile) { (Get-Content -Raw $VersionFile).Trim() } else { '' }
if ($FileVersion -ne $Version) {
    throw "VERSION file ($FileVersion) does not match -Version ($Version). Expected exact vX.Y.Z."
}

$existingTagSha = (git rev-list -n 1 $Version 2>$null)
if ($LASTEXITCODE -eq 0 -and $existingTagSha) {
    if ($existingTagSha.Trim() -ne $Sha) {
        throw "Tag $Version already exists on $($existingTagSha.Trim()), expected $Sha."
    }
} else {
    git tag -a $Version $Sha -m "Release $Version"
    if ($LASTEXITCODE -ne 0) { throw "Failed to create tag $Version." }
}
git push origin $Version
if ($LASTEXITCODE -ne 0) { throw "Failed to push tag $Version to origin." }

if (-not $SkipCiCheck) {
    Write-Host "Checking GitHub Actions CI for $Sha ..."
    $runs = gh run list --commit $Sha --json databaseId,workflowName,status,conclusion | ConvertFrom-Json
    if (-not $runs -or $runs.Count -eq 0) {
        throw "No GitHub Actions runs found for commit $Sha. Push first or wait for CI."
    }
    foreach ($r in $runs) {
        if ($r.status -ne 'completed' -or $r.conclusion -ne 'success') {
            throw "CI check not green: $($r.workflowName) status=$($r.status) conclusion=$($r.conclusion)"
        }
    }
    Write-Host "All $($runs.Count) CI runs are green."
}

$DistIndex = Join-Path $RepoRoot 'frontend\dist\index.html'
if (-not (Test-Path $DistIndex)) {
    throw 'frontend/dist/index.html not found. Run npm --prefix frontend run build first.'
}

$StageLocal = Join-Path 'D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6' "release-$Version"
New-Item -ItemType Directory -Force -Path $StageLocal | Out-Null
git archive --format=tar.gz -o (Join-Path $StageLocal 'source.tar.gz') $Sha
if ($LASTEXITCODE -ne 0) { throw 'git archive failed.' }
tar -czf (Join-Path $StageLocal 'frontend-dist.tar.gz') -C (Join-Path $RepoRoot 'frontend') dist
if ($LASTEXITCODE -ne 0) { throw 'tar frontend/dist failed.' }

$RemoteStage = "/home/pamtest/pam-formal-staging/$Version-$Sha"
ssh tencent-pam "mkdir -p '$RemoteStage'"
if ($LASTEXITCODE -ne 0) { throw 'Remote mkdir failed.' }
scp (Join-Path $StageLocal 'source.tar.gz') (Join-Path $StageLocal 'frontend-dist.tar.gz') "tencent-pam:$RemoteStage/"
if ($LASTEXITCODE -ne 0) { throw 'SCP upload failed.' }

$MigrateList = ($MigrateApps -join ' ')
$RemoteTemplate = @'
set -euo pipefail
SHA="__SHA__"
STAGE="__STAGE__"
REL="/home/pamtest/pam-formal-releases/${SHA}"
PREV_REL="$(readlink -f /home/pamtest/pam-formal-current || true)"
PREV_SHA="$(basename "${PREV_REL:-none}")"
PY="/home/pamtest/pam-formal-runtime/venv/bin/python"
BOOT_FILE="/home/pamtest/pam-formal-staging/config/bootstrap.private"

echo "=== 1. Extracting __VERSION__ (${SHA}) ==="
rm -rf "${REL}"
mkdir -p "${REL}" "${REL}/_src" "${REL}/_dist"
tar -xzf "${STAGE}/source.tar.gz" -C "${REL}/_src"
tar -xzf "${STAGE}/frontend-dist.tar.gz" -C "${REL}/_dist"
mv "${REL}/_src/backend" "${REL}/backend"
mv "${REL}/_src/docs" "${REL}/docs"
mv "${REL}/_src/ops" "${REL}/ops"
mv "${REL}/_src/VERSION" "${REL}/VERSION"
sed -i 's/\r$//' "${REL}/VERSION"
mv "${REL}/_dist/dist" "${REL}/frontend"
rm -rf "${REL}/_src" "${REL}/_dist"
chmod 755 "${REL}/frontend" "${REL}/frontend/assets"
chmod 644 "${REL}/frontend/index.html" "${REL}/frontend/assets/"*

MIGRATE_APPS="__MIGRATE_APPS__"
if [[ -n "${MIGRATE_APPS}" ]]; then
  echo "=== 2. Running Django migrations: ${MIGRATE_APPS} ==="
  set -a
  source /home/pamtest/pam-formal/config/web.env
  set +a
  export PAM_ENVIRONMENT=formal
  export DJANGO_SETTINGS_MODULE=pam.config.formal
  export PAM_FORMAL_OPERATIONS_ROOT=/home/pamtest/pam-formal/operations
  export LD_LIBRARY_PATH=/home/pamtest/pam-formal-runtime/postgresql/lib/x86_64-linux-gnu
  if grep -q '=' "${BOOT_FILE}"; then
    BOOT_PASS="$(grep -E 'PASSWORD|PASS' "${BOOT_FILE}" | head -n 1 | cut -d= -f2- | tr -d '\r\n"'\''')"
  else
    BOOT_PASS="$(tr -d '\r\n' < "${BOOT_FILE}")"
  fi
  cd "${REL}/backend"
  for app in ${MIGRATE_APPS}; do
    PAM_FORMAL_PG_USER="pam_formal_bootstrap" PAM_FORMAL_PG_PASSWORD="${BOOT_PASS}" "${PY}" -B manage.py migrate "${app}" --noinput
  done
  unset BOOT_PASS
fi

echo "=== 3. Switching current symlink and restarting services ==="
ln -sfn "${REL}" /home/pamtest/pam-formal-current
set -a
source /home/pamtest/pam-formal/config/web.env
set +a
export PAM_ENVIRONMENT=formal
export DJANGO_SETTINGS_MODULE=pam.config.formal
export PAM_FORMAL_OPERATIONS_ROOT=/home/pamtest/pam-formal/operations
export LD_LIBRARY_PATH=/home/pamtest/pam-formal-runtime/postgresql/lib/x86_64-linux-gnu
cd "${REL}/backend"
"${PY}" -B -c "
import os, sys, django
sys.path.insert(0, os.getcwd())
django.setup()
from django.utils import timezone
from pam.jobs.health import record_maintenance
record_maintenance(release_ref='${SHA}', event='RELEASE', occurred_at=timezone.now())
print('RECORDED_RELEASE=${SHA}')
"
systemctl --user restart pam-formal-web.service pam-formal-scheduler.service
sleep 3

echo "=== 4. Pruning old releases (keeping current and previous) ==="
for d in /home/pamtest/pam-formal-releases/*; do
  base="$(basename "$d")"
  if [[ "$base" != "${SHA}" && "$base" != "${PREV_SHA}" ]]; then
    echo "Pruning old release: $base"
    rm -rf "$d"
  fi
done
rm -rf "${STAGE}"

echo "=== 5. Post-deploy health verification ==="
echo "CURRENT=$(readlink -f /home/pamtest/pam-formal-current)"
echo "VERSION=$(cat /home/pamtest/pam-formal-current/VERSION)"
systemctl --user is-active pam-formal-db.service pam-formal-https.service pam-formal-scheduler.service pam-formal-web.service
curl -kfsS https://110.42.240.113/alive/
echo ""
curl -kfsS https://110.42.240.113/ | grep -oE 'assets/(index|frontend)-[^" ]+' | head -n 5
systemctl --user start pam-formal-observer.service
cat /home/pamtest/pam-formal/operations/runtime.json
echo ""
df -h /
ls -la /home/pamtest/pam-formal-releases/
'@

$RemoteScript = $RemoteTemplate.
    Replace('__SHA__', $Sha).
    Replace('__VERSION__', $Version).
    Replace('__STAGE__', $RemoteStage).
    Replace('__MIGRATE_APPS__', $MigrateList)

$RemoteScript | ssh tencent-pam "tr -d '\r' | bash -s"
if ($LASTEXITCODE -ne 0) { throw "Remote deploy failed with exit code $LASTEXITCODE" }
Write-Host "Formal release $Version ($Sha) completed and verified."
