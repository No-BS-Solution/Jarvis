/**
 * JARVIS — Electron Preload (CommonJS)
 */
const { contextBridge, ipcRenderer, clipboard } = require('electron');

contextBridge.exposeInMainWorld('jarvis', {
  platform: process.platform,
  // Clipboard read/write (reliable in Electron even in a frameless window).
  readClipboard: () => clipboard.readText(),
  writeClipboard: (text) => clipboard.writeText(String(text ?? '')),
  // Paste: main reads the clipboard and inserts it as typed text, so React
  // controlled inputs update. Called on Ctrl/Cmd+V from the renderer.
  paste: () => ipcRenderer.send('jarvis:paste'),
  // Bring the JARVIS window back to the foreground (used after the agent
  // leaves JARVIS to work in the browser / another app and then finishes).
  focusWindow: () => ipcRenderer.send('jarvis:focus'),
  // Native OS toast + bring-to-front — used when JARVIS needs the user (hit a
  // wall / finished a background task) while they're in another app.
  notify: (payload) => ipcRenderer.send('jarvis:notify', payload),
  // Step the window aside (minimize) while the agent drives the real desktop,
  // so the user watches the actual app instead of a mirror inside JARVIS.
  stepAside: () => ipcRenderer.send('jarvis:step-aside'),
  // Window controls (frameless window has no native title bar).
  minimize: () => ipcRenderer.send('jarvis:minimize'),
  toggleMaximize: () => ipcRenderer.send('jarvis:maximize'),
  closeWindow: () => ipcRenderer.send('jarvis:close'),
  // Bring up / focus the MAIN window (from the floating mini widget).
  showMain: () => ipcRenderer.send('jarvis:show-main'),
  // Floating mini widget controls.
  mini: {
    resize: (height) => ipcRenderer.send('mini:resize', height),
    hide: () => ipcRenderer.send('mini:hide'),
    toggle: () => ipcRenderer.send('mini:toggle'),
  },
});
