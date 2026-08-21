import React, { useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import { useWebSocket } from '../../hooks/useWebSocket';
import { useAppStore } from '../../store/appStore';

/**
 * Chat surface. The bottom pill is always present; once a conversation starts it
 * expands into a large glass panel filling the whole center area.
 */
export default function ChatDock() {
  const { state, response, toolCalls, messages, send } = useWebSocket('ws://localhost:8000/ws', { loadHistory: false });
  const chatActive = useAppStore((s) => s.chatActive);
  const setChatActive = useAppStore((s) => s.setChatActive);
  const [value, setValue] = React.useState('');
  const scrollRef = useRef(null);

  const busy = ['thinking', 'responding'].includes(state);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, response, busy]);

  const submit = () => {
    const t = value.trim();
    if (!t) return;
    send({ type: 'text_input', data: { text: t } });
    setValue('');
    setChatActive(true);
  };

  return (
    <>
      {/* center conversation panel */}
      {chatActive && (
        <div style={{
          position: 'fixed', left: 360, right: 16, top: 16, bottom: 96, zIndex: 40,
          display: 'flex', flexDirection: 'column',
          background: 'rgba(255,255,255,0.82)', border: '1px solid var(--glass-border)',
          borderRadius: 'var(--radius-glass)', boxShadow: 'var(--glass-shadow)',
          backdropFilter: 'blur(28px)', WebkitBackdropFilter: 'blur(28px)',
          animation: 'panelIn 240ms var(--ease-ui)',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '14px 20px', borderBottom: '1px solid var(--glass-border)' }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: 'var(--ok)' }} />
            <span style={{ fontSize: 15, fontWeight: 700, color: 'var(--ink)' }}>Apprentice</span>
            <span style={{ flex: 1 }} />
            <button onClick={() => setChatActive(false)} title="Back to skill" className="glass-hoverable" style={{
              width: 30, height: 30, borderRadius: 9, border: '1px solid var(--glass-border)',
              background: 'var(--glass-strong)', color: 'var(--ink-2)', cursor: 'pointer', fontSize: 15,
            }}>✕</button>
          </div>

          <div ref={scrollRef} style={{ flex: 1, overflowY: 'auto', padding: 20, display: 'flex', flexDirection: 'column', gap: 12 }}>
            {messages.length === 0 && !busy && (
              <div style={{ margin: 'auto', color: 'var(--ink-3)', fontSize: 13 }}>Ask the apprentice anything…</div>
            )}
            {messages.map((m, i) => (
              <Bubble key={i} role={m.role === 'jarvis' ? 'assistant' : 'user'} text={m.text} />
            ))}
            {busy && toolCalls.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, alignSelf: 'flex-start', maxWidth: '80%' }}>
                {toolCalls.map((t, i) => (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: 'var(--ink-2)',
                    background: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 10, padding: '7px 11px' }}>
                    <span style={{ color: 'var(--os-accent)' }}>⚡</span>
                    <span style={{ fontFamily: 'var(--font-mono)' }}>{t.tool}</span>
                    <span style={{ color: 'var(--ink-3)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {t.result || (t.input && JSON.stringify(t.input))}
                    </span>
                  </div>
                ))}
              </div>
            )}
            {state === 'responding' && response && <Bubble role="assistant" text={response} streaming />}
            {state === 'thinking' && (
              <div style={{ display: 'flex', gap: 5, alignItems: 'center', padding: '4px 2px' }}>
                <Dotty /> <Dotty d={0.15} /> <Dotty d={0.3} />
                <span style={{ fontSize: 12, color: 'var(--ink-3)', marginLeft: 4 }}>working…</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* bottom input pill */}
      <div style={{
        position: 'absolute', left: '50%', bottom: 24, transform: 'translateX(-50%)',
        width: 'min(760px, 84%)', zIndex: 50,
      }}>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 10, padding: '10px 12px 10px 20px',
          background: 'rgba(255,255,255,0.6)', border: '1px solid var(--glass-border)',
          borderRadius: 999, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)', WebkitBackdropFilter: 'blur(24px)',
        }}>
          <input
            value={value}
            placeholder="Ask something…"
            onChange={(e) => setValue(e.target.value)}
            onFocus={() => { if (messages.length) setChatActive(true); }}
            onKeyDown={(e) => { if (e.key === 'Enter') submit(); }}
            style={{ flex: 1, border: 'none', outline: 'none', background: 'transparent', fontSize: 15, color: 'var(--ink)' }}
          />
          <button onClick={submit} disabled={!value.trim()} title="Send" className="glass-hoverable" style={{
            width: 38, height: 38, borderRadius: '50%', border: 'none', cursor: value.trim() ? 'pointer' : 'default',
            background: value.trim() ? 'var(--os-accent)' : 'rgba(120,120,130,0.25)', color: '#fff',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="19" x2="12" y2="5" /><polyline points="5 12 12 5 19 12" />
            </svg>
          </button>
        </div>
      </div>
    </>
  );
}

function Bubble({ role, text, streaming }) {
  const isUser = role === 'user';
  return (
    <div style={{ display: 'flex', justifyContent: isUser ? 'flex-end' : 'flex-start' }}>
      <div style={{
        maxWidth: '80%', padding: '10px 15px', fontSize: 14, lineHeight: 1.55,
        wordBreak: 'break-word', borderRadius: 14,
        background: isUser ? 'var(--os-accent)' : 'var(--glass-strong)',
        color: isUser ? '#fff' : 'var(--ink)',
        border: isUser ? 'none' : '1px solid var(--glass-border)',
        animation: isUser ? 'none' : 'previewIn 200ms var(--ease-ui)',
      }}>
        {isUser ? (
          <span style={{ whiteSpace: 'pre-wrap' }}>{text}</span>
        ) : (
          <div className="md-body" style={{ position: 'relative' }}>
            <ReactMarkdown>{text || ''}</ReactMarkdown>
            {streaming && <span style={{ animation: 'blink 1s steps(2,start) infinite', fontWeight: 700 }}>▌</span>}
          </div>
        )}
      </div>
    </div>
  );
}

function Dotty({ d = 0 }) {
  return <span style={{
    width: 7, height: 7, borderRadius: '50%', background: 'var(--os-accent)', display: 'inline-block',
    animation: `runPulse 1s ease-in-out ${d}s infinite`,
  }} />;
}
