# Installing & updating JARVIS

The desktop app is packaged as a Windows installer (NSIS) with electron-builder.
The installer bundles the Electron app **and** the Python backend, but the
backend still runs on your machine's Python — so Python + its packages are a
one-time prerequisite.

## One-time prerequisites (per machine)
1. **Python 3** installed and on PATH (`python --version` works).
2. Backend Python packages:
   ```
   pip install -r backend\requirements.txt
   ```
   (Meeting capture also needs FFmpeg-free audio libs already listed there; the
   first meeting transcription downloads the Whisper model.)
3. Your `.env` (API keys, email) — it's bundled into the installer from the repo
   root, so a build made on your machine already contains it.

## Build the installer
Double-click **`build-installer.bat`** (repo root). Output:
**`C:\JarvisBuild\JARVIS Setup <version>.exe`**

(We build into `C:\JarvisBuild` instead of `frontend\release` because that
in-project folder gets locked by OneDrive/Defender on this PC and packaging
fails with `EPERM`. `npm run dist` alone uses `release` and may hit that error —
prefer the .bat, or add `-c.directories.output=C:/JarvisBuild`.)

## Install
Run `JARVIS Setup <version>.exe`. It's a normal installer (choose folder, Start-menu
shortcut, desktop icon).

## Update after we change something
1. Bump `"version"` in `frontend\package.json` (e.g. `1.1.0` -> `1.1.1`).
2. Run `build-installer.bat` again.
3. Run the new `JARVIS Setup <version>.exe` — it upgrades the existing install
   in place (same app id `com.jarvis.apprentice`).

Your data (chats, notes, tasks, learned skills, jarvis.db) lives in your user
profile, not the install folder, so updating never wipes it. For moving to a new
PC, use **Settings -> Backup** (local .zip or Supabase).

## Notes / limits
- This is not auto-update — you rebuild and run the new installer. That's the
  simplest reliable path for a personal app with a Python backend.
- The bundled `.env` contains secrets; only share the installer with yourself.
- If the app opens but nothing responds, the backend didn't start — check Python
  is on PATH and `pip install -r backend\requirements.txt` was run.
