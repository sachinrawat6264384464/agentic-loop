$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting FastAPI Backend (port 8000) and Next.js Frontend (port 3000)..." -ForegroundColor Cyan

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root'; .\scripts\start_backend.ps1"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root'; .\scripts\start_frontend.ps1"

Write-Host "Open http://127.0.0.1:3000 in your browser (API Docs: http://127.0.0.1:8000/docs)." -ForegroundColor Green
