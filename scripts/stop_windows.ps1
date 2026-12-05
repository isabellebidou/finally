$ErrorActionPreference = 'Stop'

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker is required to stop FinAlly.'
}

& docker container inspect finally *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Output 'FinAlly is not running.'
    exit 0
}

& docker stop --time 10 finally | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not stop the FinAlly container.' }
& docker rm finally | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not remove the stopped FinAlly container.' }
Write-Output 'FinAlly stopped. The finally-data volume was preserved.'
