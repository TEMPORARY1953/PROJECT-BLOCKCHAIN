param([string]$Python = './.venv/Scripts/python.exe')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$commands = @(
    @('scripts/restore_data.py'),
    @('-m','pytest','tests','-q'),
    @('scripts/research.py','eda'),
    @('scripts/research.py','calibrate'),
    @('scripts/research.py','test'),
    @('scripts/make_deliverables.py','--release-only'),
    @('scripts/run_notebook.py'),
    @('scripts/audit_submission.py')
)
foreach ($arguments in $commands) {
    & $Python -X utf8 @arguments
    if ($LASTEXITCODE -ne 0) { throw "Reproduction failed: $arguments" }
}
