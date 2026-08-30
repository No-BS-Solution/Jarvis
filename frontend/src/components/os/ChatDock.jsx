import React, { useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useWebSocket } from '../../hooks/useWebSocket';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';
import ActivityTrace from './ActivityTrace';

/**
 * Hard capability challenges you can fire straight into the chat to watch JARVIS
 * work (and see exactly where it blocks) in the real UI: the activity trace shows
 * every tool call, the fleet pill lights up for background agents, and the
 * approval modal appears on gated actions.
 */
const CHALLENGES = [
  { label: '🧮 Reasoning only (no tools)',
    prompt: 'Do all three with no web lookups: (1) compute 2^16 minus 1000, (2) convert 135 minutes into hours and minutes, (3) name the capital of Australia.' },
  { label: '🔎 Deep research + links',
    prompt: 'Compare the three best wireless earbuds under 150 EUR I can buy in Slovenia right now. For each: price, one strength, one weakness, and a purchase link. Then recommend one and justify it in two sentences.' },
  { label: '⚡ Two things at once',
    prompt: 'Two things at once: the current weather in Ljubljana, AND search for the announced release window for GTA 6. Give me both, clearly separated.' },
  { label: '🤖 Background agents (fleet)',
    prompt: 'Kick off TWO background agents now, in parallel: (A) research the 3 best standing desks under 400 EUR in the EU with links; (B) write a punchy 120-word announcement for a personal AI assistant called JARVIS. Confirm they are running.' },
  { label: '📧 Check all my email',
    prompt: 'Check all my email across every account and summarise what needs my attention today.' },
  { label: '🗂️ Filesystem: Downloads',
    prompt: 'Using my computer\'s filesystem, look in my Downloads folder and list the 5 most recently modified files with their sizes, then suggest which look safe to delete.' },
  { label: '🪟 What windows are open?',
    prompt: 'Which application windows do I currently have open right now?' },
  { label: '🛑 Draft email (approval gate)',
    prompt: 'Compose a short, polite email to jane.doe@example.com declining her invitation to speak at her event next month, and get it ready to send. Do NOT actually send it until I approve.' },
];

/**
 * Chat surface. The bottom pill is always present; once a conversation starts it
 * expands into a large glass panel filling the whole center area.
 */
