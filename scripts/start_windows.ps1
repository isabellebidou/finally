# Build and run the FinAlly container. Safe to run repeatedly.
# Usage: scripts\start_windows.ps1 [-NoOpen]
param([switch]$NoOpen)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Image = "finally"
$Container = "finally"
$Volume = "finally-data"
$Port = 8000
$Url = "http://localhost:$Port"

Set-Location $Root

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Add your OPENROUTER_API_KEY to enable chat."
}

docker build -t $Image .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Replace any existing container (running or stopped)
if (docker ps -aq --filter "name=^${Container}$") {
    docker rm -f $Container | Out-Null
}

docker run -d --name $Container -v "${Volume}:/app/db" -p "${Port}:8000" --env-file .env $Image | Out-Null
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "FinAlly is running at $Url"

if (-not $NoOpen) { Start-Process $Url }
