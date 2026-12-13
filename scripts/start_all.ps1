# Starts Hardhat local dev node, FastAPI backend, and Vite frontend in separate PowerShell windows.
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting Hardhat local node on http://127.0.0.1:8545 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\contracts'; npx hardhat node"

$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"
if (-Not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; & '$PythonExe' -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"

Write-Host "Starting Vite frontend on http://127.0.0.1:5173 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; npm run dev"

Write-Host "All services launched." -ForegroundColor Green
