<#
.SYNOPSIS
    Sequential builder and digest manifest generator for InterviewReady AI coding sandbox images.

.DESCRIPTION
    Builds the four hardened non-root Docker sandbox images (Python, Node.js JS/TS, Java, C++),
    validates that every base image is pinned by an immutable SHA256 digest and every target tag
    is explicitly versioned (never :latest), and records resulting Image IDs and RepoDigests into
    backend/sandbox/image-digests.json.
#>

param(
    [switch]$NoCache
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Split-Path -Parent $ScriptDir
$SandboxRoot = Join-Path $BackendDir "sandbox"
$ManifestPath = Join-Path $SandboxRoot "image-digests.json"

Write-Host "Checking Docker daemon availability..." -ForegroundColor Cyan
docker info --format "{{.ServerVersion}}" | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker daemon is not reachable. Start Docker Desktop before building sandbox images."
    exit 1
}

$Targets = @(
    @{
        language   = "python"
        tag        = "interviewready/sandbox-python:1.0.0"
        context    = (Join-Path $SandboxRoot "python")
        dockerfile = (Join-Path (Join-Path $SandboxRoot "python") "Dockerfile")
    },
    @{
        language   = "node"
        tag        = "interviewready/sandbox-node:1.0.0"
        context    = (Join-Path $SandboxRoot "node")
        dockerfile = (Join-Path (Join-Path $SandboxRoot "node") "Dockerfile")
    },
    @{
        language   = "java"
        tag        = "interviewready/sandbox-java:1.0.0"
        context    = (Join-Path $SandboxRoot "java")
        dockerfile = (Join-Path (Join-Path $SandboxRoot "java") "Dockerfile")
    },
    @{
        language   = "cpp"
        tag        = "interviewready/sandbox-cpp:1.0.0"
        context    = (Join-Path $SandboxRoot "cpp")
        dockerfile = (Join-Path (Join-Path $SandboxRoot "cpp") "Dockerfile")
    }
)

$ManifestEntries = [ordered]@{}
$Failures = @()

foreach ($Target in $Targets) {
    $Lang = $Target.language
    $Tag = $Target.tag
    $Dockerfile = $Target.dockerfile
    $ContextDir = $Target.context

    Write-Host ""
    Write-Host "=== Processing sandbox image: $Lang ($Tag) ===" -ForegroundColor Yellow

    if ($Tag -notmatch ":[A-Za-z0-9_.-]+$" -or $Tag.ToLower().EndsWith(":latest")) {
        $Msg = "Refusing build for '$Tag': target tag must be explicitly versioned and must not use :latest."
        Write-Host "ERROR: $Msg" -ForegroundColor Red
        $Failures += @{ language = $Lang; tag = $Tag; error = $Msg }
        continue
    }

    if (-not (Test-Path $Dockerfile)) {
        $Msg = "Dockerfile not found at '$Dockerfile'."
        Write-Host "ERROR: $Msg" -ForegroundColor Red
        $Failures += @{ language = $Lang; tag = $Tag; error = $Msg }
        continue
    }

    # Verify Dockerfile FROM instruction uses an immutable @sha256 digest
    $FromLine = Get-Content $Dockerfile | Where-Object { $_ -match "^\s*FROM\s+" } | Select-Object -First 1
    if (-not $FromLine -or $FromLine -notmatch "^FROM\s+([^\s]+@sha256:[a-f0-9]{64})") {
        $Msg = "Dockerfile '$Dockerfile' must pin its base image using an immutable @sha256:<64-hex> digest."
        Write-Host "ERROR: $Msg" -ForegroundColor Red
        $Failures += @{ language = $Lang; tag = $Tag; error = $Msg }
        continue
    }

    $BaseRef = $Matches[1]
    if ($BaseRef.ToLower() -match ":latest@") {
        $Msg = "Base image '$BaseRef' in '$Dockerfile' must not use ':latest'."
        Write-Host "ERROR: $Msg" -ForegroundColor Red
        $Failures += @{ language = $Lang; tag = $Tag; error = $Msg }
        continue
    }

    $BaseDigest = ($BaseRef -split "@", 2)[1]
    Write-Host "Verified immutable base reference: $BaseRef" -ForegroundColor Green

    $BuildArgs = @("build", "-f", $Dockerfile, "-t", $Tag)
    if ($NoCache) {
        $BuildArgs += "--no-cache"
    }
    $BuildArgs += $ContextDir

    & docker @BuildArgs
    if ($LASTEXITCODE -ne 0) {
        $Msg = "Docker build failed for '$Tag' with exit code $LASTEXITCODE."
        Write-Host "ERROR: $Msg" -ForegroundColor Red
        $Failures += @{ language = $Lang; tag = $Tag; error = $Msg }
        continue
    }

    $InspectRaw = docker inspect $Tag
    if ($LASTEXITCODE -ne 0 -or -not $InspectRaw) {
        $Msg = "docker inspect failed for built image '$Tag'."
        Write-Host "ERROR: $Msg" -ForegroundColor Red
        $Failures += @{ language = $Lang; tag = $Tag; error = $Msg }
        continue
    }

    $InspectObj = ($InspectRaw | ConvertFrom-Json)[0]
    $UserVal = if ($InspectObj.Config.User) { $InspectObj.Config.User } else { "" }
    if (-not $UserVal -or $UserVal -eq "0" -or $UserVal -eq "0:0" -or $UserVal -eq "root") {
        $Msg = "Built image '$Tag' does not configure a non-root default user (found User='$UserVal')."
        Write-Host "ERROR: $Msg" -ForegroundColor Red
        $Failures += @{ language = $Lang; tag = $Tag; error = $Msg }
        continue
    }

    $RepoDigests = @()
    if ($InspectObj.RepoDigests) {
        $RepoDigests = @($InspectObj.RepoDigests)
    }

    $ManifestEntries[$Lang] = [ordered]@{
        tag               = $Tag
        base_image_ref    = $BaseRef
        base_image_digest = $BaseDigest
        image_id          = $InspectObj.Id
        repo_tags         = @($InspectObj.RepoTags)
        repo_digests      = $RepoDigests
        os                = $InspectObj.Os
        architecture      = $InspectObj.Architecture
        size_bytes        = $InspectObj.Size
        default_user      = $UserVal
    }

    Write-Host "Built & verified '$Tag' -> ImageID=$($InspectObj.Id), User=$UserVal, SizeBytes=$($InspectObj.Size)" -ForegroundColor Green
}

if ($Failures.Count -gt 0) {
    Write-Host ""
    Write-Host "=== Build Summary: FAILED ($($Failures.Count) failure(s)) ===" -ForegroundColor Red
    foreach ($F in $Failures) {
        Write-Host " - [$($F.language)] $($F.tag): $($F.error)" -ForegroundColor Red
    }
    exit 1
}

$ManifestDocument = [ordered]@{
    schema_version = 1
    generated_at   = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    images         = $ManifestEntries
}

$ManifestJson = $ManifestDocument | ConvertTo-Json -Depth 6
[System.IO.File]::WriteAllText($ManifestPath, $ManifestJson + "`n", (New-Object System.Text.UTF8Encoding($false)))

Write-Host ""
Write-Host "All 4 sandbox images built successfully. Digest manifest written to: $ManifestPath" -ForegroundColor Green
exit 0