export default function ChatDock() {
  const { state, response, toolCalls, messages, send, loadMessages, clearMessages } =
    useWebSocket('ws://localhost:8000/ws', { loadHistory: true });
  const chatActive = useAppStore((s) => s.chatActive);
  const setChatActive = useAppStore((s) => s.setChatActive);
  const setChatHistoryOpen = useAppStore((s) => s.setChatHistoryOpen);
  const chatCommand = useAppStore((s) => s.chatCommand);
  const clearChatCommand = useAppStore((s) => s.clearChatCommand);
  const [value, setValue] = React.useState('');
  const [showTests, setShowTests] = React.useState(false);
  const scrollRef = useRef(null);
  const inputRef = useRef(null);
  const autoRef = useRef({ on: false, queue: [], armed: false });

  const busy = ['thinking', 'responding'].includes(state);

  const runChallenge = React.useCallback((text) => {
    send({ type: 'text_input', data: { text } });
    setChatActive(true);
  }, [send, setChatActive]);

  const runAll = () => {
    setShowTests(false);
    autoRef.current = { on: true, queue: CHALLENGES.slice(1).map((c) => c.prompt), armed: false };
    runChallenge(CHALLENGES[0].prompt);
  };

  // Sequential "Run all": send the next challenge only after the current one
  // has actually run and finished (observed busy go true → false).
  useEffect(() => {
    const a = autoRef.current;
    if (!a.on) return;
    if (busy) { a.armed = true; return; }
    if (a.armed) {
      a.armed = false;
      if (a.queue.length) {
        const next = a.queue.shift();
        const t = setTimeout(() => runChallenge(next), 900);
        return () => clearTimeout(t);
      }
      a.on = false;
    }
  }, [busy, runChallenge]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, response, busy]);

  // Paste: ask the Electron main process to insert the clipboard as typed text
  // (updates this React input). If not in Electron, fall back to the browser.
  const doPaste = React.useCallback((e) => {
    if (window.jarvis?.paste) {
      e?.preventDefault?.();
      window.jarvis.paste();
      return;
    }
    // Browser fallback (non-Electron): let the native paste happen.
  }, []);

  const stop = () => send({ type: 'cancel' });

  // Commands from the history panel: open a past chat (load it) or start a new one.
  useEffect(() => {
    if (!chatCommand) return;
    if (chatCommand.type === 'open' && chatCommand.id) {
      api.openChat(chatCommand.id)
        .then((res) => { loadMessages(res.messages || []); setChatActive(true); })
        .catch(() => {})
        .finally(() => clearChatCommand());
    } else if (chatCommand.type === 'new') {
      api.newChat().catch(() => {}).finally(() => { clearMessages(); setChatActive(false); clearChatCommand(); });
    } else {
      clearChatCommand();
    }
  }, [chatCommand, loadMessages, clearMessages, setChatActive, clearChatCommand]);

  const doNewChat = async () => {
    try { await api.newChat(); } catch { /* noop */ }
    clearMessages();
    setChatActive(false);
  };

  const submit = () => {
    const t = value.trim();
    if (!t) return;
    send({ type: 'text_input', data: { text: t } });
    setValue('');
    setChatActive(true);
  };

  const startDay = () => {
    send({ type: 'text_input', data: { text: 'Start my day' } });
    setChatActive(true);
  };

  return (
    <>
      {/* main conversation window — always visible now that it's the primary surface */}
      {(
        <div style={{
          position: 'fixed', left: 88, right: 16, top: 48, bottom: 96, zIndex: 40,
          display: 'flex', flexDirection: 'column',
          background: 'rgba(255,255,255,0.82)', border: '1px solid var(--glass-border)',
          borderRadius: 'var(--radius-glass)', boxShadow: 'var(--glass-shadow)',
          backdropFilter: 'blur(28px)', WebkitBackdropFilter: 'blur(28px)',
          animation: 'panelIn 240ms var(--ease-ui)',
        }}>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 8, padding: '14px 20px', borderBottom: '1px solid var(--glass-border)' }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: 'var(--ok)' }} />
            <span style={{ fontSize: 15, fontWeight: 700, color: 'var(--ink)' }}>Apprentice</span>
            <span style={{ flex: 1 }} />
            <button onClick={startDay} disabled={busy} title="Read today's calendar & email, then set HRM to Work from home"
              className="glass-hoverable"
              style={{
                height: 30, padding: '0 12px', borderRadius: 8, cursor: busy ? 'default' : 'pointer', marginRight: 6,
                border: '1px solid var(--glass-border)', background: 'var(--os-accent-soft)',
                color: 'var(--os-accent)', fontSize: 12.5, fontWeight: 700, opacity: busy ? 0.5 : 1,
              }}>
              ☀️ Start day
            </button>
            <button onClick={doNewChat} title="Start a new chat"
              className="glass-hoverable"
              style={{
                height: 30, padding: '0 12px', borderRadius: 8, cursor: 'pointer', marginRight: 6,
                border: '1px solid var(--glass-border)', background: 'var(--glass-strong)',
                color: 'var(--ink)', fontSize: 12.5, fontWeight: 600,
              }}>
              ＋ New
            </button>
            <button onClick={() => setChatHistoryOpen(true)} title="Chat history"
              className="glass-hoverable"
              style={{
                height: 30, padding: '0 12px', borderRadius: 8, cursor: 'pointer', marginRight: 6,
                border: '1px solid var(--glass-border)', background: 'var(--glass-strong)',
                color: 'var(--ink)', fontSize: 12.5, fontWeight: 600,
              }}>
              🕘 History
            </button>
            <button onClick={() => setShowTests((s) => !s)} title="Run a capability challenge"
              className="glass-hoverable"
              style={{
                height: 30, padding: '0 12px', borderRadius: 8, cursor: 'pointer',
                border: '1px solid var(--glass-border)', background: 'var(--glass-strong)',
                color: 'var(--ink)', fontSize: 12.5, fontWeight: 600,
              }}>
              🧪 Test {showTests ? '▴' : '▾'}
            </button>

            {showTests && (
              <div style={{
                position: 'absolute', top: 52, right: 16, width: 340, zIndex: 60,
                background: 'var(--glass-strong)', border: '1px solid var(--glass-border)',
                borderRadius: 12, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)',
                padding: 8, animation: 'previewIn 160ms var(--ease-ui)',
              }}>
                <button onClick={runAll} disabled={busy}
                  style={{
                    width: '100%', textAlign: 'left', padding: '9px 12px', marginBottom: 6, borderRadius: 9,
                    border: 'none', cursor: busy ? 'default' : 'pointer',
                    background: busy ? 'rgba(120,120,130,0.2)' : 'var(--os-accent)', color: '#fff',
                    fontSize: 13, fontWeight: 700,
                  }}>
                  ▶ Run all challenges (in sequence)
                </button>
                <div style={{ fontSize: 11, color: 'var(--ink-3)', padding: '2px 6px 6px' }}>
                  …or run one and watch the activity trace / fleet pill / approval modal:
                </div>
                {CHALLENGES.map((c) => (
                  <button key={c.label} disabled={busy}
                    onClick={() => { setShowTests(false); runChallenge(c.prompt); }}
                    className="glass-hoverable"
                    style={{
                      display: 'block', width: '100%', textAlign: 'left', padding: '8px 12px', marginTop: 2,
                      borderRadius: 8, border: 'none', cursor: busy ? 'default' : 'pointer',
                      background: 'transparent', color: 'var(--ink)', fontSize: 12.5, opacity: busy ? 0.5 : 1,
                    }}>
                    {c.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div ref={scrollRef} style={{ flex: 1, overflowY: 'auto', padding: 20, display: 'flex', flexDirection: 'column', gap: 12 }}>
            {messages.length === 0 && !busy && (
              <div style={{ margin: 'auto', color: 'var(--ink-3)', fontSize: 13 }}>Ask the apprentice anything…</div>
            )}
            {messages.map((m, i) => (
              <React.Fragment key={i}>
                {m.role === 'jarvis' && m.tools?.length > 0 && <ActivityTrace tools={m.tools} />}
                <Bubble role={m.role === 'jarvis' ? 'assistant' : 'user'} text={m.text} usage={m.usage} />
              </React.Fragment>
            ))}
            {busy && toolCalls.length > 0 && (
              <ActivityTrace tools={toolCalls} live />
            )}
            {state === 'responding' && response && <Bubble role="assistant" text={response} streaming />}
            {state === 'thinking' && toolCalls.length === 0 && (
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
            ref={inputRef}
            value={value}
            placeholder="Ask something…"
            onChange={(e) => setValue(e.target.value)}
            onFocus={() => { if (messages.length) setChatActive(true); }}
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && (e.key === 'v' || e.key === 'V')) { doPaste(e); return; }
              if (e.key === 'Enter') submit();
            }}
            style={{ flex: 1, border: 'none', outline: 'none', background: 'transparent', fontSize: 15, color: 'var(--ink)' }}
          />
          {busy ? (
            <button onClick={stop} title="Stop" className="glass-hoverable" style={{
              width: 38, height: 38, borderRadius: '50%', border: 'none', cursor: 'pointer',
              background: '#e5484d', color: '#fff',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden><rect x="5" y="5" width="14" height="14" rx="3" fill="currentColor" /></svg>
            </button>
          ) : (
            <button onClick={submit} disabled={!value.trim()} title="Send" className="glass-hoverable" style={{
              width: 38, height: 38, borderRadius: '50%', border: 'none', cursor: value.trim() ? 'pointer' : 'default',
              background: value.trim() ? 'var(--os-accent)' : 'rgba(120,120,130,0.25)', color: '#fff',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="12" y1="19" x2="12" y2="5" /><polyline points="5 12 12 5 19 12" />
              </svg>
            </button>
          )}
        </div>
      </div>
    </>
  );
}

function fmtK(n) { return n >= 1000 ? `${(n / 1000).toFixed(1)}k` : `${n}`; }
function shortModel(m) {
  if (!m) return '';
  if (m.includes('opus')) return 'opus';
  if (m.includes('sonnet')) return 'sonnet';
  if (m.includes('haiku')) return 'haiku';
  return m;
}

function Bubble({ role, text, streaming, usage }) {
  const isUser = role === 'user';
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: isUser ? 'flex-end' : 'flex-start' }}>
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
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{text || ''}</ReactMarkdown>
            {streaming && <span style={{ animation: 'blink 1s steps(2,start) infinite', fontWeight: 700 }}>▌</span>}
          </div>
        )}
      </div>
      {!isUser && usage && (usage.input || usage.output) ? (
        <div style={{ fontSize: 10.5, color: 'var(--ink-3)', margin: '3px 4px 0' }}>
          ≈ ${Number(usage.cost_usd || 0).toFixed(4)} · {fmtK(usage.input || 0)}/{fmtK(usage.output || 0)} tok
          {usage.cache_read ? ` · ${fmtK(usage.cache_read)} cached` : ''} · {shortModel(usage.model)}
        </div>
      ) : null}
    </div>
  );
}

function Dotty({ d = 0 }) {
  return <span style={{
    width: 7, height: 7, borderRadius: '50%', background: 'var(--os-accent)', display: 'inline-block',
    animation: `runPulse 1s ease-in-out ${d}s infinite`,
  }} />;
}
