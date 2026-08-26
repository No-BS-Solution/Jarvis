import React, { useEffect, useState } from 'react';
import SlideOver from './SlideOver';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * Chat history — every past conversation as its own session. Open one to go back
 * to it (and continue it), or start a new chat. JARVIS can still recall across
 * ALL chats via search_past_chats, so switching here is about what YOU see.
 */
function relTime(iso) {
  if (!iso) return '';
  const then = new Date(iso).getTime();
  if (!then) return '';
  const s = Math.floor((Date.now() - then) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  const d = Math.floor(s / 86400);
  return d < 7 ? `${d}d ago` : new Date(then).toLocaleDateString();
}

export default function ChatHistoryPanel() {
  const open = useAppStore((s) => s.chatHistoryOpen);
  const setOpen = useAppStore((s) => s.setChatHistoryOpen);
  const sendChatCommand = useAppStore((s) => s.sendChatCommand);
  const [chats, setChats] = useState([]);
  const [active, setActive] = useState(null);
  const [loading, setLoading] = useState(false);

  const refresh = () => {
    setLoading(true);
    api.listChats()
      .then((r) => { setChats(r.chats || []); setActive(r.active); })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { if (open) refresh(); }, [open]);

  const openChat = (id) => { setOpen(false); sendChatCommand({ type: 'open', id }); };
  const newChat = () => { setOpen(false); sendChatCommand({ type: 'new' }); };
  const del = async (id, e) => {
    e.stopPropagation();
    try { await api.deleteChat(id); } catch { /* noop */ }
    refresh();
  };

  return (
    <SlideOver open={open} onClose={() => setOpen(false)} title="Chats"
      icon={<span style={{ color: 'var(--os-accent)', display: 'flex' }}><HistoryIcon /></span>}>
      <div style={{ maxWidth: 620, margin: '0 auto' }}>
        <button onClick={newChat}
          style={{
            display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '12px 14px',
            marginBottom: 14, borderRadius: 12, border: 'none', cursor: 'pointer',
            background: 'var(--os-accent)', color: '#fff', fontSize: 14, fontWeight: 700,
          }}>
          <PlusIcon /> New chat
        </button>

        {loading && <div style={{ color: 'var(--ink-3)', fontSize: 13 }}>Loading…</div>}
        {!loading && chats.length === 0 && (
          <div style={{ color: 'var(--ink-3)', fontSize: 13 }}>No saved chats yet. Start talking and they'll appear here.</div>
        )}

        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {chats.map((c) => {
            const isActive = c.id === active;
            return (
              <div key={c.id} onClick={() => openChat(c.id)} className="glass-hoverable"
                style={{
                  display: 'flex', alignItems: 'center', gap: 12, padding: '12px 14px', cursor: 'pointer',
                  background: 'var(--glass-strong)', borderRadius: 12,
                  border: isActive ? '1px solid var(--os-accent)' : '1px solid var(--glass-border)',
                  boxShadow: isActive ? '0 0 0 3px var(--os-accent-soft)' : 'none',
                }}>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--ink)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {c.title}{isActive ? '  ·  current' : ''}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--ink-3)' }}>
                    {relTime(c.updated_at)} · {c.count} message{c.count === 1 ? '' : 's'}
                  </div>
                </div>
                <button title="Delete chat" onClick={(e) => del(c.id, e)}
                  style={{
                    width: 28, height: 28, borderRadius: 8, flexShrink: 0, cursor: 'pointer',
                    border: '1px solid var(--glass-border)', background: 'var(--glass)',
                    color: 'var(--ink-3)', fontSize: 14, lineHeight: 0,
                  }}>✕</button>
              </div>
            );
          })}
        </div>
      </div>
    </SlideOver>
  );
}

function HistoryIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 3v5h5" /><path d="M3.05 13A9 9 0 1 0 6 5.3L3 8" /><path d="M12 7v5l3 3" />
    </svg>
  );
}
function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
      <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  );
}
