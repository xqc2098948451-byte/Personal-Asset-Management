import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


LOCAL = Path(__file__).resolve().parents[1] / 'local'
ANDROID = LOCAL / 'release_android.ps1'
FORMAL = LOCAL / 'release_formal.ps1'
POWERSHELL = shutil.which('powershell') or shutil.which('pwsh')


def ps_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


@unittest.skipUnless(POWERSHELL, 'PowerShell is required for release script execution')
class AndroidReleaseTest(unittest.TestCase):
    def run_script(self, script, arguments, prelude=''):
        arguments += ' -SourceSha ' + 'b' * 40
        if script == ANDROID and '-ExpectedFormalSha' not in arguments:
            arguments += ' -ExpectedFormalSha ' + 'b' * 40
        command = prelude + f'\n& {ps_literal(script)} {arguments}'
        encoded = base64.b64encode(command.encode('utf-16-le')).decode('ascii')
        with TemporaryDirectory() as work_root:
            env = {**os.environ, 'PAM_RELEASE_WORK_ROOT': work_root}
            result = subprocess.run(
                [POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                 '-EncodedCommand', encoded],
                capture_output=True, text=True, errors='replace', timeout=30, env=env,
            )
        return result.returncode, result.stdout + result.stderr

    def test_source_must_match_verified_commit(self):
        status, output = self.run_script(ANDROID, '-Version v3.2.7 -DryRun -ExpectedFormalSha ' + 'c' * 40,
                                         prelude=NO_RELEASE_COMMANDS)
        self.assertNotEqual(status, 0)
        self.assertIn('Android source must match the verified Web commit', output)

    def test_dry_run_uses_explicit_code_and_strips_version_prefix(self):
        status, output = self.run_script(
            ANDROID, '-Version v3.2.7 -AndroidVersionCode 18 -DryRun',
            prelude=NO_RELEASE_COMMANDS,
        )
        self.assertEqual(status, 0, output)
        self.assertIn('DryRun', output)
        self.assertIn('versionName: 3.2.7', output)
        self.assertIn('versionCode: 18', output)
        self.assertIn('npm run build', output)
        self.assertIn('npx cap sync android', output)
        self.assertIn('gradlew.bat', output)
        self.assertIn('tencent-pam:/home/pamtest/pam-formal/downloads/', output)

    def test_dry_run_describes_auto_increment_without_a_network_request(self):
        missing = ps_literal(LOCAL / '__missing_android_signing_for_test__.ps1')
        status, output = self.run_script(
            ANDROID, f'-Version v3.2.7 -SigningScript {missing} -DryRun',
            prelude=NO_RELEASE_COMMANDS,
        )
        self.assertEqual(status, 0, output)
        self.assertIn('https://110.42.240.113/downloads/version.json', output)
        self.assertIn('+ 1', output)

    def test_missing_signing_script_fails_before_network_or_build(self):
        missing = ps_literal(LOCAL / '__missing_android_signing_for_test__.ps1')
        status, output = self.run_script(
            ANDROID, f'-Version v3.2.7 -SigningScript {missing}', prelude=NO_RELEASE_COMMANDS,
        )
        self.assertNotEqual(status, 0, output)
        self.assertIn('Android signing script not found', output)
        self.assertNotIn('UNEXPECTED_RELEASE_COMMAND', output)

    @unittest.skipUnless(shutil.which('cmd.exe'), 'The Gradle wrapper is a Windows batch file')
    def test_android_build_flow_uses_live_code_and_stages_matching_metadata(self):
        for prepared in (False, True):
            with self.subTest(prepared=prepared):
                self.check_android_build(prepared)

    def check_android_build(self, prepared):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            frontend = root / 'frontend'
            android = frontend / 'android'
            android.mkdir(parents=True)
            keystore = root / 'test.keystore'
            keystore.touch()
            signing = root / 'signing.ps1'
            signing.write_text(
                f'$env:ANDROID_KEYSTORE_FILE = {ps_literal(keystore)}\n'
                "$env:ANDROID_KEYSTORE_PASSWORD = 'TEST_SIGNING_MARKER'\n"
                "$env:ANDROID_KEY_ALIAS = 'test'\n"
                "$env:ANDROID_KEY_PASSWORD = 'test'\n"
                'Write-Host $env:ANDROID_KEYSTORE_PASSWORD\n',
                encoding='ascii',
            )
            (android / 'gradlew.bat').write_text(
                '@echo off\n'
                'if not "%ANDROID_VERSION_CODE%"=="18" exit /b 1\n'
                'if not "%ANDROID_VERSION_NAME%"=="3.2.7" exit /b 2\n'
                'if not "%ANDROID_KEYSTORE_PASSWORD%"=="TEST_SIGNING_MARKER" exit /b 3\n'
                'if not "%~4"==":app:assembleRelease" exit /b 4\n'
                'if not "%~1"=="--build-cache" exit /b 5\n'
                'if not "%~2"=="--init-script" exit /b 6\n'
                'echo %ANDROID_KEYSTORE_PASSWORD%\n'
                'echo %ANDROID_KEYSTORE_PASSWORD% 1>&2\n'
                'mkdir app\\build\\outputs\\apk\\release\n'
                'cd app\\build\\outputs\\apk\\release\n'
                'echo fake apk>app-release.apk\n'
                'echo {"elements":[{"versionCode":18,"versionName":"3.2.7",'
                '"outputFile":"app-release.apk"}]}>output-metadata.json\n',
                encoding='ascii',
            )
            args = (
                '-Version v3.2.7 '
                f'-SigningScript {ps_literal(signing)} -Notes {ps_literal("test notes")}'
            )
            prelude = f'$fixture = {ps_literal(root)}\n' + SOURCE_STUB + ANDROID_BUILD_STUBS
            if prepared:
                (frontend / 'package.json').write_text('{}')
                (frontend / 'node_modules').mkdir()
                (frontend / 'dist').mkdir()
                (frontend / 'dist/index.html').write_text('web')
                (frontend / 'dist-android').mkdir()
                (frontend / 'dist-android/stale').touch()
                args += f' -PreparedFrontendPath {ps_literal(frontend)}'
                prelude += "\n$prepared = $true\n"
            status, output = self.run_script(ANDROID, args, prelude=prelude)
            self.assertEqual(status, 0, output)
            if prepared:
                self.assertEqual((frontend / 'dist/index.html').read_text(), 'web')
                self.assertEqual((frontend / 'dist-android/index.html').read_text().strip(), 'android')
            self.assertIn('STAGED_ANDROID_RELEASE', output)
            self.assertIn('VERIFIED_ANDROID_RELEASE', output)
            self.assertNotIn('TEST_SIGNING_MARKER', output)
            stage, = root.glob('android-release-*')
            apk = (stage / 'pam-android-latest.apk').read_bytes()
            metadata = json.loads((stage / 'version.json').read_text(encoding='utf-8'))
            self.assertEqual(metadata['versionCode'], 18)
            self.assertEqual(metadata['versionName'], '3.2.7')
            self.assertEqual(metadata['sha256'], hashlib.sha256(apk).hexdigest())
            self.assertEqual(metadata['source_sha'], 'b' * 40)
            self.assertEqual(metadata['notes'], 'test notes')

    def test_formal_release_preflight_checks_signing_only_when_sync_is_needed(self):
        prelude = NO_RELEASE_COMMANDS + FORMAL_PREFLIGHT_STUBS + r'''
function ssh {
    if ($args[0] -ne 'tencent-pam' -or $args[1] -notmatch 'readlink -e') {
        throw 'UNEXPECTED_RELEASE_COMMAND: ssh'
    }
    Write-Host 'CHECKED_PREVIOUS_RELEASE'
    $global:LASTEXITCODE = 0
    '/home/pamtest/pam-formal-releases/' + ('a' * 40) + '.candidate-' + ('c' * 32)
    if ($args[1] -match 'downloads/version.json') {
        Write-Host 'CHECKED_ANDROID'
        @{source_sha = 'a' * 40} | ConvertTo-Json -Compress
    }
}
'''
        for arguments, changed, signing_failure, checks_previous in (
            ('', True, True, True),
            ('', False, False, True),
            ('-SyncAndroid', False, True, False),
            ('-SyncAndroid -SkipAndroid', True, False, False),
        ):
            with self.subTest(arguments=arguments, changed=changed):
                setup = prelude + '\n$frontendChanged = $' + str(changed).lower()
                status, output = self.run_script(
                    FORMAL, f'-Version v3.2.7 -AllowDirty -SkipCiCheck {arguments}', prelude=setup,
                )
                self.assertNotEqual(status, 0, output)
                self.assertIn('Android signing script not found' if signing_failure else 'REACHED_LOCAL_BUILD', output)
                self.assertEqual(output.splitlines().count('CHECKED_PREVIOUS_RELEASE'), 1, output)
                self.assertEqual(output.splitlines().count('CHECKED_ANDROID'), int(checks_previous), output)
                self.assertNotIn('UNEXPECTED_RELEASE_COMMAND', output)

    def test_backend_only_reuses_web_without_frontend_archive_or_upload(self):
        with TemporaryDirectory() as directory:
            prelude = NO_RELEASE_COMMANDS + f'\n$fixture = {ps_literal(directory)}\n' + WEB_STUBS
            status, output = self.run_script(FORMAL, '-Version v3.2.7 -AllowDirty -SkipAndroid', prelude)
            self.assertEqual(status, 0, output)
            self.assertIn('REUSED_FRONTEND', output)
            self.assertIn('[TIMING] Remote release', output)

    def test_forced_web_build_installs_once_and_clears_android_origin(self):
        with TemporaryDirectory() as directory:
            prelude = NO_RELEASE_COMMANDS + f'\n$fixture = {ps_literal(directory)}\n' + WEB_STUBS + r'''
$env:VITE_API_ORIGIN = 'https://android.invalid'
function tar {
    if ($args[0] -eq '-xf') {
        New-Item -ItemType Directory (Join-Path $args[3] 'frontend') | Out-Null
    } elseif ($args[0] -ne '-czf') { throw 'Unexpected tar' }
    $global:LASTEXITCODE = 0
}
function npm.cmd {
    if ($env:VITE_API_ORIGIN -or $args[0] -ne '--prefix') { throw 'Web environment contaminated' }
    $global:LASTEXITCODE = 0
    if (($args[2..5] -join ' ') -eq 'ci --engine-strict=false --prefer-offline --cache' -and
        [IO.Path]::GetFileName($args[6]) -eq '.npm-cache') { Write-Host 'CLEAN_INSTALL'; return }
    $cmdArgs = ($args[2..($args.Count-1)] -join ' ')
    if ($cmdArgs -notin @('run build --outDir dist', 'run build -- --outDir dist')) { throw 'Unexpected Web build' }
    Write-Host 'WEB_BUILD'
    New-Item -ItemType File (Join-Path $args[1] (Join-Path 'dist' 'index.html')) -Force | Out-Null
}
function scp {
    if ($args.Count -ne 3 -or [IO.Path]::GetFileName($args[1]) -ne 'frontend-dist.tar.gz') { throw 'Missing Web upload' }
    throw 'WEB_UPLOAD_READY'
}
'''
            status, output = self.run_script(
                FORMAL, '-Version v3.2.7 -AllowDirty -SkipAndroid -ForceFrontendBuild', prelude,
            )
            self.assertNotEqual(status, 0)
            self.assertIn('WEB_UPLOAD_READY', output)
            self.assertEqual(output.splitlines().count('CLEAN_INSTALL'), 1)
            self.assertEqual(output.splitlines().count('WEB_BUILD'), 1)

    def test_cumulative_contract_requires_unchanged_inputs_since_green_run(self):
        for missing in ('Frontend', 'Backend'):
            for changed in (1, 0):
                with self.subTest(missing=missing, changed=changed):
                    prelude = NO_RELEASE_COMMANDS + WEB_STUBS + (
                        f"\n$missing = '{missing}'\n$changed = {changed}\n"
                        "function New-Item { throw 'REACHED_LOCAL_BUILD' }\n"
                    )
                    status, output = self.run_script(
                        FORMAL, '-Version v3.2.7 -AllowDirty -SkipAndroid -ForceFrontendBuild', prelude,
                    )
                    self.assertNotEqual(status, 0)
                    self.assertIn('CHECKED_GREEN_PARENT', output)
                    if changed:
                        self.assertIn('Missing cumulative CI coverage for ' + missing, output)
                        self.assertNotIn('REACHED_LOCAL_BUILD', output)
                    else:
                        self.assertIn('REACHED_LOCAL_BUILD', output)


