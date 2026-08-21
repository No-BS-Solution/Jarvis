import React, { useEffect, useState } from 'react';
import { useWebSocket } from '../../hooks/useWebSocket';

/**
 * Bottom floating glass chat pill ("Ask something…"). Sends to the apprentice
 * and shows its streamed reply in a bubble above the input.
 */
export default function FloatingChat() {
  const { state, response, messages, send } = useWebSocket('ws://localhost:8000/ws', { loadHistory: false });
  const [value, setValue] = useState('');
  const [showBubble, setShowBubble] = useState(false);

  const busy = ['thinking', 'responding'].includes(state);
  const lastAssistant = [...messages].reverse().find((m) => m.role === 'jarvis');
  const bubble = state === 'responding' && response ? response
    : state === 'thinking' ? 'Thinking…'
    : lastAssistant?.text;

  useEffect(() => { if (busy) setShowBubble(true); }, [busy]);

  const submit = () => {
    const t = value.trim();
    if (!t) return;
    send({ type: 'text_input', data: { text: t } });
    setValue('');
    setShowBubble(true);
  };

  return (
    <div style={{
      position: 'absolute', left: '50%', bottom: 24, transform: 'translateX(-50%)',
      width: 'min(760px, 84%)', display: 'flex', flexDirection: 'column', gap: 8, zIndex: 50,
    }}>
      {showBubble && bubble && (
        <div style={{
          maxHeight: 220, overflowY: 'auto', padding: '12px 16px',
          background: 'var(--glass-strong)', border: '1px solid var(--glass-border)',
          borderRadius: 18, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)',
          WebkitBackdropFilter: 'blur(24px)', fontSize: 13, color: 'var(--ink)', lineHeight: 1.5,
          whiteSpace: 'pre-wrap', animation: 'panelIn 220ms var(--ease-ui)',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', marginBottom: 6 }}>
            <span style={{ fontSize: 11, fontWeight: 700, color: 'var(--ink-3)', flex: 1 }}>APPRENTICE</span>
            <button onClick={() => setShowBubble(false)} style={{ border: 'none', background: 'none', cursor: 'pointer', color: 'var(--ink-3)' }}>✕</button>
          </div>
          {bubble}
        </div>
      )}

      <div style={{
        display: 'flex', alignItems: 'center', gap: 10, padding: '10px 12px 10px 20px',
        background: 'rgba(255,255,255,0.55)', border: '1px solid var(--glass-border)',
        borderRadius: 999, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)',
        WebkitBackdropFilter: 'blur(24px)',
      }}>
        <input
          value={value}
          placeholder="Ask something…"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') submit(); }}
          style={{
            flex: 1, border: 'none', outline: 'none', background: 'transparent',
            fontSize: 15, color: 'var(--ink)',
          }}
        />
        <button onClick={submit} disabled={!value.trim()} title="Send" className="glass-hoverable" style={{
          width: 38, height: 38, borderRadius: '50%', border: 'none',
          cursor: value.trim() ? 'pointer' : 'default',
          background: value.trim() ? 'var(--os-accent)' : 'rgba(120,120,130,0.25)',
          color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <line x1="12" y1="19" x2="12" y2="5" /><polyline points="5 12 12 5 19 12" />
          </svg>
        </button>
      </div>
    </div>
  );
}
