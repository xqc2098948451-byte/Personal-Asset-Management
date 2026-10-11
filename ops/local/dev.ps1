[CmdletBinding()]
param(
    [ValidateSet('backend', 'frontend')]
    [string]$Target = 'backend',
    [ValidateRange(0, 65535)]
    [int]$Port = 0,
    [string]$PythonPath,
    [string]$NodeDirectory
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$previousPath = $env:PATH

try {
    if ($Target -eq 'backend') {
        if (-not $PythonPath) {
            $PythonPath = Join-Path $repoRoot 'backend/.venv-current/Scripts/python.exe'
        }
        $PythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
        $pythonVersion = (& $PythonPath -c 'import platform; print(platform.python_version())').Trim()
        if ($LASTEXITCODE -ne 0 -or $pythonVersion -ne '3.13.16') {
            throw 'Use the reviewed Python 3.13.16 runtime and hash-enforced lock.'
        }
        if ($Port -eq 0) { $Port = 8000 }
        Push-Location (Join-Path $repoRoot 'backend')
        try {
            & $PythonPath -m waitress "--listen=127.0.0.1:$Port" 'pam.config.wsgi:application'
            $result = $LASTEXITCODE
        } finally {
            Pop-Location
        }
    } else {
        if (-not $NodeDirectory) {
            $NodeDirectory = Join-Path $PSScriptRoot '.artifacts/node-v24.21.0-win-x64'
        }
        $NodeDirectory = (Resolve-Path -LiteralPath $NodeDirectory).Path
        $node = Join-Path $NodeDirectory 'node.exe'
        $npm = Join-Path $NodeDirectory 'npm.cmd'
        $nodeVersion = (& $node --version).Trim()
        if ($LASTEXITCODE -ne 0 -or $nodeVersion -ne 'v24.21.0') {
            throw 'Use the reviewed Node 24.21.0 LTS runtime.'
        }
        $env:PATH = $NodeDirectory + ';' + $previousPath
        if ($Port -eq 0) { $Port = 5173 }
        Push-Location (Join-Path $repoRoot 'frontend')
        try {
            & $npm run dev -- --host 127.0.0.1 --port $Port
            $result = $LASTEXITCODE
        } finally {
            Pop-Location
        }
    }
} finally {
    $env:PATH = $previousPath
}

exit $result
