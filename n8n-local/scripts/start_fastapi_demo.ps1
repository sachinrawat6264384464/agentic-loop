param(
    [int]$Port = 8001
)

$ErrorActionPreference = "Stop"
$DemoDir = Join-Path $PSScriptRoot "..\fastapi-demo"
$PythonExe = "d:\agentic loop\backend\.venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

Write-Host "Starting FastAPI n8n Demo on http://127.0.0.1:$Port ..."
Push-Location $DemoDir
try {
    & $PythonExe -m uvicorn app:app --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
