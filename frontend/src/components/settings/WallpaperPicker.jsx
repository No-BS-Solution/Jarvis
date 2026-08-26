import React, { useRef, useState } from 'react';
import { WALLPAPERS, saveWallpaper, getSavedWallpaper, imageToCss } from '../../design/wallpapers';

/**
 * Background picker for the app. Pick a preset gradient, a custom solid colour,
 * or upload an image. Applies instantly and persists (localStorage) so it sticks
 * across restarts. Lives in Settings.
 */
export default function WallpaperPicker() {
  const [current, setCurrent] = useState(() => getSavedWallpaper() || WALLPAPERS[0].css);
  const [color, setColor] = useState('#0a1524');
  const fileRef = useRef(null);

  const pick = (css) => { setCurrent(css); saveWallpaper(css); };

  const onImage = async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try { pick(await imageToCss(f)); } catch (err) { console.error(err); }
  };

  return (
    <div style={{
      padding: '14px 16px', background: 'var(--glass-strong)',
      border: '1px solid var(--glass-border)', borderRadius: 12,
    }}>
      <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--ink)' }}>Background</div>
      <div style={{ fontSize: 12, color: 'var(--ink-3)', marginBottom: 12 }}>
        Choose a preset, a solid colour, or upload an image. Applies instantly.
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(84px, 1fr))', gap: 10 }}>
        {WALLPAPERS.map((w) => {
          const active = current === w.css;
          return (
            <button key={w.id} onClick={() => pick(w.css)} title={w.label}
              style={{
                height: 54, borderRadius: 10, cursor: 'pointer', padding: 0,
                background: w.css, backgroundSize: 'cover',
                border: active ? '2px solid var(--os-accent)' : '1px solid var(--glass-border)',
                boxShadow: active ? '0 0 0 3px var(--os-accent-soft)' : 'none',
                position: 'relative', overflow: 'hidden',
              }}>
              <span style={{
                position: 'absolute', left: 0, right: 0, bottom: 0, fontSize: 10, fontWeight: 600,
                color: '#fff', textShadow: '0 1px 3px rgba(0,0,0,0.6)', padding: '2px 0',
                background: 'linear-gradient(0deg, rgba(0,0,0,0.35), transparent)',
              }}>{w.label}</span>
            </button>
          );
        })}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 14, flexWrap: 'wrap' }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: 'var(--ink-2)' }}>
          Solid colour
          <input type="color" value={color}
            onChange={(e) => { setColor(e.target.value); pick(e.target.value); }}
            style={{ width: 34, height: 30, border: 'none', background: 'none', cursor: 'pointer', padding: 0 }} />
        </label>

        <button onClick={() => fileRef.current?.click()}
          className="glass-hoverable"
          style={{
            height: 32, padding: '0 14px', borderRadius: 9, cursor: 'pointer',
            border: '1px solid var(--glass-border)', background: 'var(--glass)',
            color: 'var(--ink)', fontSize: 13, fontWeight: 600,
          }}>
          Upload image…
        </button>
        <input ref={fileRef} type="file" accept="image/*" onChange={onImage} style={{ display: 'none' }} />

        <button onClick={() => pick(WALLPAPERS[0].css)}
          style={{
            height: 32, padding: '0 12px', borderRadius: 9, cursor: 'pointer',
            border: '1px solid var(--glass-border)', background: 'transparent',
            color: 'var(--ink-3)', fontSize: 12,
          }}>
          Reset
        </button>
      </div>
    </div>
  );
}