SOURCE_STUB = r'''
function git {
    $global:LASTEXITCODE = 0
    $sha = 'b' * 40
    switch ($args[2]) {
        'rev-parse' {
            if ($args[4] -cne "${sha}^{commit}") { throw 'Unexpected revision' }
            $sha
        }
        'show' {
            if ($args[3] -cne "${sha}:VERSION") { throw 'Unexpected VERSION lookup' }
            'v3.2.7'
        }
        '-c' {
            if ($prepared) { throw 'Unexpected second archive' }
            if ($args[4] -ne 'archive' -or $args[7] -cne $sha -or !$fixture) { throw 'Unexpected archive' }
            New-Item -ItemType File -Path $args[6].Substring(9) | Out-Null
        }
        default { throw 'Unexpected Git command' }
    }
}
'''

NO_RELEASE_COMMANDS = SOURCE_STUB + r'''
function ssh { throw 'UNEXPECTED_RELEASE_COMMAND: ssh' }
function scp { throw 'UNEXPECTED_RELEASE_COMMAND: scp' }
function npm { throw 'UNEXPECTED_RELEASE_COMMAND: npm' }
function npm.cmd { throw 'UNEXPECTED_RELEASE_COMMAND: npm.cmd' }
function npx.cmd { throw 'UNEXPECTED_RELEASE_COMMAND: npx.cmd' }
function Invoke-RestMethod { throw 'UNEXPECTED_RELEASE_COMMAND: HTTP' }
'''


