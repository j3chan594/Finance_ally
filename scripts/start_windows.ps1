# Build (if needed) and start the FinAlly container. Safe to run repeatedly.
param(
    [switch]$Build,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$Image = 'finally'
$Container = 'finally-app'
$Volume = 'finally-data'
$Port = 8000
$Url = "http://localhost:$Port"

Set-Location (Join-Path $PSScriptRoot '..')

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error 'Docker is required. Install Docker Desktop and try again.'
    exit 1
}

if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    Write-Host 'Created .env from .env.example. Add your OPENROUTER_API_KEY to .env and rerun.'
    exit 1
}

docker image inspect $Image *> $null
$imageExists = ($LASTEXITCODE -eq 0)
if ($Build -or -not $imageExists) {
    docker build -t $Image .
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$running = docker ps -q -f "name=^$Container$"
$existing = docker ps -aq -f "name=^$Container$"
if ($running) {
    Write-Host 'FinAlly is already running.'
} elseif ($existing) {
    docker start $Container | Out-Null
} else {
    docker run -d --name $Container -p "${Port}:8000" -v "${Volume}:/app/db" --env-file .env $Image | Out-Null
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "FinAlly is running at $Url"

if (-not $NoBrowser) {
    Start-Process $Url
}
