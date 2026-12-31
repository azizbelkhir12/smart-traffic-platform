
param(
    [string]$AssetsZip = "",
    [switch]$Start
)

$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

function Step($message) {
    Write-Host "`n$message" -ForegroundColor Cyan
}

function Check-Exit($message) {
    if ($LASTEXITCODE -ne 0) {
        throw $message
    }
}

Write-Host "===================================="
Write-Host " SMART TRAFFIC PLATFORM - SETUP"
Write-Host "===================================="

# 1. Check Docker

Step "[1/7] Checking Docker"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Install Docker Desktop first."
}

docker info --format '{{.ServerVersion}}'
Check-Exit "Docker Desktop is not running."

docker compose version
Check-Exit "Docker Compose is unavailable."

# 2. Locate and verify runtime archive

Step "[2/7] Checking runtime assets"

if (-not $AssetsZip) {
    $AssetsZip = Join-Path `
        (Split-Path $PSScriptRoot -Parent) `
        "runtime-assets.zip"
}

if (-not (Test-Path $AssetsZip -PathType Leaf)) {
    throw "Runtime archive not found: $AssetsZip"
}

$AssetsZip = (Resolve-Path $AssetsZip).Path

$expectedHash = "B62C032520E1F9EA283C1D2E07254A8CCA9208459B47D0D80EF4F73D3CF29A1E"

$actualHash = (Get-FileHash `
    $AssetsZip -Algorithm SHA256).Hash

if ($actualHash -ne $expectedHash) {
    throw "Runtime archive checksum mismatch."
}

Write-Host "Archive checksum OK" -ForegroundColor Green

# 3. Extract assets

Step "[3/7] Extracting runtime assets"

$tempDir = Join-Path `
    ([System.IO.Path]::GetTempPath()) `
    ("smart-traffic-" + [guid]::NewGuid())

try {
    Expand-Archive `
        -Path $AssetsZip `
        -DestinationPath $tempDir

    $assetsRoot = Join-Path $tempDir "runtime-assets"

    if (-not (Test-Path "$assetsRoot\AI")) {
        $assetsRoot = $tempDir
    }

    $required = @(
        "AI\traffic_yolo11n.pt",
        "backend\simulation\scenarios\tunis\osm.net.xml",
        "backend\simulation\scenarios\greater_tunis\osm.net.xml",
        "backend\simulation\scenarios\greater_tunis_normal\osm.sumocfg",
        "backend\simulation\scenarios\greater_tunis_normal\osm.rou.xml",
        "backend\simulation\cameras\cameras.json"
    )

    foreach ($file in $required) {
        if (-not (Test-Path "$assetsRoot\$file" -PathType Leaf)) {
            throw "Missing runtime asset: $file"
        }
    }

    Copy-Item "$assetsRoot\AI" `
        $PSScriptRoot -Recurse -Force

    Copy-Item "$assetsRoot\backend" `
        $PSScriptRoot -Recurse -Force

    Write-Host "Runtime assets installed." `
        -ForegroundColor Green
}
finally {
    Remove-Item $tempDir -Recurse -Force
}

# 4. Configure environment

Step "[4/7] Configuring environment"

if (-not (Test-Path ".env")) {

    $password = [guid]::NewGuid().ToString("N")

    @"
DB_USER=postgres
DB_PASSWORD=$password
DB_NAME=smart_traffic_db
DB_PORT=5432
"@ | Set-Content ".env" -Encoding ASCII

    Write-Host "Environment file created."
}
else {
    Write-Host "Existing .env preserved."
}

# 5. Initialize native SUMO volume

Step "[5/7] Initializing SUMO scenarios volume"

$volumeName = "smart_traffic_scenarios"

$volumes = docker volume ls --format '{{.Name}}'
Check-Exit "Unable to list Docker volumes."

if ($volumes -contains $volumeName) {

    Write-Host "Existing scenarios volume preserved." `
        -ForegroundColor Yellow

    Write-Host "No scenarios overwritten."
}
else {

    docker volume create $volumeName
    Check-Exit "Volume creation failed."

    $scenarioPath = (
        Resolve-Path "backend\simulation\scenarios"
    ).Path

    docker run --rm `
        --mount "type=bind,source=$scenarioPath,target=/source,readonly" `
        --mount "type=volume,source=$volumeName,target=/destination" `
        alpine:latest `
        sh -c "cp -a /source/. /destination/"

    Check-Exit "Scenario volume initialization failed."

    Write-Host "SUMO volume initialized." `
        -ForegroundColor Green
}

# Validate network inside volume

$networkHash = docker run --rm `
    --mount "type=volume,source=$volumeName,target=/scenarios,readonly" `
    alpine:latest `
    sha256sum /scenarios/greater_tunis/osm.net.xml

Check-Exit "SUMO network verification failed."

$expectedNetworkHash = "6371E7FC6450F76F29FD7DD300AA64C6AE96EFDE7B288CD15AC173373E2EBE9D"

if (($networkHash -split '\s+')[0] -ne $expectedNetworkHash) {
    throw "Existing SUMO volume contains an incompatible network."
}

# 6. Validate Docker Compose

Step "[6/7] Validating Docker Compose"

docker compose config --quiet
Check-Exit "Invalid Docker Compose configuration."

# 7. Start application if requested

Step "[7/7] Installation complete"

if ($Start) {

    docker compose up --build -d
    Check-Exit "Container startup failed."

    docker compose ps

    Write-Host "`nFrontend: http://localhost:5173"
    Write-Host "Backend:  http://localhost:8000"
    Write-Host "Allow SUMO time to initialize."
}
else {

    Write-Host "Runtime environment is ready."
    Write-Host "To start the platform:"
    Write-Host "docker compose up --build -d"
}

Write-Host "`nSETUP COMPLETED" -ForegroundColor Green
