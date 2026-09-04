import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useWebSocket } from '../../hooks/useWebSocket';
import { useMeetingAlerts } from '../../hooks/useMeetingAlerts';
import { api } from '../../api';

/**
 * Flow-style floating quick bar (rendered when the window is opened with ?mini=1).
 *
 * It is PERSISTENT and always-on-top — the everyday surface for JARVIS. Deliberately
 * minimal chrome: no prominent window buttons. The whole capsule is a drag handle;
 * hover reveals "open full app" and "minimize JARVIS" (which tucks away the MAIN
 * window and leaves this bar floating). A record button lets you capture meetings
 * straight from the bar. Ask something and the reply grows a glass bubble above.
 */
export default function MiniWidget() {
  const { state, response, messages, send } = useWebSocket('ws://localhost:8000/ws', { loadHistory: false });
  const { reminder, meeting, clearReminder, clearMeeting } = useMeetingAlerts('ws://localhost:8000/ws');
  const [recStarting, setRecStarting] = useState(false);
  const recordMeeting = async () => {
    setRecStarting(true);
    try { await api.startMeeting(); setRecording(true); clearMeeting(); }
    catch { /* noop */ }
    finally { setRecStarting(false); }
  };
  const [value, setValue] = useState('');
  const [showBubble, setShowBubble] = useState(false);
  const [dismissed, setDismissed] = useState(false); // user collapsed the reply card
  const [hover, setHover] = useState(false);
  const rootRef = useRef(null);

  // ── Meeting capture (record from the floating bar) ──
  const [recording, setRecording] = useState(false);
  const [recBusy, setRecBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [status, setStatus] = useState('');

  useEffect(() => { api.meetingStatus().then((r) => setRecording(!!r?.recording)).catch(() => {}); }, []);
  useEffect(() => {
    if (!recording) { setElapsed(0); return; }
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [recording]);
  const mmss = `${String(Math.floor(elapsed / 60)).padStart(2, '0')}:${String(elapsed % 60).padStart(2, '0')}`;

  const flash = (text) => { setStatus(text); setTimeout(() => setStatus(''), 4000); };

  const toggleRecord = async () => {
    setRecBusy(true);
    try {
      if (recording) {
        flash('Transcribing & summarising…');
        const r = await api.stopMeeting();
        setRecording(false);
        flash(`Saved: ${r?.meeting?.title || 'Meeting'} ✓`);
      } else {
        const r = await api.startMeeting();
        if (r && r.ok === false) flash(r.error || 'Could not start recording');
        else { setRecording(true); flash('Recording meeting…'); }
      }
    } catch {
      setRecording(false);
      flash('Recording error');
    } finally { setRecBusy(false); }
  };

  // This window is transparent — the app's dark `--bg-base` body must NOT paint,
  // or the widget sits on a black rectangle. Force the page see-through so only
  // the capsule (and its shadow) show over the desktop.
  useEffect(() => {
    const prev = [document.documentElement.style.background, document.body.style.background];
    document.documentElement.style.background = 'transparent';
    document.body.style.background = 'transparent';
    const root = document.getElementById('root');
    if (root) root.style.background = 'transparent';
    return () => { document.documentElement.style.background = prev[0]; document.body.style.background = prev[1]; };
  }, []);

  const busy = ['thinking', 'responding'].includes(state);
  const lastAssistant = [...messages].reverse().find((m) => m.role === 'jarvis');
  const bubble = dismissed ? null
    : state === 'responding' && response ? response
    : state === 'thinking' ? 'Thinking…'
    : showBubble ? lastAssistant?.text : null;

  // A new turn (locally OR from the main window, via the broadcast) re-opens the
  // card so you see fresh activity even after collapsing the previous reply.
  useEffect(() => { if (busy) { setShowBubble(true); setDismissed(false); } }, [busy]);

  // Keep the frameless Electron window exactly as tall as our content so the
  // bubble isn't clipped and there's no dead transparent space to click through.
  useLayoutEffect(() => {
    const el = rootRef.current;
    if (!el || !window.jarvis?.mini) return;
    const report = () => window.jarvis.mini.resize(Math.ceil(el.getBoundingClientRect().height) + 24);
    report();
    const ro = new ResizeObserver(report);
    ro.observe(el);
    return () => ro.disconnect();
  }, [bubble, showBubble, status, recording]);

  const submit = () => {
    const t = value.trim();
    if (!t) return;
    send({ type: 'text_input', data: { text: t } });
    setValue('');
    setDismissed(false);
    setShowBubble(true);
  };

  return (
    <div
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        position: 'fixed', left: 0, right: 0, bottom: 0,
        display: 'flex', flexDirection: 'column', gap: 8, padding: 12,
      }}
    >
      <div ref={rootRef} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {/* meeting is STARTING → record card with a Record button (right here in
            the floating bar, no big window) */}
        {meeting && (
          <div style={{
            display: 'flex', alignItems: 'center', gap: 10, padding: '11px 12px', WebkitAppRegion: 'no-drag',
            background: 'rgba(255,255,255,0.98)', border: '1px solid rgba(229,72,77,0.5)', borderRadius: 16,
            boxShadow: '0 4px 16px rgba(0,0,0,0.14)', animation: 'panelIn 200ms var(--ease-ui)',
          }}>
            <span style={{ width: 9, height: 9, borderRadius: '50%', background: '#e5484d', flexShrink: 0,
              animation: 'runPulse 1.4s ease-in-out infinite' }} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: '#16161c', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                "{meeting.title}" is starting
              </div>
              <div style={{ fontSize: 11, color: '#8a8a94' }}>Record it?</div>
            </div>
            <button onClick={recordMeeting} disabled={recStarting} title="Record meeting"
              style={{ height: 32, padding: '0 14px', borderRadius: 999, border: 'none', cursor: 'pointer',
                background: '#e5484d', color: '#fff', fontSize: 12.5, fontWeight: 700, flexShrink: 0 }}>
              ● Record
            </button>
            <button onClick={clearMeeting} title="Dismiss"
              style={{ width: 28, height: 28, borderRadius: 999, cursor: 'pointer', flexShrink: 0,
                border: '1px solid rgba(0,0,0,0.12)', background: 'transparent', color: '#8a8a94', fontSize: 13, lineHeight: 0 }}>✕</button>
          </div>
        )}

        {/* transient meeting heads-up (e.g. "X starts in 5 minutes") */}
        {reminder && !meeting && (
          <div onClick={clearReminder} style={{
            alignSelf: 'stretch', padding: '9px 13px', WebkitAppRegion: 'no-drag', cursor: 'pointer',
            background: 'rgba(255,255,255,0.98)', border: '1px solid rgba(0,0,0,0.1)', borderRadius: 14,
            boxShadow: '0 4px 14px rgba(0,0,0,0.12)', fontSize: 12.5, fontWeight: 600, color: '#16161c',
            display: 'flex', alignItems: 'center', gap: 8, animation: 'panelIn 200ms var(--ease-ui)',
          }}>
            <span style={{ flexShrink: 0 }}>⏰</span><span style={{ flex: 1, minWidth: 0 }}>{reminder}</span>
          </div>
        )}

        {/* reply bubble */}
        {bubble && (
          <div style={{
            maxHeight: 300, overflowY: 'auto', padding: '11px 14px',
            background: 'rgba(255,255,255,0.97)', border: '1px solid rgba(0,0,0,0.1)',
            borderRadius: 16, boxShadow: '0 4px 14px rgba(0,0,0,0.12)', backdropFilter: 'blur(28px)',
            WebkitBackdropFilter: 'blur(28px)', fontSize: 13, color: '#16161c', lineHeight: 1.5,
            WebkitAppRegion: 'no-drag', animation: 'panelIn 200ms var(--ease-ui)',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', marginBottom: 4 }}>
              <span style={{ fontSize: 10, fontWeight: 700, color: '#8a8a94', flex: 1, letterSpacing: 0.4 }}>JARVIS</span>
              <button onClick={() => { setShowBubble(false); setDismissed(true); }}
                title="Minimize"
                style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#8a8a94', fontSize: 12, lineHeight: 1, WebkitAppRegion: 'no-drag' }}>✕</button>
            </div>
            <div className="md-body"><ReactMarkdown remarkPlugins={[remarkGfm]}>{bubble || ''}</ReactMarkdown></div>
          </div>
        )}

        {/* transient status (recording / saved) */}
        {status && !bubble && (
          <div style={{
            alignSelf: 'flex-start', padding: '7px 13px', WebkitAppRegion: 'no-drag',
            background: 'rgba(255,255,255,0.97)', border: '1px solid rgba(0,0,0,0.1)',
            borderRadius: 999, boxShadow: '0 4px 14px rgba(0,0,0,0.12)',
            fontSize: 12, fontWeight: 600, color: '#16161c', display: 'flex', alignItems: 'center', gap: 8,
          }}>
            {recording && <span style={{ width: 8, height: 8, borderRadius: '50%', background: '#e5484d',
              animation: 'blink 1s steps(2,start) infinite' }} />}
            {status}
          </div>
        )}

        {/* the capsule — the whole thing is a drag handle */}
        <div style={{
          WebkitAppRegion: 'drag',
          display: 'flex', alignItems: 'center', gap: 8, padding: '8px 8px 8px 14px',
          background: 'rgba(255,255,255,0.97)', border: '1px solid rgba(0,0,0,0.1)',
          borderRadius: 999, boxShadow: '0 4px 16px rgba(0,0,0,0.14)', backdropFilter: 'blur(28px)',
          WebkitBackdropFilter: 'blur(28px)',
        }}>
          <span style={{
            width: 9, height: 9, borderRadius: '50%', flexShrink: 0,
            background: busy ? 'var(--os-accent)' : 'var(--ok)',
            animation: busy ? 'runPulse 1.1s ease-in-out infinite' : 'none',
          }} />

          <input
            className="mini-input"
            value={value}
            placeholder="Ask JARVIS…"
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') submit(); }}
            style={{
              WebkitAppRegion: 'no-drag',
              flex: 1, minWidth: 0, border: 'none', outline: 'none', background: 'transparent',
              fontSize: 14, color: '#16161c',
            }}
          />

          {/* window controls — only on hover: maximize / minimize the MAIN window */}
          <div style={{
            display: 'flex', alignItems: 'center', gap: 2, WebkitAppRegion: 'no-drag',
            opacity: hover ? 1 : 0, transition: 'opacity 140ms var(--ease-ui)',
            width: hover ? 'auto' : 0, overflow: 'hidden',
          }}>
            <MiniBtn label="Open / maximize JARVIS" onClick={() => { window.jarvis?.showMain?.(); window.jarvis?.toggleMaximize?.(); }}>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <rect x="4" y="4" width="16" height="16" rx="2" />
              </svg>
            </MiniBtn>
            <MiniBtn label="Minimize JARVIS window" onClick={() => window.jarvis?.minimize?.()}>
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><line x1="5" y1="12" x2="19" y2="12" /></svg>
            </MiniBtn>
          </div>

          {/* record a meeting — persistent so you can capture straight from the bar */}
          {recording && <span style={{ fontSize: 12, fontWeight: 700, color: '#e5484d',
            fontVariantNumeric: 'tabular-nums', WebkitAppRegion: 'no-drag' }}>{mmss}</span>}
          <button onClick={toggleRecord} disabled={recBusy}
            title={recording ? `Stop & summarise · ${mmss}` : 'Record a meeting'}
            style={{
              WebkitAppRegion: 'no-drag', flexShrink: 0, lineHeight: 0,
              width: 34, height: 34, borderRadius: '50%', cursor: recBusy ? 'default' : 'pointer',
              border: recording ? 'none' : '1px solid rgba(0,0,0,0.12)',
              background: recording ? '#e5484d' : 'rgba(0,0,0,0.04)',
              color: recording ? '#fff' : '#e5484d', opacity: recBusy ? 0.6 : 1,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              boxShadow: recording ? '0 0 0 3px rgba(229,72,77,0.35)' : 'none',
              animation: recording ? 'runPulse 1.4s ease-in-out infinite' : 'none',
            }}>
            {recording ? (
              <svg width="12" height="12" viewBox="0 0 24 24" aria-hidden><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" /></svg>
            ) : (
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0" /><line x1="12" y1="18" x2="12" y2="21" />
              </svg>
            )}
          </button>

          <button onClick={submit} disabled={!value.trim()} title="Send (Enter)"
            style={{
              WebkitAppRegion: 'no-drag', flexShrink: 0,
              width: 34, height: 34, borderRadius: '50%', border: 'none',
              cursor: value.trim() ? 'pointer' : 'default',
              background: value.trim() ? 'var(--os-accent)' : 'rgba(120,120,130,0.22)',
              color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="19" x2="12" y2="5" /><polyline points="5 12 12 5 19 12" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}

function MiniBtn({ children, onClick, label }) {
  const [h, setH] = useState(false);
  return (
    <button onClick={onClick} title={label} aria-label={label}
      onMouseEnter={() => setH(true)} onMouseLeave={() => setH(false)}
      style={{
        width: 26, height: 26, borderRadius: 8, border: 'none', cursor: 'pointer',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: h ? 'rgba(0,0,0,0.08)' : 'transparent', color: '#6b6b76',
        transition: 'background 120ms',
      }}>
      {children}
    </button>
  );
}
