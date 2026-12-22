<#
.SYNOPSIS
  Build, sign and publish an Android release to tencent-pam.
.DESCRIPTION
  Build tracked frontend files from an explicit commit or the version tag.
  Formal releases pass the verified SHA and require that Web commit to
  still be current when publishing. The signing script sets the ANDROID_KEY*
  environment variables read by Gradle. Configure Java and the Android SDK
  for Gradle on the release workstation.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^v[0-9]+\.[0-9]+\.[0-9]+\z', Options = 'None')]
    [string]$Version,

    [ValidateRange(0, 2147483647)]
    [int]$AndroidVersionCode = 0,
    [string]$SigningScript = 'D:\AI-Collaboration\secrets\pam-android-signing.ps1',
    [string]$ApiOrigin = 'https://110.42.240.113',
    [string]$Notes,
    [switch]$DryRun,

    [ValidatePattern('^[0-9a-f]{40}\z', Options = 'None')]
    [string]$SourceSha,
    [ValidatePattern('^[0-9a-f]{40}\z', Options = 'None')]
    [string]$ExpectedFormalSha,
    [string]$PreparedFrontendPath
)

$ErrorActionPreference = 'Stop'
$VersionName = $Version.Substring(1)
$Downloads = '/home/pamtest/pam-formal/downloads'
$ApkName = 'pam-android-latest.apk'

[Uri]$Origin = $null
if (-not [Uri]::TryCreate($ApiOrigin, [UriKind]::Absolute, [ref]$Origin) -or
    $Origin.Scheme -ne 'https' -or -not $Origin.Host -or $Origin.UserInfo -or
    $Origin.AbsolutePath -ne '/' -or $Origin.Query -or $Origin.Fragment) {
    throw 'ApiOrigin must be an HTTPS origin.'
}
$ApiOrigin = $Origin.GetLeftPart([UriPartial]::Authority)
$VersionUrl = "$ApiOrigin/downloads/version.json"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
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
if ($ExpectedFormalSha -and $Sha -cne $ExpectedFormalSha) {
    throw 'Android source must match the verified Web commit.'
}

if ($DryRun) {
    Write-Host "Android DryRun for $Version"
    Write-Host "versionName: $VersionName"
    if ($AndroidVersionCode -eq 0) {
        Write-Host "versionCode: live $VersionUrl versionCode + 1"
    } else {
        Write-Host "versionCode: $AndroidVersionCode"
    }
    Write-Host "Build with VITE_API_ORIGIN=$($ApiOrigin): npm run build; npx cap sync android; gradlew.bat assembleRelease"
    Write-Host "Publish and verify $ApkName and version.json at tencent-pam:$Downloads/"
    return
}

if (-not (Test-Path -LiteralPath $SigningScript -PathType Leaf)) {
    throw "Android signing script not found at $SigningScript."
}
$SigningScript = (Resolve-Path -LiteralPath $SigningScript).Path

if ($AndroidVersionCode -eq 0) {
    try {
        $Live = Invoke-RestMethod -Uri $VersionUrl -TimeoutSec 30 -MaximumRedirection 0 -Headers @{'Cache-Control' = 'no-cache'}
    } catch {
        throw 'Could not read live Android version.json. Check connectivity and HTTPS trust, or supply -AndroidVersionCode.'
    }
    $LiveCode = $Live.versionCode
    if (($LiveCode -isnot [int] -and $LiveCode -isnot [long]) -or $LiveCode -lt 1 -or $LiveCode -ge [int]::MaxValue) {
        throw 'Live Android version.json does not contain an incrementable integer versionCode.'
    }
    $AndroidVersionCode = [int]($LiveCode + 1)
}

$WorkRoot = if ($env:PAM_RELEASE_WORK_ROOT) { $env:PAM_RELEASE_WORK_ROOT } else { 'D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6' }
$Attempt = [guid]::NewGuid().ToString('N')
$Stage = Join-Path $WorkRoot "android-release-$Version-$Attempt"
New-Item -ItemType Directory -Path $Stage | Out-Null