ANDROID_BUILD_STUBS = r'''
function Join-Path {
    param($Path, $ChildPath)
    if ($ChildPath -like 'android-release-*') { $Path = $fixture }
    Microsoft.PowerShell.Management\Join-Path $Path $ChildPath
}
function tar {
    if ($args[0] -ne '-xf' -or !(Test-Path $args[1]) -or $args[2] -ne '-C') { throw 'Unexpected extraction' }
    Copy-Item -LiteralPath (Join-Path $fixture 'frontend') -Destination $args[3] -Recurse
    $global:LASTEXITCODE = 0
}
function Invoke-RestMethod {
    param($Uri, $TimeoutSec, $MaximumRedirection, $Headers)
    if ($Uri -ne 'https://110.42.240.113/downloads/version.json') { throw 'Unexpected metadata URI' }
    @{ versionCode = 17 }
}
function npm.cmd {
    if ($prepared) { throw 'Unexpected second npm install or typecheck' }
    if (($args -join ' ') -eq 'ci --engine-strict=false') { $global:LASTEXITCODE = 0; return }
    if (($args -join ' ') -ne 'run build' -or $env:VITE_API_ORIGIN -ne 'https://110.42.240.113' -or
        $env:ANDROID_KEYSTORE_PASSWORD) { throw 'Unexpected npm build inputs' }
    New-Item -ItemType Directory dist | Out-Null
    Set-Content dist/index.html android -Encoding ASCII
    $global:LASTEXITCODE = 0
}
function npx.cmd {
    if ($prepared) {
        if ($env:CAPACITOR_WEB_DIR -ne 'dist-android' -or $env:VITE_API_ORIGIN -ne 'https://110.42.240.113') {
            throw 'Android environment not isolated'
        }
        if (($args -join ' ') -eq 'vite build --outDir dist-android') {
            if (Test-Path dist-android) { throw 'Stale Android output' }
            New-Item -ItemType Directory dist-android | Out-Null
            Set-Content dist-android/index.html android -Encoding ASCII
            $global:LASTEXITCODE = 0
            return
        }
    }
    if (($args -join ' ') -ne 'cap sync android') { throw 'Unexpected Capacitor command' }
    $global:LASTEXITCODE = 0
}
function scp {
    if ($args[0] -notlike '*\pam-android-latest.apk' -or $args[1] -notlike '*\version.json' -or
        $args[2] -notlike 'tencent-pam:/home/pamtest/pam-formal/.android-release-*/') {
        throw 'Unexpected Android upload inputs'
    }
    Write-Host 'STAGED_ANDROID_RELEASE'
    $global:LASTEXITCODE = 0
}
function ssh {
    param($Machine, $RemoteCommand)
    if ($Machine -ne 'tencent-pam' -or $env:ANDROID_KEYSTORE_PASSWORD) { throw 'Unexpected SSH inputs' }
    if ($RemoteCommand -like 'umask 077*') {
        $global:LASTEXITCODE = 0
        return
    }
    $script = $input | Out-String
    if ($RemoteCommand -notlike '*bash -s' -or $script -notmatch 'version_code = 18' -or
        $script -notmatch 'version_name = "3\.2\.7"' -or $script -notmatch 'verify\(downloads\)') {
        throw 'Unexpected remote Android publication script'
    }
    Write-Host 'VERIFIED_ANDROID_RELEASE'
    $global:LASTEXITCODE = 0
}
'''


