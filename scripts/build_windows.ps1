<#
.SYNOPSIS
    Build the ClickForMe Windows app and its portable zip.

.DESCRIPTION
    Picks a Python interpreter and runs scripts/build_release.py, which runs the
    tests, does a clean PyInstaller build from packaging/clickforme.spec, and writes:
        dist/ClickForMe/ClickForMe.exe              (one-folder app)
        dist/ClickForMe-<version>-win64.zip         (portable zip of that folder)
        dist/ClickForMe-<version>-win64.zip.sha256  (checksum)
    Works in Windows PowerShell 5.1 and PowerShell 7.

.PARAMETER Python
    Python interpreter to build with. Defaults to .venv\Scripts\python.exe in
    the repository, or "python" on PATH if there is no .venv.

.PARAMETER SkipTests
    Skip pytest (the release workflow runs it in its own step).

.EXAMPLE
    .\scripts\build_windows.ps1
    .\scripts\build_windows.ps1 -Python C:\path\to\python.exe -SkipTests
#>
[CmdletBinding()]
param(
    [string]$Python,
    [switch]$SkipTests
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
if (-not $Python) {
    $VenvPython = Join-Path $Root '.venv\Scripts\python.exe'
    if (Test-Path $VenvPython) { $Python = $VenvPython } else { $Python = 'python' }
}

$Arguments = @((Join-Path $Root 'scripts\build_release.py'))
if ($SkipTests) { $Arguments += '--skip-tests' }

# PyInstaller logs to stderr. Windows PowerShell 5.1 turns redirected native
# stderr into errors that 'Stop' would abort on, so judge by exit code only.
$ErrorActionPreference = 'Continue'
& $Python @Arguments 2>&1 | ForEach-Object { "$_" }
$ExitCode = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($ExitCode -ne 0) { throw "Build failed (exit code $ExitCode)." }
