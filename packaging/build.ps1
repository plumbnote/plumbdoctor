# Build dist/plumbdoctor/ (GUI and CLI). No network access is used.
# Usage: powershell -ExecutionPolicy Bypass -File packaging/build.ps1 [-SkipSelftest]
param(
    [switch]$SkipSelftest,
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Invoke-Step {
    param([string]$Label, [string[]]$Arguments)
    Write-Host "==> $Label"
    # Python tools log to stderr. When the caller redirects it, "Stop" would
    # abort on the first log line, so rely on the exit code instead.
    $ErrorActionPreference = "Continue"
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Label failed with exit code $LASTEXITCODE"
    }
}

Push-Location $root
$previousPlatform = $env:QT_QPA_PLATFORM
try {
    # PySide6-Addons is deliberately neither checked for nor required.
    foreach ($package in @("PySide6-Essentials", "pyinstaller")) {
        & $Python -c "import importlib.metadata as m, sys; m.version(sys.argv[1])" $package
        if ($LASTEXITCODE -ne 0) {
            throw "$package is not installed. Run: pip install -e "".[gui,dev]"""
        }
    }

    if (-not $SkipSelftest) {
        $env:QT_QPA_PLATFORM = "offscreen"
        Invoke-Step "unittest" @("-m", "unittest", "discover", "-s", "tests", "-v")
        Invoke-Step "pytest" @("-m", "pytest", "-q")
    }

    # Ensure the application icon exists before invoking PyInstaller.
    if (-not (Test-Path "$root/packaging/plumbdoctor.ico")) {
        Write-Host "==> generating packaging/plumbdoctor.ico"
        & $Python "$root/packaging/make_icon.py"
    }

    Invoke-Step "pyinstaller" @(
        "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", "dist", "--workpath", "build",
        "packaging/plumbdoctor.spec"
    )

    # The bundled demo trace is broken on purpose, so diagnose must exit 1.
    Write-Host "==> smoke test"
    & "dist/plumbdoctor/plumbdoctor.exe" diagnose "demo/fixture.json"
    if ($LASTEXITCODE -ne 1) {
        throw "built CLI returned $LASTEXITCODE, expected 1"
    }
    if (-not (Test-Path "dist/plumbdoctor/plumbdoctor-gui.exe")) {
        throw "plumbdoctor-gui.exe was not built"
    }
    Write-Host "Built dist/plumbdoctor/"
}
finally {
    $env:QT_QPA_PLATFORM = $previousPlatform
    Pop-Location
}