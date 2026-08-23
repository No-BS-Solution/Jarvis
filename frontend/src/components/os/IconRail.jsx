import React from 'react';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';
import { Bolt, Doc, Gear } from '../shared/Icons';
import MeetingCapture from './MeetingCapture';

/**
 * Left vertical icon rail with a gooey (metaball) effect: a filtered layer of
 * colored blobs merges liquid-style behind a crisp layer of clickable icons.
 * The meeting-capture (record) control lives here too as a red icon.
 */
const ITEMS = [
  { key: 'brand', color: '#f5a623', ring: true, glyph: <Bolt size={18} />, title: 'Apprentice' },
  { key: 'meeting', color: '#e5484d', title: 'Capture meeting' },   // rendered specially (stateful)
  { key: 'notes', color: '#2f6bff', glyph: <Doc size={17} />, title: 'Notes' },
  { key: 'settings', color: '#a259ff', glyph: <Gear size={17} />, title: 'Settings' },
  { key: 'skills', color: '#17b6a6', glyph: <Brackets />, title: 'Teach new skill' },
  { key: 'terminal', color: '#2d2d38', glyph: <Term />, title: 'Open Terminal' },
];

export default function IconRail() {
  const setNotesOpen = useAppStore((s) => s.setNotesOpen);
  const setSettingsOpen = useAppStore((s) => s.setSettingsOpen);
  const startTeaching = useAppStore((s) => s.startTeaching);
  const apprentice = useAppStore((s) => s.workers.find((w) => w.id === s.selectedWorkerId) || s.workers[0] || null);

  const onClick = async (key) => {
    if (key === 'notes') setNotesOpen(true);
    else if (key === 'settings') setSettingsOpen(true);
    else if (key === 'skills') {
      if (!apprentice) return;
      try { await api.startTeaching(apprentice.id); startTeaching(apprentice.id); } catch (e) { console.error(e); }
    } else if (key === 'terminal') {
      try { await api.openApp('Terminal'); } catch (e) { console.error(e); }
    }
  };

  return (
    <div style={{ position: 'relative', width: 64, flexShrink: 0, height: '100%', animation: 'railIn 300ms var(--ease-ui)' }}>
      {/* Layer A — gooey blobs */}
      <div style={{
        position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column',
        alignItems: 'center', gap: 14, paddingTop: 20, filter: 'url(#goo)',
        pointerEvents: 'none',
      }}>
        {ITEMS.map((it, i) => (
          <span key={it.key} style={{
            width: 40, height: 40, borderRadius: '50%', background: it.color,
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
                width: 40, height: 40, borderRadius: '50%', border: 'none', cursor: 'pointer',
                background: 'transparent', color: '#fff', lineHeight: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                boxShadow: it.ring ? '0 0 0 2px rgba(255,255,255,0.7)' : 'none',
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
