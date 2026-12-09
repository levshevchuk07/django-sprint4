$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot 'venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    throw 'Create venv with Python 3.12 and install requirements.txt first. See README.md.'
}
& $projectPython blogicum/manage.py migrate
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $projectPython blogicum/manage.py prepare_static
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $projectPython blogicum/manage.py runserver 127.0.0.1:8000
