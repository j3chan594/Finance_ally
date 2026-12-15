# Stop and remove the FinAlly container. The data volume is kept.
$ErrorActionPreference = 'Stop'
$Container = 'finally-app'

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host 'Docker is not installed; nothing to stop.'
    exit 0
}

$existing = docker ps -aq -f "name=^$Container$"
if ($existing) {
    docker rm -f $Container | Out-Null
    Write-Host "FinAlly stopped. Data volume 'finally-data' is preserved."
} else {
    Write-Host 'FinAlly is not running.'
}
