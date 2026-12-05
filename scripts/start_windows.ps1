$ErrorActionPreference = 'Stop'

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker is required to run FinAlly. Install Docker Desktop and try again.'
}

Push-Location $RootDir
try {
    & docker build -t finally .
    if ($LASTEXITCODE -ne 0) { throw "Docker build failed with exit code $LASTEXITCODE" }

    $Existing = & docker container inspect finally 2>$null
    if ($LASTEXITCODE -eq 0) {
        & docker rm -f finally | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Could not replace the previous FinAlly container.' }
    }

    $DockerArgs = @('run', '--detach', '--name', 'finally', '--publish', '127.0.0.1:8000:8000', '--mount', 'source=finally-data,target=/app/db')
    if (Test-Path (Join-Path $RootDir '.env')) {
        $DockerArgs += @('--env-file', (Join-Path $RootDir '.env'))
    }
    $DockerArgs += 'finally'
    & docker @DockerArgs
    if ($LASTEXITCODE -ne 0) { throw "Docker run failed with exit code $LASTEXITCODE" }
}
finally {
    Pop-Location
}

Write-Output 'FinAlly is running at http://127.0.0.1:8000'
Write-Output 'The finally-data Docker volume keeps your portfolio between launches.'
if ($env:OPEN_BROWSER -eq '1') { Start-Process 'http://127.0.0.1:8000' }