FORMAL_PREFLIGHT_STUBS = r'''
function git {
    $global:LASTEXITCODE = 0
    switch ($args[2]) {
        'show-ref' { $global:LASTEXITCODE = 1 }
        'rev-parse' { 'b' * 40 }
        'show' { 'v3.2.7' }
        'diff' {
            $diff = $args[3..($args.Count-1)] -join ' '
            # PowerShell consumes the -- separator when calling a function stub.
            if ($diff -ne "--quiet $('a' * 40)^{commit} $('b' * 40) frontend/" -and
                $diff -ne "--quiet $('a' * 40)..$('b' * 40) frontend/ backend/pam/market/data/ backend/tests/fixtures/") {
                throw 'UNEXPECTED_RELEASE_COMMAND: git diff arguments'
            }
            if ($frontendChanged) { $global:LASTEXITCODE = 1 }
        }
        default { throw 'UNEXPECTED_RELEASE_COMMAND: git' }
    }
}
function Test-Path { $false }
function New-Item { throw 'REACHED_LOCAL_BUILD' }
'''


WEB_STUBS = r'''
function Join-Path {
    param($Path, $ChildPath)
    if ($fixture -and $ChildPath -like 'release-v*') { $Path = $fixture }
    Microsoft.PowerShell.Management\Join-Path $Path $ChildPath
}
function ssh {
    $global:LASTEXITCODE = 0
    if ($args[1] -match 'readlink -e') { return '/home/pamtest/pam-formal-releases/' + ('a' * 40) }
    if ($args[1] -like 'umask 077*') { return }
    if (($input | Out-String) -notmatch 'REUSE_FRONTEND="1"') { throw 'Expected reuse' }
    Write-Host 'REUSED_FRONTEND'
}
function scp {
    if ($args.Count -ne 2 -or [IO.Path]::GetFileName($args[0]) -ne 'source.tar.gz') { throw 'Unexpected upload' }
    $global:LASTEXITCODE = 0
}
function gh {
    $global:LASTEXITCODE = 0
    if ($args[3] -eq ('b' * 40)) {
        $name = if ($missing -eq 'Backend') { 'Frontend' } else { 'Backend' }
    } elseif ($args[3] -eq ('c' * 40)) {
        $name = $missing
    } else { throw 'Unexpected CI lookup' }
    ConvertTo-Json -Compress -InputObject @(@{workflowName="$name product contracts"; status='completed'; conclusion='success'})
}
function git {
    $global:LASTEXITCODE = 0
    switch ($args[2]) {
        'rev-parse' { 'b' * 40 }
        'show' { 'v3.2.7' }
        'rev-list' { 'c' * 40 }
        'diff' {
            if (!$missing) { return }
            $paths = if ($missing -eq 'Frontend') { 'frontend/ backend/tests/fixtures/' } else { 'backend/ ops/server/ ops/tests/' }
            if (($args[5..($args.Count-1)] -join ' ') -ne $paths) { throw 'Wrong contract paths' }
            if ($args[4] -eq "$('a' * 40)..$('b' * 40)") { $global:LASTEXITCODE = 1; return }
            if ($args[4] -ne "$('c' * 40)..$('b' * 40)") { throw 'Wrong parent' }
            Write-Host 'CHECKED_GREEN_PARENT'
            $global:LASTEXITCODE = $changed
        }
        '-c' { if (!$ForceFrontendBuild -and $args[5] -ne '--format=tar.gz') { throw 'Unexpected frontend archive' } }
        default { throw 'Unexpected git command' }
    }
}
'''


