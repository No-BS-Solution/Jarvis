import React, { useEffect, useState } from 'react';
import SlideOver from './SlideOver';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * Things-to-do list. Open tasks with a checkbox to complete, an input to add, and
 * a collapsed "Done" section. JARVIS adds tasks too (via chat / meeting action
 * items) and the afternoon check-in reads the open ones; this panel refreshes
 * live when the backend fires a tasks_update.
 */
export default function TasksPanel() {
  const open = useAppStore((s) => s.tasksOpen);
  const setOpen = useAppStore((s) => s.setTasksOpen);
  const tasksVersion = useAppStore((s) => s.tasksVersion);
  const [tasks, setTasks] = useState([]);
  const [reminders, setReminders] = useState([]); // standalone reminders (not tied to a task)
  const [text, setText] = useState('');
  const [category, setCategory] = useState('private'); // which list a new task goes to
  const [loading, setLoading] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const [suggesting, setSuggesting] = useState(false);

  const refresh = () => {
    setLoading(true);
    api.listTasks()
      .then((r) => setTasks(r.tasks || []))
      .catch(() => {})
      .finally(() => setLoading(false));
    api.listReminders().then((r) => setReminders(r.reminders || [])).catch(() => {});
  };
  const rescheduleReminder = async (id, at) => { try { await api.rescheduleReminder(id, at); } catch { /* noop */ } refresh(); };
  const deleteReminder = async (id) => { try { await api.deleteReminder(id); } catch { /* noop */ } refresh(); };

  // Refresh when opened and whenever the backend signals a change.
  useEffect(() => { if (open) refresh(); }, [open, tasksVersion]);

  const add = async () => {
    const t = text.trim();
    if (!t) return;
    setText('');
    try { await api.addTask(t, category); } catch { /* noop */ }
    refresh();
  };
  const complete = async (id) => { try { await api.completeTask(id); } catch { /* noop */ } refresh(); };
  const reopen = async (id) => { try { await api.reopenTask(id); } catch { /* noop */ } refresh(); };
  const del = async (id) => { try { await api.deleteTask(id); } catch { /* noop */ } refresh(); };
  const accept = async (id) => { try { await api.acceptTask(id); } catch { /* noop */ } refresh(); };
  const move = async (id, cat) => { try { await api.setTaskCategory(id, cat); } catch { /* noop */ } refresh(); };
  const remind = async (id, at) => { try { await api.setTaskRemind(id, at); } catch { /* noop */ } refresh(); };

  const suggest = async () => {
    setSuggesting(true);
    try {
      const r = await api.suggestTasks();
      setSuggestions(r.suggestions || []);
    } catch { /* noop */ } finally { setSuggesting(false); }
  };
  const acceptSuggestion = async (s) => {
    setSuggestions((prev) => prev.filter((x) => x.text !== s.text));
    try { await api.addTask(s.text); } catch { /* noop */ }
    refresh();
  };
  const dismissSuggestion = (s) => setSuggestions((prev) => prev.filter((x) => x.text !== s.text));

  const catOf = (t) => (t.category === 'business' ? 'business' : 'private');
  const pendingTasks = tasks.filter((t) => t.pending && !t.done);
  const openTasks = tasks.filter((t) => !t.done && !t.pending);
  const doneTasks = tasks.filter((t) => t.done);
  const businessOpen = openTasks.filter((t) => catOf(t) === 'business');
  const privateOpen = openTasks.filter((t) => catOf(t) === 'private');

  const TaskRow = (t) => (
    <div key={t.id} className="glass-hoverable"
      style={{
        display: 'flex', alignItems: 'center', gap: 12, padding: '11px 14px',
        background: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12,
      }}>
      <button onClick={() => complete(t.id)} title="Mark done"
        style={{
          width: 22, height: 22, borderRadius: 6, flexShrink: 0, cursor: 'pointer',
          border: '2px solid var(--os-accent)', background: 'transparent',
        }} />
      <span style={{ flex: 1, minWidth: 0, fontSize: 14, color: 'var(--ink)' }}>{t.text}</span>
      {/* reminder time — set / edit / clear right here */}
      <RemindControl task={t} onSet={remind} />
      {/* move between lists — a swap action (the section header already shows the
          current list), so it doesn't read like a mislabel */}
      <button onClick={() => move(t.id, catOf(t) === 'business' ? 'private' : 'business')}
        title={catOf(t) === 'business' ? 'Move to Private' : 'Move to Business'}
        style={{ height: 26, padding: '0 9px', borderRadius: 7, cursor: 'pointer', flexShrink: 0,
          border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 11, fontWeight: 700,
          display: 'flex', alignItems: 'center', gap: 4 }}>
        ⇄ {catOf(t) === 'business' ? 'Private' : 'Business'}
      </button>
      <button onClick={() => del(t.id)} title="Delete"
        style={{ width: 26, height: 26, borderRadius: 7, cursor: 'pointer', flexShrink: 0,
          border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 13, lineHeight: 0 }}>✕</button>
    </div>
  );

  // Plain render function (NOT a component) so a refresh/re-render doesn't create
  // a new component type and remount the subtree — which was destroying an open
  // reminder editor mid-edit (the "date field autocloses" bug).
  const section = (label, items) => (
    <div key={label} style={{ marginBottom: 14 }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-3)', margin: '0 2px 8px', textTransform: 'uppercase', letterSpacing: 0.3 }}>
        {label} ({items.length})
      </div>
      {items.length === 0
        ? <div style={{ color: 'var(--ink-3)', fontSize: 13, margin: '0 2px' }}>Nothing here.</div>
        : <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>{items.map(TaskRow)}</div>}
    </div>
  );

  return (
    <SlideOver open={open} onClose={() => setOpen(false)} title="To-do"
      icon={<span style={{ color: 'var(--os-accent)', display: 'flex' }}><CheckIcon /></span>}>
      <div style={{ maxWidth: 620, margin: '0 auto' }}>
        {/* add — pick which list it goes to */}
        <div style={{ display: 'flex', gap: 6, marginBottom: 8 }}>
          {['private', 'business'].map((c) => (
            <button key={c} onClick={() => setCategory(c)}
              style={{
                height: 30, padding: '0 14px', borderRadius: 8, cursor: 'pointer', fontSize: 12.5, fontWeight: 700,
                textTransform: 'capitalize',
                border: category === c ? '1px solid var(--os-accent)' : '1px solid var(--glass-border)',
                background: category === c ? 'var(--os-accent-soft)' : 'var(--glass)',
                color: category === c ? 'var(--os-accent)' : 'var(--ink-3)',
              }}>{c === 'private' ? '🔒 Private' : '💼 Business'}</button>
          ))}
        </div>
        <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
          <input value={text} onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') add(); }}
            placeholder={`Add a ${category} task and press Enter…`}
            style={{
              flex: 1, height: 40, padding: '0 14px', borderRadius: 10, fontSize: 14,
              border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
              color: 'var(--ink)', outline: 'none',
            }} />
          <button onClick={add} disabled={!text.trim()}
            style={{
              height: 40, padding: '0 16px', borderRadius: 10, border: 'none',
              cursor: text.trim() ? 'pointer' : 'default', fontSize: 14, fontWeight: 700, color: '#fff',
              background: text.trim() ? 'var(--os-accent)' : 'rgba(120,120,130,0.25)',
            }}>Add</button>
        </div>

        {/* pending proposals (e.g. action points captured from a meeting) —
            persisted; the user Saves each to keep it or Deletes to drop it. */}
        {pendingTasks.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--os-accent)', margin: '0 2px 8px', textTransform: 'uppercase', letterSpacing: 0.3 }}>
              Proposed — save or delete
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {pendingTasks.map((t) => (
                <div key={t.id} style={{
                  display: 'flex', alignItems: 'center', gap: 10, padding: '10px 12px',
                  background: 'var(--os-accent-soft)', border: '1px solid var(--os-accent)', borderRadius: 12,
                }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 14, color: 'var(--ink)' }}>{t.text}</div>
                    {t.source && <div style={{ fontSize: 11, color: 'var(--ink-3)' }}>{t.source}</div>}
                  </div>
                  <button onClick={() => accept(t.id)} title="Save to my to-do list"
                    style={{ height: 30, padding: '0 14px', borderRadius: 8, border: 'none', cursor: 'pointer',
                      background: 'var(--os-accent)', color: '#fff', fontSize: 12.5, fontWeight: 700, flexShrink: 0 }}>
                    Save
                  </button>
                  <button onClick={() => del(t.id)} title="Delete"
                    style={{ width: 28, height: 28, borderRadius: 7, cursor: 'pointer', flexShrink: 0,
                      border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 13, lineHeight: 0 }}>✕</button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* suggest from meetings/email/chats */}
        <button onClick={suggest} disabled={suggesting}
          style={{
            display: 'flex', alignItems: 'center', gap: 8, width: '100%', justifyContent: 'center',
            height: 38, marginBottom: 14, borderRadius: 10, cursor: suggesting ? 'default' : 'pointer',
            border: '1px dashed var(--os-accent)', background: 'var(--os-accent-soft)',
            color: 'var(--os-accent)', fontSize: 13, fontWeight: 700,
          }}>
          ✨ {suggesting ? 'Looking through your meetings, email & chats…' : 'Suggest tasks for me'}
        </button>

        {suggestions.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-3)', margin: '0 2px 8px', textTransform: 'uppercase', letterSpacing: 0.3 }}>
              Suggested
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {suggestions.map((s) => (
                <div key={s.text} style={{
                  display: 'flex', alignItems: 'center', gap: 10, padding: '10px 12px',
                  background: 'var(--os-accent-soft)', border: '1px solid var(--glass-border)', borderRadius: 12,
                }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 14, color: 'var(--ink)' }}>{s.text}</div>
                    {s.source && <div style={{ fontSize: 11, color: 'var(--ink-3)' }}>{s.source}</div>}
                  </div>
                  <button onClick={() => acceptSuggestion(s)} title="Add to list"
                    style={{ height: 30, padding: '0 12px', borderRadius: 8, border: 'none', cursor: 'pointer',
                      background: 'var(--os-accent)', color: '#fff', fontSize: 12.5, fontWeight: 700, flexShrink: 0 }}>
                    + Add
                  </button>
                  <button onClick={() => dismissSuggestion(s)} title="Dismiss"
                    style={{ width: 28, height: 28, borderRadius: 7, cursor: 'pointer', flexShrink: 0,
                      border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 13, lineHeight: 0 }}>✕</button>
                </div>
              ))}
            </div>
          </div>
        )}

        {loading && tasks.length === 0 && <div style={{ color: 'var(--ink-3)', fontSize: 13 }}>Loading…</div>}

        {/* open tasks — split into Business and Private */}
        {openTasks.length === 0 && !loading && (
          <div style={{ color: 'var(--ink-3)', fontSize: 13, marginBottom: 10 }}>
            Nothing to do 🎉 — add something above, or just tell JARVIS "remind me to…".
          </div>
        )}
        {openTasks.length > 0 && (
          <>
            {section('💼 Business', businessOpen)}
            {section('🔒 Private', privateOpen)}
          </>
        )}

        {/* standalone reminders (created via chat, not tied to a task) */}
        {reminders.length > 0 && (
          <div style={{ marginTop: 6, marginBottom: 14 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-3)', margin: '0 2px 8px', textTransform: 'uppercase', letterSpacing: 0.3 }}>
              ⏰ Reminders ({reminders.length})
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {reminders.map((r) => (
                <div key={r.id} style={{
                  display: 'flex', alignItems: 'center', gap: 10, padding: '11px 14px',
                  background: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12,
                }}>
                  <span style={{ flex: 1, minWidth: 0, fontSize: 14, color: 'var(--ink)' }}>{r.message}</span>
                  <RemindControl task={{ id: r.id, remind_at: r.fire_at }}
                    onSet={(id, at) => (at ? rescheduleReminder(id, at) : deleteReminder(id))} />
                  <button onClick={() => deleteReminder(r.id)} title="Delete reminder"
                    style={{ width: 26, height: 26, borderRadius: 7, cursor: 'pointer', flexShrink: 0,
                      border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 13, lineHeight: 0 }}>✕</button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* done */}
        {doneTasks.length > 0 && (
          <>
            <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-3)', margin: '20px 2px 8px', textTransform: 'uppercase', letterSpacing: 0.3 }}>
              Done ({doneTasks.length})
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {doneTasks.map((t) => (
                <div key={t.id} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '9px 14px', opacity: 0.7 }}>
                  <button onClick={() => reopen(t.id)} title="Reopen"
                    style={{ width: 22, height: 22, borderRadius: 6, flexShrink: 0, cursor: 'pointer', border: 'none',
                      background: 'var(--os-accent)', color: '#fff', fontSize: 13, lineHeight: 0 }}>✓</button>
                  <span style={{ flex: 1, minWidth: 0, fontSize: 14, color: 'var(--ink-3)', textDecoration: 'line-through' }}>{t.text}</span>
                  <button onClick={() => del(t.id)} title="Delete"
                    style={{ width: 26, height: 26, borderRadius: 7, cursor: 'pointer', flexShrink: 0,
                      border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 13, lineHeight: 0 }}>✕</button>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </SlideOver>
  );
}

/** Inline reminder time for a task: shows the time as a chip, click to edit with
 *  a native datetime picker, Save/Clear. Fires a desktop + Telegram alert then. */
function RemindControl({ task, onSet }) {
  const [editing, setEditing] = useState(false);
  const [val, setVal] = useState('');
  useEffect(() => { setVal(task.remind_at ? task.remind_at.slice(0, 16) : ''); }, [task.remind_at]);

  const fmt = (iso) => {
    try {
      return new Date(iso).toLocaleString([], { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
    } catch { return iso; }
  };

  if (!editing) {
    return task.remind_at ? (
      <button onClick={() => setEditing(true)} title="Edit reminder"
        style={{ height: 26, padding: '0 9px', borderRadius: 7, cursor: 'pointer', flexShrink: 0,
          border: '1px solid var(--os-accent)', background: 'var(--os-accent-soft)', color: 'var(--os-accent)', fontSize: 11, fontWeight: 700 }}>
        ⏰ {fmt(task.remind_at)}
      </button>
    ) : (
      <button onClick={() => setEditing(true)} title="Add a reminder time"
        style={{ width: 26, height: 26, borderRadius: 7, cursor: 'pointer', flexShrink: 0, lineHeight: 0,
          border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 13 }}>⏰</button>
    );
  }
  return (
    <span style={{ display: 'flex', alignItems: 'center', gap: 4, flexShrink: 0 }}>
      <input type="datetime-local" value={val} onChange={(e) => setVal(e.target.value)}
        style={{ height: 28, borderRadius: 7, border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
          color: 'var(--ink)', fontSize: 12, padding: '0 6px' }} />
      <button onClick={() => { onSet(task.id, val || null); setEditing(false); }} title="Save reminder"
        style={{ height: 28, padding: '0 10px', borderRadius: 7, border: 'none', cursor: 'pointer',
          background: 'var(--os-accent)', color: '#fff', fontSize: 12, fontWeight: 700 }}>Save</button>
      {task.remind_at && (
        <button onClick={() => { onSet(task.id, null); setEditing(false); }} title="Remove reminder"
          style={{ height: 28, padding: '0 8px', borderRadius: 7, cursor: 'pointer',
            border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 12 }}>Clear</button>
      )}
      <button onClick={() => setEditing(false)} title="Cancel"
        style={{ width: 26, height: 28, borderRadius: 7, cursor: 'pointer',
          border: '1px solid var(--glass-border)', background: 'var(--glass)', color: 'var(--ink-3)', fontSize: 12, lineHeight: 0 }}>✕</button>
    </span>
  );
}

function CheckIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 11l3 3L22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
    </svg>
  );
}
