<#
.SYNOPSIS
    Build the ClickForMe Windows app and its portable zip.

.DESCRIPTION
    Runs the tests, does a clean PyInstaller build from packaging/clickforme.spec,
    and writes:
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

$AppName = 'ClickForMe'
$Root = Split-Path -Parent $PSScriptRoot
$DistDir = Join-Path $Root 'dist'
$WorkDir = Join-Path $Root 'build\pyinstaller'
$AppDir = Join-Path $DistDir $AppName
$Spec = Join-Path $Root 'packaging\clickforme.spec'

function Invoke-Native {
    param([string]$Step, [string]$Exe, [string[]]$Arguments)
    Write-Host "==> $Step" -ForegroundColor Cyan
    # PyInstaller logs to stderr. Windows PowerShell 5.1 turns redirected native
    # stderr into errors that 'Stop' would abort on, so judge by exit code only.
    $Previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Exe @Arguments 2>&1 | ForEach-Object { "$_" }
        $ExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $Previous
    }
    if ($ExitCode -ne 0) { throw "$Step failed (exit code $ExitCode)." }
}

function Write-BuildWarning {
    param([string]$Message)
    Write-Warning $Message
    if ($env:GITHUB_ACTIONS -eq 'true') { Write-Host "::warning::$Message" }
}

if (-not $Python) {
    $VenvPython = Join-Path $Root '.venv\Scripts\python.exe'
    if (Test-Path $VenvPython) { $Python = $VenvPython } else { $Python = 'python' }
}

Push-Location $Root
try {
    # Wrapped in a string so StrictMode does not fail on .Trim() when nothing is printed.
    $Version = "$(& $Python -c "import sys; sys.path.insert(0, 'src'); import clickforme; print(clickforme.__version__)")".Trim()
    if ($LASTEXITCODE -ne 0 -or -not $Version) { throw "Could not read clickforme.__version__ with $Python." }
    Write-Host "Building $AppName $Version with $Python"

    try {
        Invoke-Native -Step 'Check PyInstaller' -Exe $Python -Arguments @('-m', 'PyInstaller', '--version')
    }
    catch {
        throw "PyInstaller is not installed for $Python. Run: $Python -m pip install -e .[build]"
    }

    foreach ($Logo in @('app-logo.png', 'app-logo-header.png', 'app-logo.ico')) {
        if (-not (Test-Path (Join-Path $Root "logos\$Logo"))) {
            Write-BuildWarning "logos\$Logo is missing; the build continues without it."
        }
    }

    if (-not $SkipTests) {
        Invoke-Native -Step 'Run tests' -Exe $Python -Arguments @('-m', 'pytest', '-q')
    }

    Write-Host '==> Clean previous build output' -ForegroundColor Cyan
    foreach ($Path in @($WorkDir, $DistDir)) {
        if (Test-Path $Path) { Remove-Item -Recurse -Force $Path }
    }

    Invoke-Native -Step 'PyInstaller build' -Exe $Python -Arguments @(
        '-m', 'PyInstaller', '--noconfirm', '--clean',
        '--workpath', $WorkDir, '--distpath', $DistDir, $Spec
    )

    $ExePath = Join-Path $AppDir "$AppName.exe"
    if (-not (Test-Path $ExePath)) { throw "Build finished but $ExePath is missing." }
    Copy-Item (Join-Path $Root 'LICENSE') (Join-Path $AppDir 'LICENSE.txt')

    $ZipName = "$AppName-$Version-win64.zip"
    $ZipPath = Join-Path $DistDir $ZipName
    # Python's zipfile writes forward-slash entry names under a ClickForMe/ root folder.
    Invoke-Native -Step 'Create portable zip' -Exe $Python -Arguments @('-m', 'zipfile', '-c', $ZipPath, $AppDir)

    $Hash = (Get-FileHash -Algorithm SHA256 $ZipPath).Hash.ToLowerInvariant()
    [System.IO.File]::WriteAllText("$ZipPath.sha256", "$Hash  $ZipName`n")

    $FolderBytes = (Get-ChildItem -Recurse -File $AppDir | Measure-Object -Property Length -Sum).Sum
    Write-Host ''
    Write-Host "App folder : $AppDir ($([math]::Round($FolderBytes / 1MB, 1)) MB)" -ForegroundColor Green
    Write-Host "Executable : $ExePath ($([math]::Round((Get-Item $ExePath).Length / 1KB)) KB)" -ForegroundColor Green
    Write-Host "Portable   : $ZipPath ($([math]::Round((Get-Item $ZipPath).Length / 1MB, 1)) MB)" -ForegroundColor Green
    Write-Host "SHA256     : $Hash" -ForegroundColor Green
}
finally {
    Pop-Location
}
