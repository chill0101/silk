# Run against local instances started with docker compose up --build -d --wait.
param([int]$PythonPort=8010,[int]$RustPort=8001)
$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $python = if ($IsWindows) { 'python/.venv/Scripts/python.exe' } else { 'python/.venv/bin/python' }
    $urls = @("http://127.0.0.1:$PythonPort","http://127.0.0.1:$RustPort")
    foreach ($test in 'native_ai','advanced_ai','ate_ai','linked_ai','appearance','pdf_layers','interop','http_review','regression') {
        & $python "conformance/$test.py" @urls
        if ($LASTEXITCODE) { throw "Failed $test" }
    }
} finally {
    Pop-Location
}
