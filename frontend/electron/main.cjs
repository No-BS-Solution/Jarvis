/**
 * JARVIS — Electron Desktop Wrapper (CommonJS)
 *
 * Wraps the Vite React app in a native desktop window and launches the Python
 * backend when packaged. CommonJS (.cjs) so `require` works under "type":"module".
 */

const { app, BrowserWindow, globalShortcut, ipcMain, Notification, Menu, clipboard } = require('electron');
const path = require('path');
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
const VITE_URL = 'http://localhost:5173';

let mainWindow;
let backendProc = null;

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
    try { backendProc.kill(); } catch (e) { /* noop */ }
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

  mainWindow.on('closed', () => { mainWindow = null; });
}

function bringToFront() {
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
// Minimizing gets the window out of the way (and off whatever it's controlling)
// so the user watches the actual app; bringToFront() pops it back when done.
ipcMain.on('jarvis:step-aside', () => {
  if (!mainWindow) return;
  try { mainWindow.minimize(); } catch (e) { /* noop */ }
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

app.whenReady().then(() => {
  startBackend();
  setTimeout(createWindow, isDev ? 0 : 2500);

  globalShortcut.register('CommandOrControl+Shift+J', () => {
    if (mainWindow) {
      if (mainWindow.isVisible()) mainWindow.hide();
      else { mainWindow.show(); mainWindow.focus(); }
    }
  });

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('will-quit', stopBackend);
app.on('before-quit', stopBackend);
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
app.on('will-quit', () => { globalShortcut.unregisterAll(); });
