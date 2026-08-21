# =============================================================================
#  JARVIS — QUICK INSTALLER  (small)
# =============================================================================
#  For a machine that ALREADY has Python 3.11+ and Node.js 18+.
#  Installs project dependencies and scaffolds .env — nothing system-wide.
#  (For a bare machine that also needs Python/Node/ffmpeg, use full-installer.ps1.)
#
#  Run:  powershell -ExecutionPolicy Bypass -File .\install.ps1
# =============================================================================

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "`n=== JARVIS quick install ===`n" -ForegroundColor Cyan

function Have($c) { return [bool](Get-Command $c -ErrorAction SilentlyContinue) }

if (-not (Have python)) { Write-Host "Python not found. Install Python 3.11+ or run full-installer.ps1." -ForegroundColor Red; exit 1 }
if (-not (Have node))   { Write-Host "Node.js not found. Install Node 18+ or run full-installer.ps1." -ForegroundColor Red; exit 1 }

Write-Host "1/3  Installing Python dependencies..." -ForegroundColor Yellow
python -m pip install --disable-pip-version-check -q -r "$root\backend\requirements.txt"

Write-Host "2/3  Installing frontend dependencies..." -ForegroundColor Yellow
Push-Location "$root\frontend"
npm install --no-audit --no-fund --loglevel=error
Pop-Location

Write-Host "3/3  Checking .env..." -ForegroundColor Yellow
$envPath = Join-Path $root ".env"
if (-not (Test-Path $envPath)) {
  $key = Read-Host "   Anthropic API key (paste, or leave blank to add later)"
  "ANTHROPIC_API_KEY=$key" | Out-File -FilePath $envPath -Encoding utf8
  Write-Host "   Created .env" -ForegroundColor Green
} else {
  Write-Host "   .env already exists — leaving it." -ForegroundColor Green
}

Write-Host "`nDone. Start JARVIS by double-clicking START-JARVIS.bat" -ForegroundColor Green
Write-Host "(or:  cd backend; python main.py   and   cd frontend; npm run electron:dev)`n"