if ($PreparedFrontendPath) {
    $FrontendPath = (Resolve-Path -LiteralPath $PreparedFrontendPath).Path
    if (-not (Test-Path -LiteralPath (Join-Path $FrontendPath 'package.json') -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $FrontendPath 'node_modules') -PathType Container)) {
        throw 'Prepared frontend requires package.json and node_modules.'
    }
} else {
    # Include the tracked backend JSON fixtures used by vue-tsc.
    $Archive = Join-Path $Stage 'build-input.tar'
    git -C $RepoRoot -c core.autocrlf=false archive --format=tar "--output=$Archive" $Sha -- frontend backend/pam/market/data backend/tests/fixtures
    if ($LASTEXITCODE -ne 0) { throw 'Failed to archive Android build inputs.' }
    tar -xf $Archive -C $Stage
    if ($LASTEXITCODE -ne 0) { throw 'Failed to extract Android build inputs.' }
    $FrontendPath = Join-Path $Stage 'frontend'
}

$Android = Join-Path $FrontendPath 'android'
$Apk = Join-Path $Android 'app\build\outputs\apk\release\app-release.apk'
$GradleMetadata = Join-Path $Android 'app\build\outputs\apk\release\output-metadata.json'
$GradleInit = Join-Path $Stage 'release-version.gradle'
@'
gradle.beforeProject { project ->
    project.pluginManager.withPlugin('com.android.application') {
        project.extensions.getByName('androidComponents').finalizeDsl { android ->
            android.defaultConfig.versionName = System.getenv('ANDROID_VERSION_NAME')
        }
    }
}
'@ | Set-Content -LiteralPath $GradleInit -Encoding ASCII

