<#
.SYNOPSIS
  Turnkey Windows PowerShell bootstrap for CONTENTY Factory Core.
#>
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

Write-Host "[1/4] Checking core binaries..."
foreach ($bin in @("python", "node", "ffmpeg", "ffprobe")) {
    if (-not (Get-Command $bin -ErrorAction SilentlyContinue)) {
        Write-Warning "Missing binary on PATH: $bin"
    } else {
        Write-Host "  OK: $bin"
    }
}

$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "[2/4] Creating Python .venv..."
    python -m venv $VenvDir
} else {
    Write-Host "[2/4] Using existing .venv"
}

$ReqFile = Join-Path $RepoRoot "requirements.txt"
if (Test-Path $ReqFile) {
    Write-Host "[3/4] Installing Python requirements..."
    & $VenvPy -m pip install --upgrade pip --quiet
    & $VenvPy -m pip install -r $ReqFile --quiet
}

$PkgFile = Join-Path $RepoRoot "package.json"
if ((Test-Path $PkgFile) -and (Get-Command "npm" -ErrorAction SilentlyContinue)) {
    Write-Host "[3b/4] Installing Node packages..."
    Push-Location $RepoRoot
    try {
        npm install --no-audit --no-fund
    } finally {
        Pop-Location
    }
}

Write-Host "[4/4] Running CONTENTY doctor..."
if (Test-Path $VenvPy) {
    & $VenvPy (Join-Path $RepoRoot "scripts\doctor.py")
} else {
    python (Join-Path $RepoRoot "scripts\doctor.py")
}
exit $LASTEXITCODE
