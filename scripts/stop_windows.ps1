# Stop and remove the FinAlly container. The data volume is kept.
if (docker ps -aq --filter "name=^finally$") {
    docker rm -f finally | Out-Null
    Write-Host "FinAlly stopped. Data volume 'finally-data' kept."
} else {
    Write-Host "FinAlly is not running."
}
