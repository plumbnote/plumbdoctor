# PlumbDoctor one-line installer for Windows PowerShell.
#
#   irm https://raw.githubusercontent.com/plumbnote/plumbdoctor/main/install.ps1 | iex
#
# Installs the CLI and the desktop app with pipx when available, then uv, then a
# private venv under %LOCALAPPDATA%\PlumbDoctor. No admin rights, no downloaded
# binary execution. Overrides: -Ref (branch or tag, default v1.2.0), -Source,
# -Method (auto|pipx|uv|venv), -InstallDir, -BinDir, -NoPathUpdate, -NoShortcut,
# -DryRun. Matching PLUMBDOCTOR_* environment variables work too, which is handy
# with `irm | iex`.
[CmdletBinding()]
param(
    [string]$Ref = $env:PLUMBDOCTOR_REF,
    [string]$Source = $env:PLUMBDOCTOR_SOURCE,
    [ValidateSet('auto', 'pipx', 'uv', 'venv', '')]
    [string]$Method = $env:PLUMBDOCTOR_METHOD,
    [string]$InstallDir = $env:PLUMBDOCTOR_INSTALL_DIR,
    [string]$BinDir = $env:PLUMBDOCTOR_BIN_DIR,
    [switch]$NoPathUpdate,
    [switch]$NoShortcut,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
if ($env:PLUMBDOCTOR_INSTALL_DRY_RUN -eq '1') { $DryRun = $true }
$Repo = if ($env:PLUMBDOCTOR_REPO) { $env:PLUMBDOCTOR_REPO } else { 'plumbnote/plumbdoctor' }
if (-not $Ref) { $Ref = 'v1.2.0' }
if (-not $Method) { $Method = 'auto' }
$AssetUrl = if ($env:PLUMBDOCTOR_ARCHIVE_URL) {
    $env:PLUMBDOCTOR_ARCHIVE_URL
} else {
    "https://github.com/$Repo/archive/$Ref.tar.gz"
}

function Invoke-InstallStep {
    param([string]$FilePath, [string[]]$Arguments)
    if ($DryRun) {
        Write-Host "dry-run: $FilePath $($Arguments -join ' ')"
        return
    }
    # Windows PowerShell 5.1 turns native stderr (pip warnings) into terminating
    # errors under 'Stop' when output is redirected; judge success by exit code.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $FilePath @Arguments
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath exited with code $LASTEXITCODE"
    }
}

function Get-ToolPath {
    # Ask pipx or uv where it puts scripts/venvs; fall back to their shared default (~\.local\...).
    param([string]$FilePath, [string[]]$Arguments, [string]$Default)
    if (-not $DryRun) {
        try {
            $out = & $FilePath @Arguments 2>$null | Select-Object -Last 1
            if ($LASTEXITCODE -eq 0 -and $out -and $out.Trim()) { return $out.Trim() }
        } catch { }
    }
    return $Default
}

function Add-StartMenuShortcut {
    # Per-user Start Menu entry (no admin), so Windows search finds the app on every install method.
    param([string]$Target, [string]$Icon)
    if ($NoShortcut) { return }
    $Programs = [Environment]::GetFolderPath('Programs')
    $Shortcut = Join-Path $Programs 'PlumbDoctor.lnk'
    if ($DryRun) {
        Write-Host "dry-run: create Start Menu shortcut $Shortcut -> $Target"
        return
    }
    if (-not $Programs -or -not (Test-Path $Target)) {
        Write-Warning "No Start Menu shortcut: $Target was not found."
        return
    }
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($Shortcut)
    $lnk.TargetPath = $Target
    $lnk.WorkingDirectory = $env:USERPROFILE
    $lnk.Description = 'PlumbDoctor - find the first broken handoff in a workflow run'
    if ($Icon -and (Test-Path $Icon)) { $lnk.IconLocation = "$Icon,0" }
    $lnk.Save()
    Write-Host 'Added Start Menu shortcut: PlumbDoctor'
}

$IconInPackage = 'Lib\site-packages\plumbdoctor\assets\plumbdoctor.ico'
$LocalBin = Join-Path $env:USERPROFILE '.local\bin'

if ($Source) {
    $Spec = $Source
    Write-Host "Source: $Spec"
} else {
    $Spec = "plumbdoctor[gui] @ $AssetUrl"
    Write-Host "Source: $AssetUrl"
}
$DoneMessage = 'Done. First run: plumbdoctor demo   (desktop app: plumbdoctor-gui)'

