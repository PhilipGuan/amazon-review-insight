$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (!(Test-Path "pyproject.toml") -or !(Test-Path "requirements.txt")) {
  Write-Host "ERROR: run this script from the amazon-review-insight repo root"
  Write-Host "HINT: cd amazon-review-insight"
  exit 1
}

$PyExe = $null
$PyPrefix = @()

if (Get-Command py -ErrorAction SilentlyContinue) {
  $PyExe = "py"
  $PyPrefix = @("-3")
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
  $PyExe = "python"
  $PyPrefix = @()
} elseif (Get-Command python3 -ErrorAction SilentlyContinue) {
  $PyExe = "python3"
  $PyPrefix = @()
}

if ($null -eq $PyExe) {
  Write-Host "ERROR: Python is required (>= 3.9)"
  exit 1
}

& $PyExe @($PyPrefix + @("-c", "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)"))
if ($LASTEXITCODE -ne 0) {
  & $PyExe @($PyPrefix + @("-c", "import sys; print(sys.version)"))
  Write-Host "ERROR: Python >= 3.9 is required"
  exit 1
}

& $PyExe @($PyPrefix + @("-m", "venv", ".venv"))

$VenvPython = Join-Path ".venv" "Scripts\python.exe"
& $VenvPython -m pip install -U pip
& $VenvPython -m pip install -r requirements.txt
& $VenvPython -m playwright install chromium

Write-Host ""
Write-Host "----- NEXT STEPS -----"
Write-Host ""
Write-Host ("NEXT_CD=cd " + $Root)
Write-Host ""
Write-Host 'NEXT_VERIFY=$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -c "import amazon_review_insight as a; print(a.__version__)"'
Write-Host ""
Write-Host 'NEXT_RUN=$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m amazon_review_insight run --url "<amazon_url>" --limit 100'
Write-Host ""
Write-Host "NEXT_INSTALL_INSIGHTS=.\scripts\install-insights.ps1"
Write-Host ""
Write-Host '$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m amazon_review_insight quick-insight-latest'
