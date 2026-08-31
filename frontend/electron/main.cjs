/**
 * JARVIS — Electron Desktop Wrapper (CommonJS)
 *
 * Wraps the Vite React app in a native desktop window and launches the Python
 * backend when packaged. CommonJS (.cjs) so `require` works under "type":"module".
 */

const { app, BrowserWindow, globalShortcut, ipcMain, Notification, Menu, Tray, clipboard, screen } = require('electron');
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');

// A frameless window with no application menu loses the default clipboard
// keyboard accelerators (Ctrl/Cmd + C/V/X/A). Registering an Edit menu brings
// them back (the bar stays hidden on a frameless window — only the shortcuts
// register). viewMenu keeps reload/devtools handy in dev.
function installAppMenu() {
  // Register clipboard accelerators EXCEPT paste — paste (Ctrl/Cmd+V) is left to
  // the renderer so it can update React controlled inputs (a menu paste role
  // doesn't). viewMenu keeps reload/devtools handy in dev.
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    {
      label: 'Edit',
      submenu: [
        { role: 'undo' }, { role: 'redo' }, { type: 'separator' },
        { role: 'cut' }, { role: 'copy' }, { role: 'selectAll' },
      ],
    },
    { role: 'viewMenu' },
  ]));
}

// Paste by inserting the clipboard text as if typed — fires the input events a
// React controlled input needs (webContents.paste() does not update React state).
function pasteInto(webContents) {
  try {
    const text = clipboard.readText();
    console.log(`[jarvis] paste requested, ${text ? text.length : 0} chars`);
    if (text) webContents.insertText(text);
  } catch (e) {
    console.error('[jarvis] paste failed', e);
  }
}

// Right-click cut/copy/paste/select-all in editable fields (Electron has none by default).
function installContextMenu(win) {
  win.webContents.on('context-menu', (_e, params) => {
    const { editFlags, isEditable, selectionText } = params;
    if (!isEditable && !selectionText) return;
    const items = [
      { role: 'cut', enabled: !!editFlags.canCut },
      { role: 'copy', enabled: !!editFlags.canCopy },
      // insertText types the clipboard in as if from the keyboard, so React
      // controlled inputs update (unlike the paste role / webContents.paste()).
      { label: 'Paste', enabled: isEditable, click: () => pasteInto(win.webContents) },
      { type: 'separator' },
      { role: 'selectAll' },
    ];
    Menu.buildFromTemplate(items).popup({ window: win });
  });
}

const isDev = !app.isPackaged && process.env.NODE_ENV !== 'production';
const VITE_URL = process.env.VITE_DEV_URL || 'http://localhost:5173';

let mainWindow;
let backendProc = null;
let tray = null;
let isQuitting = false;

function startBackend() {
  if (isDev) return; // in dev the user runs the backend separately
  const backendDir = app.isPackaged
    ? path.join(process.resourcesPath, 'backend')
    : path.join(__dirname, '..', '..', 'backend');
  const py = process.platform === 'win32' ? 'python' : 'python3';
  try {
    const dbPath = path.join(app.getPath('userData'), 'jarvis.db');
    const env = { ...process.env, JARVIS_DB_PATH: dbPath };
    backendProc = spawn(py, ['main.py'], { cwd: backendDir, stdio: 'ignore', windowsHide: true, env });
    backendProc.on('error', (e) => console.error('backend spawn error', e));
  } catch (e) {
    console.error('could not start backend', e);
  }
}

function stopBackend() {
  if (backendProc) {
    try {
      // On Windows python may spawn children; kill the whole tree so no stray
      // process lingers and blocks the next installer from closing JARVIS.
      if (process.platform === 'win32' && backendProc.pid) {
        spawn('taskkill', ['/pid', String(backendProc.pid), '/T', '/F'], { windowsHide: true });
      } else {
        backendProc.kill();
      }
    } catch (e) { /* noop */ }
    backendProc = null;
  }
}

// Windows prefers a multi-size .ico for the window/taskbar icon; png elsewhere.
const ICON_PATH = path.join(
  __dirname, '..', 'build', process.platform === 'win32' ? 'icon.ico' : 'icon.png'
);

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 700,
    minHeight: 520,
    frame: false,
    icon: ICON_PATH,
    backgroundColor: '#b9976c',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.cjs'),
    },
  });

  if (isDev) {
    mainWindow.loadURL(VITE_URL);
  } else {
    mainWindow.loadFile(path.join(__dirname, '..', 'dist', 'index.html'));
  }

  installAppMenu();          // clipboard keyboard shortcuts
  installContextMenu(mainWindow);  // right-click cut/copy/paste

  // Belt-and-suspenders: some Windows builds ignore the constructor icon, so set
  // it again explicitly once the window exists.
  try { mainWindow.setIcon(ICON_PATH); } catch (e) { /* noop */ }

  // Closing the window (frameless X → jarvis:close) hides JARVIS to the tray
  // instead of quitting, so the backend and floating widget keep running. Use
  // the tray's "Quit JARVIS" (or Cmd/Ctrl+Shift+J) to fully exit.
  mainWindow.on('close', (e) => {
    if (!isQuitting) { e.preventDefault(); mainWindow.hide(); }
  });
  mainWindow.on('closed', () => { mainWindow = null; });
}

