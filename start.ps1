# JARVIS Worker OS — one-command start (Windows / PowerShell)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Stopping existing processes on :8000 and :5173..."
# Kill the backend by command line first — this catches uvicorn's reload SUPERVISOR,
# not just the worker holding the port. Otherwise the supervisor respawns a worker
# with stale code and wins the port race, so new code never loads.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like '*main.py*' } |
  ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop } catch {} }

foreach ($port in 8000, 5173) {
  Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique |
    ForEach-Object {
      $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$_" -ErrorAction SilentlyContinue
      if ($proc -and $proc.ParentProcessId) { try { Stop-Process -Id $proc.ParentProcessId -Force -ErrorAction SilentlyContinue } catch {} }
      try { Stop-Process -Id $_ -Force -ErrorAction Stop } catch {}
    }
}
Start-Sleep -Seconds 1

Write-Host "Starting backend (DB + scheduler + API + WS)..."
$backend = Start-Process -FilePath "python" -ArgumentList "main.py" `
  -WorkingDirectory "$root\backend" -PassThru
Start-Sleep -Seconds 2

Write-Host "Starting frontend..."
$frontend = Start-Process -FilePath "npm" -ArgumentList "run", "dev" `
  -WorkingDirectory "$root\frontend" -PassThru

Write-Host ""
Write-Host "JARVIS Worker OS is running!"
Write-Host "   Dashboard -> http://localhost:5173  (pid $($frontend.Id))"
Write-Host "   API       -> http://localhost:8000  (pid $($backend.Id))"
Write-Host ""
Write-Host "Close this window or Ctrl+C, then stop the python/node processes to shut down."
