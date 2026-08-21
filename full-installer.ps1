# =============================================================================
#  JARVIS — FULL INSTALLER  (Windows, fresh-machine setup)
# =============================================================================
#  Installs EVERYTHING needed to run JARVIS on a clean Windows PC:
#    - Python 3, Node.js, ffmpeg (via winget if missing)
#    - All backend Python dependencies (backend/requirements.txt)
#    - Playwright Chromium (for web automation)
#    - All frontend npm dependencies
#    - Scaffolds .env (asks for your Anthropic API key)
#    - Optionally builds the desktop installer (.exe)
#
#  Run from an elevated PowerShell:
#     Set-ExecutionPolicy -Scope Process Bypass -Force
#     .\full-installer.ps1
#
#  KEEP THIS FILE UPDATED as new dependencies are added.  Current deps:
#    Python:  see backend/requirements.txt (fastapi, uvicorn, anthropic,
#             faster-whisper, sounddevice, sqlmodel, apscheduler, pynput,
#             cryptography, sse-starlette, pywinauto, playwright, mss, pillow,
#             pyautogui, python-telegram-bot, google-api-python-client, …)
#    Node:    see frontend/package.json (react, zustand, react-markdown,
#             electron, electron-builder, vite, cross-env, …)
#    System:  Python 3.11+, Node.js 18+, ffmpeg (+ffprobe), Playwright Chromium
# =============================================================================

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "`n=== JARVIS full installer ===`n" -ForegroundColor Cyan

function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Winget($id) {
  if (Have winget) {
    Write-Host "Installing $id via winget..." -ForegroundColor Yellow
    winget install --id $id -e --accept-source-agreements --accept-package-agreements
  } else {
    Write-Host "winget not available — please install $id manually." -ForegroundColor Red
  }
}

# ── 1. Python ────────────────────────────────────────────────
if (-not (Have python)) { Winget "Python.Python.3.12" }
if (-not (Have python)) { throw "Python still not found — install it and re-run." }
Write-Host ("Python: " + (python --version)) -ForegroundColor Green

# ── 2. Node.js ───────────────────────────────────────────────
if (-not (Have node)) { Winget "OpenJS.NodeJS.LTS" }
if (-not (Have node)) { throw "Node.js still not found — install it and re-run." }
Write-Host ("Node: " + (node --version)) -ForegroundColor Green

# ── 3. ffmpeg / ffprobe ──────────────────────────────────────
if (-not (Have ffmpeg)) { Winget "Gyan.FFmpeg" }
if (Have ffmpeg) { Write-Host "ffmpeg: OK" -ForegroundColor Green }
else { Write-Host "ffmpeg missing — meeting transcription needs it. Install Gyan.FFmpeg." -ForegroundColor Red }

# ── 4. Backend Python dependencies ───────────────────────────
Write-Host "`nInstalling backend Python dependencies..." -ForegroundColor Yellow
python -m pip install --upgrade pip
python -m pip install -r "$root\backend\requirements.txt"

# ── 5. Playwright browser ────────────────────────────────────
Write-Host "`nInstalling Playwright Chromium..." -ForegroundColor Yellow
python -m playwright install chromium

# ── 6. Frontend npm dependencies ─────────────────────────────
Write-Host "`nInstalling frontend dependencies..." -ForegroundColor Yellow
Push-Location "$root\frontend"
npm install
Pop-Location

# ── 7. .env scaffold ─────────────────────────────────────────
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
  Write-Host "`nCreating .env ..." -ForegroundColor Yellow
  $key = Read-Host "Paste your ANTHROPIC_API_KEY (or leave blank to add later)"
  "ANTHROPIC_API_KEY=$key`nJARVIS_USERNAME=User`n" | Out-File -FilePath $envFile -Encoding utf8
  Write-Host "Wrote .env (JARVIS_VAULT_KEY will be generated on first run)." -ForegroundColor Green
} else {
  Write-Host ".env already exists — leaving it." -ForegroundColor Green
}

# ── 8. Optional: build the desktop installer ─────────────────
$build = Read-Host "`nBuild the desktop app installer (.exe)? [y/N]"
if ($build -eq "y") {
  Push-Location "$root\frontend"
  npm run dist
  Pop-Location
  Write-Host "Installer: $root\frontend\release\" -ForegroundColor Green
}

Write-Host "`n=== Done. ===" -ForegroundColor Cyan
Write-Host "Run in dev:   backend -> 'python backend\main.py'   frontend -> 'cd frontend; npm run dev'  (http://localhost:5173)"
Write-Host "Or standalone: cd frontend; npm run app"
