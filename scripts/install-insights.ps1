$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (!(Test-Path "pyproject.toml") -or !(Test-Path "requirements-insights.txt")) {
  Write-Host "ERROR: run this script from the amazon-review-insight repo root"
  Write-Host "HINT: cd amazon-review-insight"
  exit 1
}

$VenvPython = Join-Path ".venv" "Scripts\python.exe"
if (!(Test-Path $VenvPython)) {
  Write-Host "ERROR: .venv not found"
  Write-Host "HINT: .\scripts\install.ps1"
  exit 1
}

& $VenvPython -m pip install -U pip
& $VenvPython -m pip install -r requirements-insights.txt

Write-Host ""
Write-Host "OK: insights dependencies installed"
