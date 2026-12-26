[CmdletBinding()]
param(
    [string]$ProjectRoot = "D:\rPPG_assessment_DIS"
)

$ErrorActionPreference = "Stop"

try {
    $ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
    $indexPath = Join-Path $ProjectRoot "static\index.html"

    if (-not (Test-Path -LiteralPath $indexPath -PathType Leaf)) {
        throw "Cannot find static\index.html under $ProjectRoot"
    }

    $html = Get-Content -LiteralPath $indexPath -Raw

    $oldCss = 'href="/static/style.css"'
    $newCss = 'href="/style.css"'
    $oldJs  = 'src="/static/app.js"'
    $newJs  = 'src="/app.js"'

    $cssFound = $html.Contains($oldCss) -or $html.Contains($newCss)
    $jsFound  = $html.Contains($oldJs) -or $html.Contains($newJs)

    if (-not $cssFound) { throw 'Could not find the stylesheet reference in index.html.' }
    if (-not $jsFound)  { throw 'Could not find the JavaScript reference in index.html.' }

    $updated = $html.Replace($oldCss, $newCss).Replace($oldJs, $newJs)

    if ($updated -eq $html) {
        Write-Host "Asset references are already correct. No changes needed." -ForegroundColor Green
    }
    else {
        $backup = "$indexPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -LiteralPath $indexPath -Destination $backup
        Set-Content -LiteralPath $indexPath -Value $updated -Encoding UTF8
        Write-Host "Updated static asset references." -ForegroundColor Green
        Write-Host "Backup: $backup" -ForegroundColor DarkGray
    }

    Write-Host "`nCurrent references:" -ForegroundColor Cyan
    Select-String -LiteralPath $indexPath -Pattern 'href=|src='

    Write-Host "`nCheck that these files exist:" -ForegroundColor Cyan
    foreach ($file in @("style.css", "app.js")) {
        $path = Join-Path (Split-Path $indexPath -Parent) $file
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Missing asset: $path"
        }
        Write-Host "OK: static\$file"
    }

    Write-Host "`nNext: review and push the change:" -ForegroundColor Cyan
    Write-Host "cd `"$ProjectRoot`""
    Write-Host "git diff --check"
    Write-Host "git add static/index.html"
    Write-Host 'git commit -m "Fix static asset paths for Vercel"'
    Write-Host "git push origin master"
}
catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
