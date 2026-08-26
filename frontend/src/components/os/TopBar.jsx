import React from 'react';
import { useAppStore } from '../../store/appStore';

/**
 * Draggable title bar for the frameless window. The whole strip is a drag region
 * (so you can move the window), except the interactive controls on the right
 * (marked no-drag): any children passed in (e.g. Capture meeting) plus the
 * minimize / maximize / close window buttons.
 */
export default function TopBar({ title = "JARVIS", children }) {
  const j = (typeof window !== 'undefined' && window.jarvis) || null;
  // While JARVIS is driving the real desktop, hide the window controls so a
  // stray vision-guided click can't hit its own ✕ and close the app mid-task.
  const agentControlling = useAppStore((s) => s.agentControlling);

  return (
    <div style={{
      position: 'fixed', top: 0, left: 0, right: 0, height: 40, zIndex: 1600,
      display: 'flex', alignItems: 'center', gap: 10, padding: '0 10px 0 16px',
      WebkitAppRegion: 'drag',
      background: 'rgba(255,255,255,0.55)', borderBottom: '1px solid var(--glass-border)',
      backdropFilter: 'blur(24px)', WebkitBackdropFilter: 'blur(24px)',
    }}>
      <span style={{ fontSize: 13, fontWeight: 800, letterSpacing: 0.3, color: 'var(--ink)' }}>{title}</span>
      <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'var(--ok)' }} />

      <span style={{ flex: 1 }} />

      <div style={{ display: 'flex', alignItems: 'center', gap: 10, WebkitAppRegion: 'no-drag' }}>
        {children}
        {!agentControlling && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginLeft: 4 }}>
          <WinBtn label="Minimize" onClick={() => j?.minimize?.()} hover="rgba(0,0,0,0.08)">
            <svg width="11" height="11" viewBox="0 0 12 12"><line x1="2" y1="6" x2="10" y2="6" stroke="currentColor" strokeWidth="1.4" /></svg>
          </WinBtn>
          <WinBtn label="Maximize" onClick={() => j?.toggleMaximize?.()} hover="rgba(0,0,0,0.08)">
            <svg width="11" height="11" viewBox="0 0 12 12"><rect x="2.3" y="2.3" width="7.4" height="7.4" fill="none" stroke="currentColor" strokeWidth="1.3" rx="1.3" /></svg>
          </WinBtn>
          <WinBtn label="Close" onClick={() => j?.closeWindow?.()} hover="#e5484d" hoverColor="#fff">
            <svg width="11" height="11" viewBox="0 0 12 12"><line x1="3" y1="3" x2="9" y2="9" stroke="currentColor" strokeWidth="1.4" /><line x1="9" y1="3" x2="3" y2="9" stroke="currentColor" strokeWidth="1.4" /></svg>
          </WinBtn>
        </div>
        )}
      </div>
    </div>
  );
}

function WinBtn({ children, onClick, label, hover, hoverColor = 'var(--ink)' }) {
  const [h, setH] = React.useState(false);
  return (
    <button
      onClick={onClick} title={label} aria-label={label}
      onMouseEnter={() => setH(true)} onMouseLeave={() => setH(false)}
      style={{
        width: 30, height: 26, borderRadius: 7, border: 'none', cursor: 'pointer',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: h ? hover : 'transparent', color: h ? hoverColor : 'var(--ink-2)',
        transition: 'background 120ms, color 120ms',
      }}
    >
      {children}
    </button>
  );
}
