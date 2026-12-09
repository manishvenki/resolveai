$ErrorActionPreference = "Stop"

Write-Host "Checking Git tracked and staged files for secrets or .env files..." -ForegroundColor Cyan

$trackedFiles = git ls-files
$forbiddenFiles = $trackedFiles | Where-Object {
    $_ -match '(^|/)\.env(\.|$)' -and $_ -notmatch '\.env\.example$'
}

if ($forbiddenFiles) {
    Write-Error "Forbidden environment files detected in Git index:`n$($forbiddenFiles -join "`n")"
    exit 1
}

$patterns = @(
    'AIza[0-9A-Za-z\-_]{35}',
    'AQ\.[0-9A-Za-z\-_]{20,}',
    'GOCSPX-[0-9A-Za-z\-_]{15,}',
    'gsk_[0-9A-Za-z]{20,}',
    'ghp_[0-9A-Za-z]{20,}',
    'gho_[0-9A-Za-z]{20,}',
    'mongodb(\+srv)?://[^<\s]+:[^<\s]+@',
    '-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----'
)

$findings = @()
foreach ($file in $trackedFiles) {
    if (-not (Test-Path $file)) { continue }
    $content = Get-Content -Path $file -Raw -ErrorAction SilentlyContinue
    if (-not $content) { continue }
    foreach ($pattern in $patterns) {
        if ($content -match $pattern) {
            $findings += "$file matched pattern: $pattern"
        }
    }
}

if ($findings.Count -gt 0) {
    Write-Error "Potential secret leak detected:`n$($findings -join "`n")"
    exit 1
}

Write-Host "Secret scan passed: 0 credentials or forbidden .env files in Git." -ForegroundColor Green
