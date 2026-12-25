
$ErrorActionPreference = "Stop"

$ProjectRoot = "D:\rPPG_assessment_DIS"
$PatchZip = Join-Path $PSScriptRoot "sprint1_5_patch.zip"

if (-not (Test-Path $ProjectRoot)) {
    throw "Project directory not found: $ProjectRoot"
}
if (-not (Test-Path $PatchZip)) {
    throw "Patch ZIP not found beside this script: $PatchZip"
}

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupRoot = Join-Path $ProjectRoot ".backups\sprint1_5_$Stamp"
$ExtractRoot = Join-Path $env:TEMP "rppg_sprint1_5_$Stamp"

New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null
New-Item -ItemType Directory -Force -Path $ExtractRoot | Out-Null

$RelativeFiles = @(
    "app\main.py",
    "app\services\video_processor.py",
    "app\services\signal_processing.py",
    "app\vision\roi_extractor.py",
    "static\app.js",
    "static\index.html",
    "tests\test_signal_processing.py",
    "PATCH_README.md"
)

Expand-Archive -LiteralPath $PatchZip -DestinationPath $ExtractRoot -Force

foreach ($Relative in $RelativeFiles) {
    $Destination = Join-Path $ProjectRoot $Relative
    $Source = Join-Path $ExtractRoot $Relative
    if (-not (Test-Path $Source)) {
        throw "Patch is missing expected file: $Relative"
    }

    if (Test-Path $Destination) {
        $Backup = Join-Path $BackupRoot $Relative
        $BackupDirectory = Split-Path $Backup -Parent
        New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null
        Copy-Item -LiteralPath $Destination -Destination $Backup -Force
    }

    $DestinationDirectory = Split-Path $Destination -Parent
    New-Item -ItemType Directory -Force -Path $DestinationDirectory | Out-Null
    Copy-Item -LiteralPath $Source -Destination $Destination -Force
}

Write-Host ""
Write-Host "Sprint 1.5 patch installed."
Write-Host "Backup: $BackupRoot"
Write-Host ""
Write-Host "Next, run these commands:"
Write-Host "Set-Location `"$ProjectRoot`""
Write-Host ".\.venv\Scripts\Activate.ps1"
Write-Host "python -m pytest -q"
Write-Host "python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
Write-Host ""
Write-Host "New output per analysis: signal_analysis.json"
Write-Host "Do not interpret experimental HR candidates as medical measurements."

Remove-Item -LiteralPath $ExtractRoot -Recurse -Force