$pipx = Get-Command pipx -ErrorAction SilentlyContinue
$uv = Get-Command uv -ErrorAction SilentlyContinue
if ($Method -eq 'pipx' -and -not $pipx) { throw 'Method pipx requested but pipx is not installed' }
if ($Method -eq 'uv' -and -not $uv) { throw 'Method uv requested but uv is not installed' }

if ($pipx -and ($Method -eq 'auto' -or $Method -eq 'pipx')) {
    Write-Host 'Installing PlumbDoctor with pipx...'
    Invoke-InstallStep -FilePath $pipx.Source -Arguments @('install', '--force', $Spec)
    $toolBin = Get-ToolPath $pipx.Source @('environment', '--value', 'PIPX_BIN_DIR') $LocalBin
    $toolVenvs = Get-ToolPath $pipx.Source @('environment', '--value', 'PIPX_LOCAL_VENVS') (Join-Path $env:USERPROFILE 'pipx\venvs')
    Add-StartMenuShortcut (Join-Path $toolBin 'plumbdoctor-gui.exe') (Join-Path $toolVenvs "plumbdoctor\$IconInPackage")
    Write-Host $DoneMessage
    return
}

if ($uv -and ($Method -eq 'auto' -or $Method -eq 'uv')) {
    Write-Host 'Installing PlumbDoctor with uv tool...'
    Invoke-InstallStep -FilePath $uv.Source -Arguments @('tool', 'install', '--force', $Spec)
    $toolBin = Get-ToolPath $uv.Source @('tool', 'dir', '--bin') $LocalBin
    $toolVenvs = Get-ToolPath $uv.Source @('tool', 'dir') (Join-Path $env:APPDATA 'uv\tools')
    Add-StartMenuShortcut (Join-Path $toolBin 'plumbdoctor-gui.exe') (Join-Path $toolVenvs "plumbdoctor\$IconInPackage")
    Write-Host $DoneMessage
    return
}

$Python = $env:PLUMBDOCTOR_PYTHON
if (-not $Python) {
    foreach ($name in @('python', 'py')) {
        $pythonCmd = Get-Command $name -ErrorAction SilentlyContinue
        # Skip the Microsoft Store alias stub, which opens the Store instead of running Python.
        if ($pythonCmd -and $pythonCmd.Source -notlike '*\WindowsApps\*') {
            $Python = $pythonCmd.Source
            break
        }
    }
}
if (-not $Python) {
    throw 'Python 3.11 or newer is required (https://www.python.org/downloads/)'
}
& $Python -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.11 or newer is required; found $(& $Python --version 2>&1)"
}

$Base = if ($InstallDir) { $InstallDir } else { Join-Path $env:LOCALAPPDATA 'PlumbDoctor' }
$Venv = Join-Path $Base 'venv'
$Bin = if ($BinDir) { $BinDir } else { Join-Path $Base 'bin' }
$VenvPython = Join-Path $Venv 'Scripts\python.exe'
$GuiExe = Join-Path $Venv 'Scripts\plumbdoctor-gui.exe'

Write-Host "Installing PlumbDoctor into $Venv ..."
Invoke-InstallStep -FilePath $Python -Arguments @('-m', 'venv', $Venv)
Invoke-InstallStep -FilePath $VenvPython -Arguments @('-m', 'pip', 'install', '--disable-pip-version-check', '--upgrade', $Spec)

if ($DryRun) {
    Write-Host "dry-run: write $Bin\plumbdoctor.cmd and $Bin\plumbdoctor-gui.cmd"
} else {
    New-Item -ItemType Directory -Force -Path $Bin | Out-Null
    Set-Content -Path (Join-Path $Bin 'plumbdoctor.cmd') -Encoding ASCII -Value @(
        '@echo off',
        "`"$VenvPython`" -m plumbdoctor %*"
    )
    Set-Content -Path (Join-Path $Bin 'plumbdoctor-gui.cmd') -Encoding ASCII -Value @(
        '@echo off',
        "start `"`" `"$GuiExe`" %*"
    )
}

Add-StartMenuShortcut $GuiExe (Join-Path $Venv $IconInPackage)

$onPath = ($env:Path -split ';') -contains $Bin
if (-not $onPath -and -not $NoPathUpdate -and -not $DryRun) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if ($userPath -notlike "*$Bin*") {
        $newPath = if ($userPath) { "$userPath;$Bin" } else { $Bin }
        [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
        Write-Host "Added $Bin to your user PATH. Open a new terminal to use it."
    }
}

Write-Host $DoneMessage
