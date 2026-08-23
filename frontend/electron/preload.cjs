/**
 * JARVIS — Electron Preload (CommonJS)
 */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('jarvis', {
  platform: process.platform,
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
});
