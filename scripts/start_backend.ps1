param(
    [switch]$Reload
)
$Root = Split-Path -Parent $PSScriptRoot
Set-Location "$Root\backend"
$Py = "$Root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Error "Backend venv not found at $Py"
    exit 1
}
& "$Root\backend\.venv\Scripts\alembic.exe" upgrade head
if ($Reload) {
    & $Py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
} else {
    & $Py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
}
