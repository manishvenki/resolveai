<#
.SYNOPSIS
    Starts the ResolveAI local development stack (FastAPI backend + React Vite frontend).
.DESCRIPTION
    Launches the FastAPI backend on http://localhost:8000 and the Vite frontend on http://localhost:5173
    in the current console, cleaning up both processes automatically on exit or Ctrl+C.
.PARAMETER OpenBrowser
    Opens http://localhost:5173 in the default browser once both servers are listening.
#>
[CmdletBinding()]
param(
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"

$RepoRoot = $PSScriptRoot
$ApiDir = Join-Path $RepoRoot "apps\api"
$WebDir = Join-Path $RepoRoot "apps\web"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$VenvUvicorn = Join-Path $RepoRoot ".venv\Scripts\uvicorn.exe"
$NodeModules = Join-Path $RepoRoot "node_modules"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  ResolveAI — Local Application Runner  " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

if (-not (Test-Path $VenvPython) -or -not (Test-Path $VenvUvicorn)) {
    Write-Error "Python virtual environment not found at '.venv'. Create it and run: .\.venv\Scripts\pip.exe install -r apps\api\requirements-dev.txt"
    exit 1
}

if (-not (Test-Path $NodeModules)) {
    Write-Host "[setup] Installing workspace Node dependencies..." -ForegroundColor Yellow
    Push-Location $RepoRoot
    try {
        npm install
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    finally {
        Pop-Location
    }
}

$ApiEnv = Join-Path $ApiDir ".env"
$WebEnv = Join-Path $WebDir ".env"
if (-not (Test-Path $ApiEnv)) {
    Write-Warning "Missing apps/api/.env — copy apps/api/.env.example and populate credentials before running full features."
}
if (-not (Test-Path $WebEnv)) {
    Write-Warning "Missing apps/web/.env — copy apps/web/.env.example before starting the frontend."
}

$backendProc = $null
$frontendProc = $null

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -le 0) { return }
    try {
        $null = & taskkill.exe /PID $ProcessId /T /F 2>$null
    }
    catch {
        Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
    }
}

try {
    Write-Host "`n[1/2] Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Yellow
    $backendProc = Start-Process `
        -FilePath $VenvPython `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--reload-dir", "app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory $ApiDir `
        -PassThru `
        -NoNewWindow

    Write-Host "[2/2] Starting Vite frontend on http://localhost:5173 ..." -ForegroundColor Yellow
    $npmCmd = (Get-Command npm.cmd -ErrorAction Stop).Source
    $frontendProc = Start-Process `
        -FilePath $npmCmd `
        -ArgumentList "run", "dev:web" `
        -WorkingDirectory $RepoRoot `
        -PassThru `
        -NoNewWindow

    Write-Host "`nResolveAI is starting up:" -ForegroundColor Green
    Write-Host "  Frontend UI  : http://localhost:5173" -ForegroundColor White
    Write-Host "  Backend API  : http://localhost:8000/api/v1/health" -ForegroundColor White
    Write-Host "  OpenAPI Docs : http://localhost:8000/docs" -ForegroundColor White
    Write-Host "`nPress Ctrl+C to stop both servers.`n" -ForegroundColor DarkGray

    if ($OpenBrowser) {
        Start-Sleep -Seconds 3
        Start-Process "http://localhost:5173"
    }

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Milliseconds 500
    }

    if ($backendProc.HasExited) {
        Write-Warning "Backend process exited unexpectedly with code $($backendProc.ExitCode)."
    }
    if ($frontendProc.HasExited) {
        Write-Warning "Frontend process exited unexpectedly with code $($frontendProc.ExitCode)."
    }
}
finally {
    Write-Host "`nShutting down ResolveAI servers..." -ForegroundColor Yellow
    if ($frontendProc -and -not $frontendProc.HasExited) {
        Stop-ProcessTree -ProcessId $frontendProc.Id
    }
    if ($backendProc -and -not $backendProc.HasExited) {
        Stop-ProcessTree -ProcessId $backendProc.Id
    }
    Write-Host "Shutdown complete." -ForegroundColor Green
}