$SigningVariables = @('ANDROID_KEYSTORE_FILE', 'ANDROID_KEYSTORE_PASSWORD', 'ANDROID_KEY_ALIAS', 'ANDROID_KEY_PASSWORD')
$SavedEnvironment = @{}
foreach ($Name in ($SigningVariables + @('PATH', 'VITE_API_ORIGIN', 'CAPACITOR_WEB_DIR', 'ANDROID_VERSION_CODE', 'ANDROID_VERSION_NAME'))) {
    $SavedEnvironment[$Name] = [Environment]::GetEnvironmentVariable($Name)
}
$Node = Join-Path $PSScriptRoot '.artifacts\node-v24.21.0-win-x64'
Push-Location -LiteralPath $FrontendPath
try {
    foreach ($Name in $SigningVariables) { [Environment]::SetEnvironmentVariable($Name, $null) }
    if (Test-Path -LiteralPath (Join-Path $Node 'node.exe') -PathType Leaf) {
        $env:PATH = "$Node;$env:PATH"
    }
    $env:VITE_API_ORIGIN = $ApiOrigin
    if ($PreparedFrontendPath) {
        $env:CAPACITOR_WEB_DIR = 'dist-android'
        $Output = Join-Path $FrontendPath 'dist-android'
        if (Test-Path -LiteralPath $Output) {
            if ((Get-Item -LiteralPath $Output -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw 'Refusing linked Android output directory.'
            }
            Remove-Item -LiteralPath $Output -Recurse -Force
        }
        npx.cmd vite build --outDir dist-android
    } else {
        $env:CAPACITOR_WEB_DIR = 'dist'
        npm.cmd ci --engine-strict=false
        if ($LASTEXITCODE -ne 0) { throw 'Android npm ci failed.' }
        npm.cmd run build
    }
    if ($LASTEXITCODE -ne 0) { throw 'Android frontend build failed.' }
    if (-not (Test-Path -LiteralPath (Join-Path $env:CAPACITOR_WEB_DIR 'index.html') -PathType Leaf)) {
        throw 'Missing Android frontend index.html.'
    }
    npx.cmd cap sync android
    if ($LASTEXITCODE -ne 0) { throw 'Capacitor Android sync failed.' }

    # Isolate native sources per attempt and reuse the Gradle user home's build cache.
    foreach ($OldOutput in @($Apk, $GradleMetadata)) {
        if (Test-Path -LiteralPath $OldOutput -PathType Leaf) {
            Remove-Item -LiteralPath $OldOutput -Force
        }
    }
    Set-Location -LiteralPath $Android
    try {
        & $SigningScript *> $null
    } catch {
        throw 'Could not load the Android signing environment.'
    }
    foreach ($Name in $SigningVariables) {
        if (-not [Environment]::GetEnvironmentVariable($Name)) {
            throw "The Android signing script did not set $Name."
        }
    }
    if (-not (Test-Path -LiteralPath $env:ANDROID_KEYSTORE_FILE -PathType Leaf)) {
        throw 'The Android signing keystore file is unavailable.'
    }
    $env:ANDROID_VERSION_CODE = "$AndroidVersionCode"
    $env:ANDROID_VERSION_NAME = $VersionName
    if (-not (Test-Path -LiteralPath '.\gradlew.bat' -PathType Leaf)) {
        throw 'The Android Gradle wrapper is unavailable.'
    }
    # Do not write Gradle output to the release log while signing values are set.
    $GradleExit = & {
        # Windows PowerShell turns redirected native stderr into error records.
        $ErrorActionPreference = 'Continue'
        $PSNativeCommandUseErrorActionPreference = $false
        & '.\gradlew.bat' --build-cache --init-script $GradleInit :app:assembleRelease *> $null
        $LASTEXITCODE
    }
    if ($GradleExit -ne 0) {
        throw "Gradle assembleRelease failed with exit code $GradleExit."
    }
} finally {
    Pop-Location
    foreach ($Name in $SavedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($Name, $SavedEnvironment[$Name])
    }
}

if (-not (Test-Path -LiteralPath $Apk -PathType Leaf) -or -not (Test-Path -LiteralPath $GradleMetadata -PathType Leaf)) {
    throw 'Gradle did not produce a signed release APK and output metadata.'
}
$Built = (Get-Content -LiteralPath $GradleMetadata -Raw | ConvertFrom-Json).elements |
    Where-Object { $_.outputFile -ceq 'app-release.apk' }
if ($Built.versionCode -ne $AndroidVersionCode -or $Built.versionName -cne $VersionName) {
    throw 'The signed APK version does not match the requested Android release.'
}

$ApkHash = (Get-FileHash -LiteralPath $Apk -Algorithm SHA256).Hash.ToLowerInvariant()
$Metadata = [ordered]@{
    versionCode = $AndroidVersionCode
    versionName = $VersionName
    sha256 = $ApkHash
    source_sha = $Sha
    publishedAt = [DateTime]::UtcNow.ToString('o')
}
if ($Notes) { $Metadata['notes'] = $Notes }
$StagedApk = Join-Path $Stage $ApkName
$StagedMetadata = Join-Path $Stage 'version.json'
Copy-Item -LiteralPath $Apk -Destination $StagedApk
[IO.File]::WriteAllText($StagedMetadata, ($Metadata | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
$MetadataHash = (Get-FileHash -LiteralPath $StagedMetadata -Algorithm SHA256).Hash.ToLowerInvariant()

$RemoteStage = "/home/pamtest/pam-formal/.android-release-$Attempt"
ssh tencent-pam "umask 077 && mkdir -- '$RemoteStage'"
if ($LASTEXITCODE -ne 0) { throw 'Could not create the Android upload staging directory.' }
scp $StagedApk $StagedMetadata "tencent-pam:$RemoteStage/"
if ($LASTEXITCODE -ne 0) { throw 'Android APK and version.json upload failed in staging.' }

$RemoteTemplate = @'
set -euo pipefail
exec 9>/home/pamtest/pam-formal-releases/.release.lock
flock 9
expected_sha="__FORMAL_SHA__"
if [[ -n "$expected_sha" ]]; then
  current="$(readlink -e /home/pamtest/pam-formal-current)"
  release="$(basename -- "$current")"
  if [[ "$release" != "$expected_sha" && ! "$release" =~ ^$expected_sha\.candidate-[0-9a-f]{32}$ ]]; then
    echo "The formal Web commit changed before Android publication." >&2
    exit 1
  fi
fi

/home/pamtest/pam-formal-runtime/venv/bin/python -B - <<'PY'
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess

downloads = Path("__DOWNLOADS__")
stage = Path("__STAGE__")
candidate = stage / "publish"
apk = "__APK__"
metadata = "version.json"
version_code = __VERSION_CODE__
version_name = "__VERSION_NAME__"
apk_sha = "__APK_SHA__"
metadata_sha = "__METADATA_SHA__"


def verify(directory):
    for name, expected in ((apk, apk_sha), (metadata, metadata_sha)):
        actual = subprocess.check_output(["sha256sum", "--", directory / name]).split()[0].decode("ascii")
        if actual != expected:
            raise SystemExit(f"SHA-256 mismatch for {name}.")
    row = json.loads((directory / metadata).read_bytes())
    if type(row["versionCode"]) is not int or row["versionCode"] != version_code:
        raise SystemExit("Unexpected Android versionCode in version.json.")
    if row.get("source_sha") != "__SOURCE_SHA__":
        raise SystemExit("Unexpected Android source SHA.")
    if row["versionName"] != version_name or row["sha256"] != apk_sha:
        raise SystemExit("Unexpected Android versionName or APK digest in version.json.")


def exchange(first, second):
    # Linux RENAME_EXCHANGE replaces both public paths in a single directory swap.
    at_fdcwd, rename_exchange = -100, 2
    renameat2 = ctypes.CDLL(None, use_errno=True).renameat2
    renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    renameat2.restype = ctypes.c_int
    if renameat2(at_fdcwd, os.fsencode(first), at_fdcwd, os.fsencode(second), rename_exchange) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


if downloads.is_symlink() or (downloads.exists() and not downloads.is_dir()):
    raise SystemExit("The Android downloads path must be a directory.")
previous = downloads.exists()
current_metadata = downloads / metadata
if current_metadata.exists():
    current_code = json.loads(current_metadata.read_bytes())["versionCode"]
    if type(current_code) is not int or current_code < 1 or version_code <= current_code:
        raise SystemExit("Android versionCode must be greater than the currently published integer code.")

verify(stage)
if previous:
    subprocess.run(["cp", "-a", "--reflink=auto", "--", downloads, candidate], check=True)
else:
    candidate.mkdir()
    candidate.chmod(0o755)
for name in (apk, metadata):
    staged_file = stage / name
    staged_file.chmod(0o644)
    staged_file.replace(candidate / name)

if previous:
    exchange(downloads, candidate)
else:
    candidate.replace(downloads)
try:
    verify(downloads)
except BaseException:
    if previous:
        exchange(downloads, candidate)
    else:
        downloads.replace(candidate)
    raise
shutil.rmtree(stage)
print(f"Verified Android {version_name} ({version_code}) and SHA-256 {apk_sha}.")
PY
'@
$RemoteScript = $RemoteTemplate.
    Replace('__SOURCE_SHA__', $Sha).
    Replace('__FORMAL_SHA__', $ExpectedFormalSha).
    Replace('__DOWNLOADS__', $Downloads).
    Replace('__STAGE__', $RemoteStage).
    Replace('__APK__', $ApkName).
    Replace('__VERSION_CODE__', $AndroidVersionCode.ToString([Globalization.CultureInfo]::InvariantCulture)).
    Replace('__VERSION_NAME__', $VersionName).
    Replace('__APK_SHA__', $ApkHash).
    Replace('__METADATA_SHA__', $MetadataHash)
$RemoteScript | ssh tencent-pam "tr -d '\r' | bash -s"
if ($LASTEXITCODE -ne 0) { throw 'Remote Android publication or verification failed.' }
