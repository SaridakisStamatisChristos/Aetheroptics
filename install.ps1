param([switch]$Offline,[string]$Wheelhouse="wheelhouse")
$ErrorActionPreference="Stop"
Push-Location $PSScriptRoot
try {
    python -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12)), 'Python 3.11 or 3.12 required'"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $pipArgs=@()
    if ($Offline) { $pipArgs+=@("--no-index","--find-links",$Wheelhouse,"--no-build-isolation") }
    & .\.venv\Scripts\python.exe -m pip install @pipArgs '.[gui]'
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & .\.venv\Scripts\python.exe -m aetheroptics doctor --json
    exit $LASTEXITCODE
} finally { Pop-Location }
