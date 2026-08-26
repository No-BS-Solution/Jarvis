/**
 * App background ("wallpaper") — presets + persistence.
 *
 * The whole UI reads `var(--wallpaper)` (see tokens.css / App.jsx). We override
 * that CSS variable at runtime and remember the choice in localStorage so it
 * survives reloads. Choices can be a gradient, a solid colour, or a custom image
 * (stored as a data URL).
 */

const KEY = 'jarvis.wallpaper';

export const WALLPAPERS = [
  { id: 'sand',    label: 'Sand',    css: 'linear-gradient(180deg, #aeb9c4 0%, #c3bfb0 20%, #d7c6a4 42%, #cdb389 66%, #b9976c 100%)' },
  { id: 'midnight',label: 'Midnight',css: 'linear-gradient(180deg, #0b1020 0%, #10152b 50%, #05070f 100%)' },
  { id: 'reactor', label: 'Reactor', css: 'radial-gradient(120% 120% at 50% 0%, #0a2a3a 0%, #0a1524 45%, #05070f 100%)' },
  { id: 'aurora',  label: 'Aurora',  css: 'linear-gradient(160deg, #1a2a6c 0%, #2a5298 40%, #22d3ee 100%)' },
  { id: 'dusk',    label: 'Dusk',    css: 'linear-gradient(160deg, #2b1055 0%, #7597de 100%)' },
  { id: 'sunset',  label: 'Sunset',  css: 'linear-gradient(160deg, #ff7e5f 0%, #feb47b 55%, #b06ab3 100%)' },
  { id: 'forest',  label: 'Forest',  css: 'linear-gradient(160deg, #134e5e 0%, #71b280 100%)' },
  { id: 'slate',   label: 'Slate',   css: 'linear-gradient(180deg, #eef2f5 0%, #d7dee6 60%, #b9c2cc 100%)' },
  { id: 'graphite',label: 'Graphite',css: 'linear-gradient(180deg, #2c2c34 0%, #1a1a1f 100%)' },
];

export function applyWallpaper(css) {
  if (!css) return;
  document.documentElement.style.setProperty('--wallpaper', css);
}

/** Apply the saved wallpaper (called once on app load). */
export function loadSavedWallpaper() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) applyWallpaper(saved);
    return saved || null;
  } catch {
    return null;
  }
}

export function saveWallpaper(css) {
  try { localStorage.setItem(KEY, css); } catch { /* ignore quota */ }
  applyWallpaper(css);
}

export function getSavedWallpaper() {
  try { return localStorage.getItem(KEY); } catch { return null; }
}

/** Turn a chosen image File into a CSS value (data URL) for the background. */
export function imageToCss(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(`url("${reader.result}") center / cover no-repeat`);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
