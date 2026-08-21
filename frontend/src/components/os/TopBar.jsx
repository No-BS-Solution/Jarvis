import React from 'react';

/**
 * Minimal glass top bar: app title + status dot on the left, a menu button on
 * the right. (Traffic lights, app dock, and avatar removed per request.)
 */
export default function TopBar({ title = "Chief's Apprentice", onMenu }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 10, padding: '12px 18px',
      WebkitAppRegion: 'drag',
    }}>
      <span style={{ fontSize: 14, fontWeight: 700, color: 'var(--ink)' }}>{title}</span>
      <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'var(--ok)' }} />

      <span style={{ flex: 1 }} />

      <button onClick={onMenu} title="Notes & menu" style={{
        WebkitAppRegion: 'no-drag',
        width: 34, height: 28, borderRadius: 8, border: 'none', cursor: 'pointer',
        background: 'rgba(60,60,70,0.85)', color: '#fff', fontSize: 15,
      }}>⋯</button>
    </div>
  );
}