class FormalAndroidWiringTest(unittest.TestCase):
    def test_remote_staging_precedes_lock_and_rechecks_link(self):
        script = FORMAL.read_text(encoding='utf-8')
        lock = script.index('flock -n 9')
        for operation in ('tar -xzf', 'cp -aT', 'chmod 644'):
            self.assertLess(script.rindex(operation), lock)
        self.assertLess(script.index('resolve_previous', lock), script.index('call_command("migrate"'))
        self.assertIn('$AndroidArgs.PreparedFrontendPath = $Frontend', script)

    def test_gradle_properties(self):
        settings = (LOCAL.parents[1] / 'frontend/android/gradle.properties').read_text().splitlines()
        for option in ('parallel', 'daemon', 'caching', 'configuration-cache'):
            self.assertIn(f'org.gradle.{option}=true', settings)
        self.assertIn('org.gradle.jvmargs=-Xmx4g -XX:+UseG1GC', settings)
        self.assertIn('android.useAndroidX=true', settings)

    def test_android_arguments_and_order_preserve_formal_deploy_gate(self):
        script = FORMAL.read_text(encoding='utf-8')
        parameters = script.split("$ErrorActionPreference = 'Stop'", 1)[0]
        for parameter in ('SyncAndroid', 'SkipAndroid', 'AndroidVersionCode', 'AndroidNotes'):
            with self.subTest(parameter=parameter):
                self.assertRegex(parameters, rf'\${parameter}\b')
        signing_check = script.index('Android signing script not found')
        remote_stage = script.index('$RemoteStage =')
        deploy_check = script.index('throw "Remote deploy failed')
        invocation = re.search(r'& .*release_android\.ps1[^\n]* @AndroidArgs', script)
        self.assertIsNotNone(invocation)
        self.assertLess(signing_check, remote_stage)
        self.assertLess(remote_stage, deploy_check)
        self.assertLess(deploy_check, invocation.start())
        self.assertIn('Retry with -SyncAndroid', script[invocation.end():])
        for wiring in ('Version = $Version', 'AndroidVersionCode = $AndroidVersionCode',
                       'Notes = $AndroidNotes', 'SourceSha = $Sha', 'ExpectedFormalSha = $Sha'):
            self.assertIn(wiring, script[deploy_check:invocation.start()])


if __name__ == '__main__':
    unittest.main()
