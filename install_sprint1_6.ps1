[CmdletBinding()]
param(
    [string]$ProjectRoot = "D:\rPPG_assessment_DIS",
    [string]$VercelOrigin = ""
)

$ErrorActionPreference = "Stop"

function Backup-File([string]$Path) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $backup = "$Path.bak-$stamp"
    Copy-Item -LiteralPath $Path -Destination $backup
    Write-Host "Backup: $backup" -ForegroundColor DarkGray
}

try {
    $ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
    $jsPath = Join-Path $ProjectRoot "static\app.js"
    $pyPath = Join-Path $ProjectRoot "app\main.py"

    if (!(Test-Path $jsPath) -or !(Test-Path $pyPath)) {
        throw "Expected files not found. Check ProjectRoot: $ProjectRoot"
    }

    $js = Get-Content -LiteralPath $jsPath -Raw
    $py = Get-Content -LiteralPath $pyPath -Raw

    # Add backend base URLs once.
    if ($js -notmatch '(?m)^const\s+API_BASE\s*=') {
        $js = 'const API_BASE = "https://rppg-dis-assessment.onrender.com";' + "`r`n" +
              'const WS_BASE = API_BASE.replace(/^http/, "ws");' + "`r`n`r`n" + $js
    }

    # Rewrite URLs while tolerating whitespace/newlines between fetch( and its argument.
    $js = [regex]::Replace(
        $js,
        'fetch\(\s*"/api/v1/upload"',
        'fetch(`${API_BASE}/api/v1/upload`'
    )
    $js = [regex]::Replace(
        $js,
        'fetch\(\s*`/api/v1/results/',
        'fetch(`${API_BASE}/api/v1/results/'
    )
    $js = [regex]::Replace(
        $js,
        'link\.href\s*=\s*`/api/v1/results/',
        'link.href = `${API_BASE}/api/v1/results/'
    )

    # Convert webcam WebSocket URL to the Render backend.
    $js = [regex]::Replace(
        $js,
        'const\s+scheme\s*=\s*location\.protocol\s*===\s*"https:"\s*\?\s*"wss"\s*:\s*"ws";\s*',
        ''
    )
    $js = [regex]::Replace(
        $js,
        'new\s+WebSocket\(`\$\{scheme\}://\$\{location\.host\}/api/v1/live/\$\{sessionId\}`\)',
        'new WebSocket(`${WS_BASE}/api/v1/live/${sessionId}`)'
    )

    # Verify no relative backend URLs remain in the known API patterns.
    if ($js -match 'fetch\(\s*"/api/v1/|fetch\(\s*`/api/v1/|link\.href\s*=\s*`/api/v1/|location\.host\}/api/v1/live') {
        throw "Some relative API/WebSocket URLs remain. app.js was not written; inspect its URL patterns."
    }

    # Add CORS middleware only if not already configured.
    if ($py -notmatch 'from fastapi\.middleware\.cors import CORSMiddleware') {
        if ($py -notmatch 'from fastapi import \(') {
            throw "Cannot locate FastAPI import block in app/main.py."
        }
        $py = $py -replace 'from fastapi import \(', "from fastapi.middleware.cors import CORSMiddleware`r`nfrom fastapi import ("
    }

    if ($py -notmatch 'app\s*=\s*FastAPI\(') {
        throw "Cannot locate FastAPI app declaration in app/main.py."
    }

    if ($py -notmatch 'app\.add_middleware\(\s*CORSMiddleware') {
        if ($VercelOrigin) {
            $originUri = [Uri]$VercelOrigin
            if ($originUri.Scheme -ne "https" -or $originUri.Host -notlike "*.vercel.app") {
                throw "VercelOrigin must be an HTTPS *.vercel.app URL."
            }
            $cors = @"
app.add_middleware(
    CORSMiddleware,
    allow_origins=["$VercelOrigin"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

"@
        }
        else {
            $cors = @'
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_origin_regex=r"https://[a-zA-Z0-9-]+\.vercel\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

'@
        }
        $py = [regex]::Replace(
            $py,
            '(app\s*=\s*FastAPI\([^\r\n]*\)\s*)',
            ('$1' + "`r`n" + $cors),
            1
        )
    }

    # Back up both files before writing.
    Backup-File $jsPath
    Backup-File $pyPath

    Set-Content -LiteralPath $jsPath -Value $js -Encoding UTF8
    Set-Content -LiteralPath $pyPath -Value $py -Encoding UTF8

    Write-Host "`nSUCCESS: app.js and main.py updated." -ForegroundColor Green
    Write-Host "API base: https://rppg-dis-assessment.onrender.com"
    if (!$VercelOrigin) {
        Write-Host "CORS currently allows Vercel *.vercel.app origins. Restrict to the final domain after deployment." -ForegroundColor Yellow
    }

    Write-Host "`nReview and push:" -ForegroundColor Cyan
    Write-Host "cd `"$ProjectRoot`""
    Write-Host "git diff"
    Write-Host "git add app/main.py static/app.js"
    Write-Host 'git commit -m "Connect Vercel frontend to Render backend"'
    Write-Host "git push origin master"
}
catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "No deployment or Git commands were run." -ForegroundColor Yellow
    exit 1
}