// ── Floating mini widget (Flow-style always-on-top quick bar) ──────────────
let miniWindow = null;
let miniHiddenForControl = false; // we hid the bar while the agent drove the desktop
const MINI_W = 360;
const MINI_MARGIN = 16;

function miniAnchor(height) {
  // Default: bottom-right of the primary display's work area. If the user has
  // dragged the bar before, honour their saved spot instead (kept on-screen).
  const wa = screen.getPrimaryDisplay().workArea;
  const saved = loadMiniPos();
  if (saved) {
    const x = Math.max(wa.x, Math.min(saved.x, wa.x + wa.width - MINI_W));
    const bottom = Math.max(wa.y + height, Math.min(saved.bottom, wa.y + wa.height));
    return { x, y: bottom - height };
  }
  return {
    x: wa.x + wa.width - MINI_W - MINI_MARGIN,
    y: wa.y + wa.height - height - MINI_MARGIN,
  };
}

// Remember where the user parked the floating bar (its left edge + bottom edge,
// since the capsule sits at the bottom and grows upward) across restarts.
function miniPosFile() {
  try { return path.join(app.getPath('userData'), 'mini-pos.json'); } catch (e) { return null; }
}
function loadMiniPos() {
  try {
    const f = miniPosFile();
    if (f && fs.existsSync(f)) {
      const p = JSON.parse(fs.readFileSync(f, 'utf-8'));
      if (typeof p.x === 'number' && typeof p.bottom === 'number') return p;
    }
  } catch (e) { /* noop */ }
  return null;
}
function saveMiniPos() {
  if (!miniWindow) return;
  try {
    const b = miniWindow.getBounds();
    const f = miniPosFile();
    if (f) fs.writeFileSync(f, JSON.stringify({ x: b.x, bottom: b.y + b.height }));
  } catch (e) { /* noop */ }
}

function loadApp(win, query) {
  const q = query ? `?${query}` : '';
  if (isDev) win.loadURL(VITE_URL + q);
  else win.loadFile(path.join(__dirname, '..', 'dist', 'index.html'), query ? { search: query } : undefined);
}

function createMiniWindow() {
  if (miniWindow) { miniWindow.show(); return; }
  const height = 64;
  const pos = miniAnchor(height);
  miniWindow = new BrowserWindow({
    width: MINI_W, height,
    x: pos.x, y: pos.y,
    frame: false, resizable: false, movable: true,
    alwaysOnTop: true, skipTaskbar: true, transparent: true, hasShadow: false,
    backgroundColor: '#00000000', // fully transparent — no black fill behind the capsule
    fullscreenable: false, maximizable: false, minimizable: false,
    webPreferences: {
      nodeIntegration: false, contextIsolation: true,
      preload: path.join(__dirname, 'preload.cjs'),
    },
  });
  miniWindow.setAlwaysOnTop(true, 'floating');
  miniWindow.setVisibleOnAllWorkspaces?.(true, { visibleOnFullScreen: true });
  loadApp(miniWindow, 'mini=1');
  // Persist the spot whenever the user drags the bar (debounced via 'moved').
  miniWindow.on('moved', saveMiniPos);
  miniWindow.on('closed', () => { miniWindow = null; });
}

function toggleMini() {
  if (miniWindow && miniWindow.isVisible()) miniWindow.hide();
  else createMiniWindow();
}

function bringToFront() {
  // If we hid the floating bar while the agent drove the desktop, bring it back.
  if (miniHiddenForControl && miniWindow) {
    try { miniWindow.show(); } catch (e) { /* noop */ }
    miniHiddenForControl = false;
  }
  if (!mainWindow) return;
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  // setAlwaysOnTop briefly forces it above the previously-focused app window.
  mainWindow.setAlwaysOnTop(true);
  mainWindow.focus();
  mainWindow.setAlwaysOnTop(false);
}

// Renderer asks to be brought back to the front (e.g. after the agent finished
// a task in the browser / another app). Reliably show + focus the window.
ipcMain.on('jarvis:focus', () => bringToFront());

// Renderer asks JARVIS to step aside while the agent drives the real desktop.
// Minimizing the main window AND hiding the floating bar gets BOTH of JARVIS's
// own windows off the screen — so they don't appear in the agent's screenshots
// and it never wastes actions trying to click/close its own chat. bringToFront()
// pops them back when the turn finishes. We only auto-restore the bar if WE hid
// it (not if the user had it hidden already).
ipcMain.on('jarvis:step-aside', () => {
  try { mainWindow?.minimize(); } catch (e) { /* noop */ }
  try {
    if (miniWindow && miniWindow.isVisible()) { miniWindow.hide(); miniHiddenForControl = true; }
  } catch (e) { /* noop */ }
});

