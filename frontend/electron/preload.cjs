/**
 * JARVIS — Electron Preload (CommonJS)
 */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('jarvis', {
  platform: process.platform,
  // Bring the JARVIS window back to the foreground (used after the agent
  // leaves JARVIS to work in the browser / another app and then finishes).
  focusWindow: () => ipcRenderer.send('jarvis:focus'),
});
