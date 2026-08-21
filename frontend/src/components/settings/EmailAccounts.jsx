import React, { useEffect, useState } from 'react';
import { api } from '../../api';

/**
 * Manage the IMAP mailboxes JARVIS reads. Add multiple accounts, test the
 * connection, toggle/remove them. Passwords are sent once and stored encrypted;
 * they are never returned to the UI.
 */
export default function EmailAccounts() {
  const [accounts, setAccounts] = useState([]);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({ label: '', username: '', host: 'imap.gmail.com', password: '' });
  const [testMsg, setTestMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = () => api.listEmailAccounts().then((r) => setAccounts(r.accounts || [])).catch(() => {});
  useEffect(() => { load(); }, []);

  const reset = () => { setForm({ label: '', username: '', host: 'imap.gmail.com', password: '' }); setTestMsg(null); };

  const test = async () => {
    setBusy(true); setTestMsg(null);
    try { setTestMsg(await api.testEmailAccount(form)); }
    catch (e) { setTestMsg({ ok: false, message: String(e.message || e) }); }
    finally { setBusy(false); }
  };

  const save = async () => {
    if (!form.username.trim()) { setTestMsg({ ok: false, message: 'Enter an email address.' }); return; }
    setBusy(true);
    try {
      await api.addEmailAccount(form);
      await load();
      setAdding(false); reset();
    } catch (e) { setTestMsg({ ok: false, message: String(e.message || e) }); }
    finally { setBusy(false); }
  };

  const remove = async (id) => { await api.deleteEmailAccount(id).catch(() => {}); load(); };
  const toggle = async (a) => { await api.patchEmailAccount(a.id, !a.active).catch(() => {}); load(); };

  const inputStyle = {
    height: 34, padding: '0 10px', borderRadius: 8, border: '1px solid var(--glass-border)',
    background: 'rgba(255,255,255,0.95)', color: 'var(--ink)', fontSize: 13, outline: 'none', width: '100%',
  };

  return (
    <div style={{ marginTop: 22 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8 }}>
        <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--ink)' }}>Email accounts</div>
        <span style={{ flex: 1 }} />
        {!adding && (
          <button onClick={() => { setAdding(true); reset(); }} style={{
            display: 'flex', alignItems: 'center', gap: 6, height: 30, padding: '0 12px', borderRadius: 999,
            border: 'none', cursor: 'pointer', background: 'var(--os-accent)', color: '#fff',
            fontSize: 12.5, fontWeight: 700,
          }}>+ Add account</button>
        )}
      </div>
      <div style={{ fontSize: 12, color: 'var(--ink-3)', marginBottom: 12 }}>
        Connect your inboxes so JARVIS reads unread mail across all of them — no screenshots.
        Gmail needs a 16-char <strong>App Password</strong> (2-Step Verification on), not your normal password.
      </div>

      {/* existing accounts */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {accounts.length === 0 && !adding && (
          <div style={{ fontSize: 13, color: 'var(--ink-3)', padding: '10px 0' }}>No accounts yet.</div>
        )}
        {accounts.map((a) => (
          <div key={a.id} style={{
            display: 'flex', alignItems: 'center', gap: 12, padding: '10px 14px',
            background: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12,
            opacity: a.active ? 1 : 0.55,
          }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--ink)' }}>
                {a.label} <span style={{ fontWeight: 400, color: 'var(--ink-3)' }}>· {a.username}</span>
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--ink-3)' }}>{a.host}</div>
            </div>
            <button onClick={() => toggle(a)} title={a.active ? 'Active — click to pause' : 'Paused — click to activate'}
              style={{ height: 28, padding: '0 10px', borderRadius: 999, cursor: 'pointer',
                border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
                color: a.active ? 'var(--ok)' : 'var(--ink-3)', fontSize: 11.5, fontWeight: 700 }}>
              {a.active ? 'Active' : 'Paused'}
            </button>
            <button onClick={() => remove(a.id)} title="Remove"
              style={{ height: 28, width: 28, borderRadius: 8, cursor: 'pointer', border: '1px solid var(--glass-border)',
                background: 'rgba(255,255,255,0.9)', color: '#e5484d', fontSize: 15, fontWeight: 700, lineHeight: 1 }}>
              ×
            </button>
          </div>
        ))}
      </div>

      {/* add form */}
      {adding && (
        <div style={{
          marginTop: 10, padding: 14, borderRadius: 12,
          background: 'var(--glass-strong)', border: '1px solid var(--glass-border)',
          display: 'flex', flexDirection: 'column', gap: 10,
        }}>
          <div style={{ display: 'flex', gap: 10 }}>
            <input style={inputStyle} placeholder="Label (e.g. Personal)" value={form.label}
              onChange={(e) => setForm({ ...form, label: e.target.value })} />
            <input style={inputStyle} placeholder="Email address" value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })} />
          </div>
          <div style={{ display: 'flex', gap: 10 }}>
            <input style={inputStyle} placeholder="IMAP host" value={form.host}
              onChange={(e) => setForm({ ...form, host: e.target.value })} />
            <input style={inputStyle} type="password" placeholder="App password" value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </div>
          {testMsg && (
            <div style={{ fontSize: 12, fontWeight: 600, color: testMsg.ok ? 'var(--ok)' : '#e5484d' }}>
              {testMsg.ok ? '✓ ' : '✕ '}{testMsg.message}
            </div>
          )}
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button onClick={() => { setAdding(false); reset(); }} disabled={busy} style={{
              height: 32, padding: '0 14px', borderRadius: 8, cursor: 'pointer',
              border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)', color: 'var(--ink-2)', fontSize: 13 }}>
              Cancel
            </button>
            <button onClick={test} disabled={busy} style={{
              height: 32, padding: '0 14px', borderRadius: 8, cursor: 'pointer',
              border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)', color: 'var(--ink)', fontSize: 13, fontWeight: 600 }}>
              {busy ? 'Testing…' : 'Test'}
            </button>
            <button onClick={save} disabled={busy} style={{
              height: 32, padding: '0 16px', borderRadius: 8, cursor: 'pointer', border: 'none',
              background: 'var(--os-accent)', color: '#fff', fontSize: 13, fontWeight: 700 }}>
              Save
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
