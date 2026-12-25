

Set-Location "D:\rPPG_assessment_DIS"

$files = @(
    "app\main.py",
    "app\config.py",
    "app\schemas.py",
    "app\vision\roi_extractor.py",
    "app\services\video_processor.py",
    "static\app.js",
    "static\index.html",
    "static\style.css",
    "requirements.txt"
)

$existing = $files | Where-Object { Test-Path $_ }

Compress-Archive `
    -Path ($existing | ForEach-Object { Join-Path (Get-Location) $_ }) `
    -DestinationPath ".\sprint1_5_current_code.zip" `
    -Force

Write-Host "`nCode package created: $((Get-Location).Path)\sprint1_5_current_code.zip"
Write-Host "Included files: $($existing.Count)"
