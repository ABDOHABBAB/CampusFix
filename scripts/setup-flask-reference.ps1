param([string]$Python = "python", [switch]$Demo)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if ($Demo) { $env:CAMPUSFIX_DATABASE = "sqlite:///campusfix-demo.sqlite3" }
& $Python -c "import sys; assert sys.version_info >= (3, 12), 'Python 3.12 or newer is required'"
if ($LASTEXITCODE) { throw "A working Python 3.12+ interpreter is required." }
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    & $Python -m venv --without-pip .venv
    if ($LASTEXITCODE) { throw "Virtual environment creation failed." }
}
& .venv/Scripts/python.exe -c "import sys; assert sys.version_info >= (3, 12)"
if ($LASTEXITCODE) { throw "The existing .venv needs a working Python 3.12+ interpreter." }
& $Python -m pip --python .venv/Scripts/python.exe install -r requirements.txt
if ($LASTEXITCODE) { throw "Dependency installation failed." }
& .venv/Scripts/python.exe -m flask --app run init-db
if ($LASTEXITCODE) { throw "Database initialization failed." }
if ($Demo) {
    & .venv/Scripts/python.exe -m flask --app run seed-demo
    if ($LASTEXITCODE) { throw "Demo seeding failed." }
}
