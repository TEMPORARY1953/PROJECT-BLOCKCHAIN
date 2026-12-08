param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path -LiteralPath 'vendor/fractal-defi/.git')) {
    git clone https://github.com/Logarithm-Labs/fractal-defi.git vendor/fractal-defi
    if ($LASTEXITCODE -ne 0) { throw 'git clone failed' }
}
git -C vendor/fractal-defi checkout --quiet 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586
if ($LASTEXITCODE -ne 0) { throw 'upstream checkout failed' }
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    & $Python -c "import sys; assert sys.version_info[:2] == (3,12), 'Python 3.12 required'"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 required; pass -Python path/to/python.exe' }
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 required' }
}
& ./.venv/Scripts/python.exe -m pip install --disable-pip-version-check -r requirements.lock.txt
if ($LASTEXITCODE -ne 0) { throw 'dependency install failed' }
& ./.venv/Scripts/python.exe -m pip install --disable-pip-version-check --use-pep517 --no-deps -e ./vendor/fractal-defi
if ($LASTEXITCODE -ne 0) { throw 'fractal install failed' }
& ./.venv/Scripts/python.exe -m pip check
if ($LASTEXITCODE -ne 0) { throw 'pip check failed' }
