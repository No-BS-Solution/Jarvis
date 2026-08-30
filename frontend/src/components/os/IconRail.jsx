import React, { useState } from 'react';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';
import { Bolt, Doc, Gear } from '../shared/Icons';
import MeetingCapture from './MeetingCapture';

/**
 * Left vertical icon rail as a SLIDE-IN drawer. Collapsed by default to a small
 * trigger; click the trigger to pin it open, or just hover the left edge to peek
 * it in. A gooey (metaball) layer of colored blobs merges liquid-style behind a
 * crisp layer of clickable icons. The meeting-capture (record) control lives
 * here too as a red icon.
 */
const ITEMS = [
  { key: 'brand', color: '#f5a623', ring: true, glyph: <Bolt size={18} />, title: 'Apprentice' },
  { key: 'meeting', color: '#e5484d', title: 'Capture meeting' },   // rendered specially (stateful)
  { key: 'chats', color: '#2f9bff', glyph: <History />, title: 'Chat history' },
  { key: 'tasks', color: '#1fa95b', glyph: <CheckSquare />, title: 'To-do list' },
  { key: 'notes', color: '#2f6bff', glyph: <Doc size={17} />, title: 'Notes' },
  { key: 'settings', color: '#a259ff', glyph: <Gear size={17} />, title: 'Settings' },
];

export default function IconRail() {
  const setNotesOpen = useAppStore((s) => s.setNotesOpen);
  const setSettingsOpen = useAppStore((s) => s.setSettingsOpen);
  const setChatHistoryOpen = useAppStore((s) => s.setChatHistoryOpen);
  const setTasksOpen = useAppStore((s) => s.setTasksOpen);
  const railOpen = useAppStore((s) => s.railOpen);
  const toggleRail = useAppStore((s) => s.toggleRail);
  const setRailOpen = useAppStore((s) => s.setRailOpen);

  const open = railOpen;   // opens ONLY on menu click (no hover peek)

  const onClick = async (key) => {
    if (key === 'notes') setNotesOpen(true);
    else if (key === 'chats') setChatHistoryOpen(true);
    else if (key === 'tasks') setTasksOpen(true);
    else if (key === 'settings') setSettingsOpen(true);
    setRailOpen(false);   // picking an item closes the menu
  };

  return (
    <>
      {/* trigger — click to open the menu; click again (X) to close. No hover. */}
      <button
        onClick={toggleRail}
        title={railOpen ? 'Hide menu' : 'Show menu'}
        className="glass-hoverable"
        style={{
          position: 'fixed', left: open ? 84 : 12, top: 56, zIndex: 60,
          width: 34, height: 34, borderRadius: 10, cursor: 'pointer',
          border: '1px solid var(--glass-border)', background: 'var(--glass-strong)',
          color: 'var(--ink)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(18px)',
          transition: 'left 280ms var(--ease-ui)',
        }}>
        {open ? <Close /> : <Menu />}
      </button>

      {/* the drawer itself */}
      <div
        style={{
          position: 'fixed', left: 0, top: 48, height: 'calc(100vh - 90px)', width: 72, zIndex: 55,
          transform: open ? 'translateX(0)' : 'translateX(-84px)',
          opacity: open ? 1 : 0,
          transition: 'transform 280ms var(--ease-ui), opacity 220ms var(--ease-ui)',
          pointerEvents: open ? 'auto' : 'none',
        }}>
        <div style={{
          position: 'relative', width: 72, height: '100%',
          background: 'var(--glass)', borderRight: '1px solid var(--glass-border)',
          borderTopRightRadius: 18, borderBottomRightRadius: 18,
          backdropFilter: 'blur(20px)', boxShadow: 'var(--glass-shadow)',
        }}>
          {/* Layer A — gooey blobs */}
          <div style={{
            position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column',
            alignItems: 'center', gap: 14, paddingTop: 20, filter: 'url(#goo)',
            pointerEvents: 'none',
          }}>
            {ITEMS.map((it, i) => (
              <span key={it.key} style={{
                width: 40, height: 40, borderRadius: '50%', background: it.color, opacity: 0.5,
                animation: `gooFloat ${2.6 + i * 0.25}s ease-in-out ${i * 0.15}s infinite`,
              }} />
            ))}
          </div>

          {/* Layer B — crisp clickable icons */}
          <div style={{
            position: 'relative', display: 'flex', flexDirection: 'column',
            alignItems: 'center', gap: 14, paddingTop: 20,
          }}>
            {ITEMS.map((it) => (
              it.key === 'meeting' ? (
                <MeetingCapture key={it.key} />
              ) : (
                <button key={it.key} onClick={() => onClick(it.key)} title={it.title}
                  className="glass-hoverable"
                  style={{
                    width: 40, height: 40, borderRadius: '50%', cursor: 'pointer', lineHeight: 0,
                    border: '1px solid var(--glass-border)',
                    background: 'var(--glass-strong)', color: it.color,
                    backdropFilter: 'blur(14px)', WebkitBackdropFilter: 'blur(14px)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    boxShadow: it.ring
                      ? '0 0 0 2px rgba(255,255,255,0.7), var(--glass-shadow)'
                      : 'var(--glass-shadow)',
                  }}>
                  {/* wrap glyph so the SVG vector is perfectly centered in the circle */}
                  <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', lineHeight: 0 }}>
                    {it.glyph}
                  </span>
                </button>
              )
            ))}
          </div>
        </div>
      </div>
    </>
  );
}

function Menu() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <line x1="4" y1="7" x2="20" y2="7" /><line x1="4" y1="12" x2="20" y2="12" /><line x1="4" y1="17" x2="20" y2="17" />
    </svg>
  );
}
function Close() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <line x1="6" y1="6" x2="18" y2="18" /><line x1="18" y1="6" x2="6" y2="18" />
    </svg>
  );
}
function CheckSquare() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 11l3 3L22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
    </svg>
  );
}
function History() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 3v5h5" /><path d="M3.05 13A9 9 0 1 0 6 5.3L3 8" /><path d="M12 7v5l3 3" />
    </svg>
  );
}
function Brackets() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M8 4 4 12l4 8" /><path d="M16 4l4 8-4 8" />
    </svg>
  );
}
function Term() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="5 8 9 12 5 16" /><line x1="12" y1="16" x2="18" y2="16" />
    </svg>
  );
}
