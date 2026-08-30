# JARVIS — Work log (session ending 2026-08-30)

Quick handoff so you can pick up after a PC restart. **Nothing is committed yet** —
all changes are in the working tree. After reboot, just run `START-JARVIS.bat`.

## After you restart the PC
1. The stale/zombie processes that were blocking ports (a days-old Vite on 5173,
   an old Python backend on 8000) will be gone after reboot — good.
2. Launch normally: double-click **`START-JARVIS.bat`** (backend on :8000, then the
   desktop app). The floating bar appears bottom-right; the main window opens too.
3. If you want to verify the new stuff: open **Settings** (gear in the left menu).

## What we built this session

### 1. Floating bar (Flow-style, bottom-right) — `frontend/src/components/os/MiniWidget.jsx`
- Persistent, always-on-top. No prominent window buttons.
- Layout: dot · input · (hover: maximize + minimize) · **record** · **send**.
- **Enter** sends. **Minimize** tucks away the MAIN window (bar stays). **Maximize** opens/maximizes the main window.
- **Record a meeting** straight from the bar (mic button → red stop + timer → "Saved: <title> ✓").
- Fixed the black background + low contrast (transparent page in mini mode; solid white capsule, dark text).
- Electron mini window: `frontend/electron/main.cjs` (`createMiniWindow`), now `backgroundColor:'#00000000'` and honors `VITE_DEV_URL` env for dev.

### 2. Left icon menu — `frontend/src/components/os/IconRail.jsx`
- Removed **Open Terminal** and **Teach new skill**.
- Opens on **click** (hamburger → ✕ to close), not hover. Side buttons are frosted glass.

### 3. Meeting recording writes a real note — `backend/tools/meeting_recorder.py`
- Every capture now writes a Markdown note to the Notes folder (was DB-only, so Notes looked empty).
- Empty transcript writes a self-explanatory note (audio-capture troubleshooting) instead of blank.

### 4. Manual notes — `frontend/src/components/notes/NotesPanel.jsx`
- "＋ New note" + Edit → title + Markdown editor (uses existing `POST /api/notes`).

### 5. "Start day" — chat header button `☀️ Start day` (`ChatDock.jsx`)
- Runs the full "what do I have today" routine, THEN sets HRM to Work-from-home.
- HRM URL: `https://hrm.htec.rs/#/personal-worklog?personId=1297` (override via env `JARVIS_HRM_URL`).

### 6. Backup / Restore — Settings → "Backup & Restore" (`settings/BackupPanel.jsx`)
- **Local .zip** (chats, notes, tasks, `jarvis.db` = skills+memory, prefs, profile, `.env`, custom instructions). Download / Restore always works.
- **Supabase cloud sync** wired (`backend/backup_manager.py`, `api/backup.py`). Project URL + **publishable** key are now **hard-coded** (default in `backup_manager.py`), so Settings shows **Connected** out of the box. Bucket `jarvis-backups`, keeps a `latest.zip`.
  - ⚠️ **One-time setup required**: the publishable key respects Supabase RLS, so it can't create the bucket or upload until you run the SQL in **`SUPABASE-SETUP.md`** (Supabase → SQL Editor). After that, Settings → Backup → "Back up now" works. Verified via curl that the raw publishable key is RLS-blocked until the policy exists.

### 7. Fine-tune JARVIS — Settings → "Fine-tune JARVIS" (`settings/CustomInstructions.jsx`)
- Free-text rules appended to the system prompt at highest priority. Stored in `custom_instructions.txt`.

### 8. Skills editor — Settings → "Skills" (`settings/SkillsEditor.jsx`)
- Edit the actual built-in routines (agenda, start_day, email, auth_walls, organizing_files, reuse_before_opening, ui_automation, finish_return_stuck).
- Backend: `backend/skills_registry.py` (defaults) + `api/skills.py`. Overrides saved to `skill_overrides.json`; applied by find/replace in the prompt. Reset-to-default per skill.

## Installer (v1.1.0)
- Built: **`C:\JarvisBuild\JARVIS Setup 1.1.0.exe`** (electron-builder NSIS, ~80 MB).
- Rebuild anytime with **`build-installer.bat`** (repo root). Bump `version` in `frontend/package.json` first.
- Output goes to `C:\JarvisBuild` (the in-project `frontend/release` folder gets locked by OneDrive/Defender → `EPERM`).
- Prereq on any machine: Python 3 on PATH + `pip install -r backend/requirements.txt`. See `INSTALLER.md`.
- To update after changes: bump version → run `build-installer.bat` → run the new Setup .exe (upgrades in place; your data in the user profile is untouched).

## Still open / follow-ups
- **"Learn a new skill" (Shadow Mode)** is still weak: it records clicks/keys, synthesizes steps, saves a workflow, but there's no way to replay a learned skill by name. Added honest feedback for now; a real redesign is pending. (Rail button was removed this session, but backend `workflows/teaching.py` remains.)
- **Supabase**: needs your Project URL + service_role key pasted in Settings to actually push/pull.
- **Nothing committed** — if you want these in git history, ask and I'll commit.

## New/changed files (for reference)
- Frontend: `App.jsx`, `components/os/MiniWidget.jsx` (new), `os/IconRail.jsx`, `os/MeetingCapture.jsx`, `os/ChatDock.jsx`, `notes/NotesPanel.jsx`, `workflows/TeachingOverlay.jsx`, `settings/SettingsPanel.jsx`, `settings/CustomInstructions.jsx` (new), `settings/SkillsEditor.jsx` (new), `settings/BackupPanel.jsx` (new), `api.js`, `index.css`, `electron/main.cjs`, `electron/preload.cjs`.
- Backend: `brain/claude.py`, `tools/meeting_recorder.py`, `instructions.py` (new), `skills_registry.py` (new), `backup_manager.py` (new), `api/instructions.py` (new), `api/skills.py` (new), `api/backup.py` (new), `api/__init__.py`.
