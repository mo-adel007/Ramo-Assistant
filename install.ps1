# Ramo Speech-to-Text — Windows installer
# Replaces the Ubuntu setup.sh. Creates a Python 3.13 venv, installs
# dependencies, and (optionally) registers autostart via a Startup-folder
# shortcut that launches the app windowless with pythonw.exe.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1            # install
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -NoAutostart
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Uninstall # remove autostart

param(
    [switch]$NoAutostart,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$AppDir = $PSScriptRoot
$Venv   = Join-Path $AppDir ".venv"
$PyW    = Join-Path $Venv "Scripts\pythonw.exe"
$Startup = [Environment]::GetFolderPath("Startup")
$ShortcutPath = Join-Path $Startup "Ramo Speech-to-Text.lnk"

function Remove-Autostart {
    if (Test-Path $ShortcutPath) {
        Remove-Item $ShortcutPath -Force
        Write-Host "Removed autostart shortcut." -ForegroundColor Yellow
    } else {
        Write-Host "No autostart shortcut found." -ForegroundColor Yellow
    }
}

if ($Uninstall) {
    Remove-Autostart
    return
}

# 1. Locate Python 3.13 ------------------------------------------------------
Write-Host "==> Locating Python 3.13..." -ForegroundColor Cyan
$py = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    $py = "py -3.13"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $py = "python"
} else {
    throw "Python not found. Install Python 3.13 from python.org and re-run."
}

# 2. Create venv -------------------------------------------------------------
if (-not (Test-Path $Venv)) {
    Write-Host "==> Creating virtual environment..." -ForegroundColor Cyan
    Invoke-Expression "$py -m venv `"$Venv`""
} else {
    Write-Host "==> Reusing existing venv." -ForegroundColor Cyan
}

# 3. Install dependencies ----------------------------------------------------
Write-Host "==> Installing dependencies (this downloads ~2-3 GB incl. CUDA/cuDNN)..." -ForegroundColor Cyan
& (Join-Path $Venv "Scripts\python.exe") -m pip install --upgrade pip
& (Join-Path $Venv "Scripts\python.exe") -m pip install -r (Join-Path $AppDir "requirements.txt")

# 4. Self-test (loads the model, verifies GPU/CPU) ---------------------------
Write-Host "==> Running self-test (loads Whisper model)..." -ForegroundColor Cyan
& (Join-Path $Venv "Scripts\python.exe") (Join-Path $AppDir "main.py") --selftest

# 5. Autostart shortcut ------------------------------------------------------
if (-not $NoAutostart) {
    Write-Host "==> Registering autostart shortcut..." -ForegroundColor Cyan
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($ShortcutPath)
    $sc.TargetPath       = $PyW
    $sc.Arguments        = "`"$(Join-Path $AppDir 'main.py')`""
    $sc.WorkingDirectory = $AppDir
    $sc.WindowStyle      = 7   # minimized / no window
    $sc.Description      = "Ramo Speech-to-Text push-to-talk dictation"
    $sc.Save()
    Write-Host "Autostart shortcut created at:`n  $ShortcutPath" -ForegroundColor Green
} else {
    Write-Host "Skipping autostart (-NoAutostart)." -ForegroundColor Yellow
}

Write-Host "`nDone. Launch now with:" -ForegroundColor Green
Write-Host "  `"$PyW`" `"$(Join-Path $AppDir 'main.py')`"" -ForegroundColor Green
Write-Host "Or run start.bat. Hold Right Ctrl to dictate; quit from the tray icon." -ForegroundColor Green
