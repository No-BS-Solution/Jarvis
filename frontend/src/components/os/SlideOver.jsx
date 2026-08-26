import React from 'react';

// Height of the frameless window's draggable top bar (see TopBar.jsx). Panels
// open BELOW it so the window's minimize/maximize/close stay visible and this
// panel's own ✕ never overlaps them.
const TOPBAR_H = 40;

/**
 * Full-width panel that slides in from the left. Used for Notes and Settings.
 * Sits under the window top bar. Click the dimmed area (or the ✕) to close.
 */
export default function SlideOver({ open, onClose, title, icon, children }) {
  if (!open) return null;
  return (
    <div style={{ position: 'fixed', top: TOPBAR_H, left: 0, right: 0, bottom: 0, zIndex: 1500, display: 'flex' }}>
      <div onClick={onClose} style={{ position: 'absolute', inset: 0, background: 'rgba(20,20,30,0.25)', animation: 'fadeIn var(--duration-ui) var(--ease-ui)' }} />
      <div style={{
        position: 'relative', width: '100%', height: '100%',
        background: 'rgba(255,255,255,0.82)', backdropFilter: 'blur(34px)', WebkitBackdropFilter: 'blur(34px)',
        borderTop: '1px solid var(--glass-border)',
        display: 'flex', flexDirection: 'column',
        animation: 'slideOverIn 280ms var(--ease-ui)',
      }}>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 10, padding: '16px 24px',
          borderBottom: '1px solid var(--glass-border)',
        }}>
          {icon}
          <span style={{ fontSize: 18, fontWeight: 800, color: 'var(--ink)' }}>{title}</span>
          <span style={{ flex: 1 }} />
          <button onClick={onClose} title="Close" className="glass-hoverable" style={{
            width: 32, height: 32, borderRadius: 10, border: '1px solid var(--glass-border)',
            background: 'var(--glass-strong)', color: 'var(--ink-2)', cursor: 'pointer', fontSize: 16,
          }}>✕</button>
        </div>
        <div style={{ flex: 1, overflowY: 'auto', padding: '20px 24px' }}>
          {children}
        </div>
      </div>
    </div>
  );
}