// Window controls for the frameless window (title bar has none of its own).
ipcMain.on('jarvis:minimize', () => { try { mainWindow?.minimize(); } catch (e) { /* noop */ } });
ipcMain.on('jarvis:maximize', () => {
  if (!mainWindow) return;
  try { mainWindow.isMaximized() ? mainWindow.unmaximize() : mainWindow.maximize(); } catch (e) { /* noop */ }
});
ipcMain.on('jarvis:close', () => { try { mainWindow?.close(); } catch (e) { /* noop */ } });

// Renderer (Ctrl/Cmd+V) asks to paste into the focused editable element.
ipcMain.on('jarvis:paste', (e) => pasteInto(e.sender));

// ── Mini-widget IPC ──
// The widget grows/shrinks as it shows a popover (todo list) or a card. Keep its
// CURRENT position (the user can drag the capsule anywhere) and only change the
// height — anchored to the BOTTOM edge so the capsule stays put and the reply
// bubble grows upward. This is what lets the bar be moved out of the way without
// snapping back to the bottom-right corner on every resize.
ipcMain.on('mini:resize', (_e, height) => {
  if (!miniWindow) return;
  const h = Math.max(64, Math.min(560, Math.round(height) || 64));
  try {
    const b = miniWindow.getBounds();
    const bottom = b.y + b.height;           // keep the bottom edge fixed
    miniWindow.setBounds({ x: b.x, y: bottom - h, width: MINI_W, height: h });
  } catch (e) { /* noop */ }
});
ipcMain.on('mini:hide', () => { try { miniWindow?.hide(); } catch (e) { /* noop */ } });
ipcMain.on('mini:toggle', () => toggleMini());
// From the mini widget: open/show the main JARVIS window.
ipcMain.on('jarvis:show-main', () => bringToFront());

// Renderer asks to alert the user (e.g. JARVIS hit a wall and needs help while
// you're in another app/browser). Show a native OS toast AND bring the window to
// the front. Windows may block the focus-steal, but the toast always appears —
// clicking it opens JARVIS. This is why the DESKTOP app is needed: a browser tab
// can't do OS notifications or force itself in front of Brave/Chrome.
ipcMain.on('jarvis:notify', (_e, payload) => {
  const title = (payload && payload.title) || 'JARVIS';
  const body = (payload && payload.body) || '';
  try {
    if (Notification.isSupported()) {
      const n = new Notification({ title, body, silent: false });
      n.on('click', () => bringToFront());
      n.show();
    }
  } catch (e) { /* noop */ }
  bringToFront();
  // Flash the taskbar button if the OS refused to raise the window.
  try { if (mainWindow && !mainWindow.isFocused()) mainWindow.flashFrame(true); } catch (e) { /* noop */ }
});

// On Windows the taskbar groups a window by its AppUserModelID and shows that
// app's icon. Without this, a dev run is grouped under electron.exe and shows the
// default Electron icon. Setting it to our appId makes Windows use OUR icon.
if (process.platform === 'win32') {
  try { app.setAppUserModelId('com.jarvis.apprentice'); } catch (e) { /* noop */ }
}

// ── System tray ────────────────────────────────────────────────────────────
// A persistent tray icon so JARVIS can be reopened or fully quit even when all
// windows are hidden. Right-click for the menu; left-click reopens the app.
function createTray() {
  if (tray) return;
  try {
    tray = new Tray(ICON_PATH);
  } catch (e) {
    console.error('[jarvis] tray create failed', e);
    return;
  }
  tray.setToolTip('JARVIS');
  const menu = Menu.buildFromTemplate([
    { label: 'Open JARVIS', click: () => { if (!mainWindow) createWindow(); else bringToFront(); } },
    { label: 'Toggle floating widget', click: () => toggleMini() },
    { type: 'separator' },
    { label: 'Quit JARVIS', click: () => { isQuitting = true; app.quit(); } },
  ]);
  tray.setContextMenu(menu);
  // Left-click the tray icon → bring the main window forward.
  tray.on('click', () => { if (!mainWindow) createWindow(); else bringToFront(); });
}

// Only ever one JARVIS instance: a second launch focuses the running one rather
// than spawning another JARVIS.exe (stray copies are what block the installer).
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => { if (!mainWindow) createWindow(); else bringToFront(); });
}

app.whenReady().then(() => {
  if (!gotLock) return;
  startBackend();
  createTray();
  setTimeout(createWindow, isDev ? 0 : 2500);
  // Floating quick-actions widget (Flow-style). Give the app a moment to boot.
  setTimeout(createMiniWindow, isDev ? 400 : 3000);

  globalShortcut.register('CommandOrControl+Shift+J', () => {
    if (mainWindow) {
      if (mainWindow.isVisible()) mainWindow.hide();
      else { mainWindow.show(); mainWindow.focus(); }
    }
  });
  // Toggle the floating mini widget.
  globalShortcut.register('CommandOrControl+Shift+Space', () => toggleMini());

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('will-quit', stopBackend);
app.on('before-quit', stopBackend);
// With a tray icon, keep running in the background when every window is closed;
// only the tray's "Quit JARVIS" (isQuitting) actually exits.
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin' && (isQuitting || !tray)) app.quit();
});
app.on('before-quit', () => { isQuitting = true; });
app.on('will-quit', () => { globalShortcut.unregisterAll(); });
