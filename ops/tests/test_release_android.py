import base64
import hashlib
import json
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
        result = subprocess.run(
            [POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
             '-EncodedCommand', encoded],
            capture_output=True, text=True, errors='replace', timeout=30,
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
            status, output = self.run_script(ANDROID, args, prelude=prelude)
            self.assertEqual(status, 0, output)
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
    if ($args[0] -eq 'tencent-pam' -and $args[1] -match 'downloads/version.json') {
        $global:LASTEXITCODE = 0
        return (@{source_sha = 'a' * 40} | ConvertTo-Json -Compress)
    }
    if ($args[0] -ne 'tencent-pam' -or $args[1] -notmatch 'readlink -e') {
        throw 'UNEXPECTED_RELEASE_COMMAND: ssh'
    }
    Write-Host 'CHECKED_PREVIOUS_RELEASE'
    $global:LASTEXITCODE = 0
    '/home/pamtest/pam-formal-releases/' + ('a' * 40) + '.candidate-' + ('c' * 32)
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
                self.assertEqual('CHECKED_PREVIOUS_RELEASE' in output, checks_previous, output)
                self.assertNotIn('UNEXPECTED_RELEASE_COMMAND', output)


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
    if (($args -join ' ') -eq 'ci --engine-strict=false') { $global:LASTEXITCODE = 0; return }
    if (($args -join ' ') -ne 'run build' -or $env:VITE_API_ORIGIN -ne 'https://110.42.240.113' -or
        $env:ANDROID_KEYSTORE_PASSWORD) { throw 'Unexpected npm build inputs' }
    $global:LASTEXITCODE = 0
}
function npx.cmd {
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
            if (($args[3..6] -join ' ') -ne "--quiet $('a' * 40)^{commit} $('b' * 40) frontend/") {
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


class FormalAndroidWiringTest(unittest.TestCase):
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
