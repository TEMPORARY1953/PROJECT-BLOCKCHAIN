param([string]$Python = './.venv/Scripts/python.exe')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$commands = @(
    @('-m','pytest','tests','-q'),
    @('scripts/extension_study.py','calibrate'),
    @('scripts/extension_study.py','holdout'),
    @('scripts/make_extension_deliverables.py'),
    @('scripts/run_notebook.py','notebooks/extension.ipynb'),
    @('scripts/audit_extension.py')
)
foreach ($arguments in $commands) {
    & $Python -X utf8 @arguments
    if ($LASTEXITCODE -ne 0) { throw "V2 reproduction failed: $arguments" }
}
