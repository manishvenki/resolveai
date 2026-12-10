$ErrorActionPreference = "Stop"

Write-Host "=== ResolveAI Full Verification ===" -ForegroundColor Cyan

Write-Host "`n[1/5] Checking shared TypeScript contracts..." -ForegroundColor Yellow
npm run typecheck --workspace=@resolveai/shared
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n[2/5] Checking frontend TypeScript, ESLint, Vitest, and Vite build..." -ForegroundColor Yellow
npm run typecheck:web
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run lint:web
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run test:web
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run build:web
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n[3/5] Checking backend Ruff, Mypy, and Pytest..." -ForegroundColor Yellow
Push-Location apps/api
try {
    & ..\..\.venv\Scripts\ruff.exe check app tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & ..\..\.venv\Scripts\mypy.exe app tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & ..\..\.venv\Scripts\pytest.exe -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "`n[4/5] Running secret hygiene scan..." -ForegroundColor Yellow
& .\scripts\check-secrets.ps1
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n[5/5] All ResolveAI verification checks passed!" -ForegroundColor Green
