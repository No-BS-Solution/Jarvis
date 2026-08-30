import React, { useEffect, useRef, useState } from 'react';
import Button from '../shared/Button';
import { api, API_BASE } from '../../api';
import { useAppStore } from '../../store/appStore';

/**
 * Settings → Backup & Restore. Bundles chats, notes, tasks, learned skills &
 * memory, preferences and instructions so you can reinstall Windows and pick up
 * on a new machine. Local .zip always works; Supabase adds one-click cloud sync.
 */
export default function BackupPanel() {
  const setToast = useAppStore((s) => s.setToast);
  const fileRef = useRef(null);
  const [supa, setSupa] = useState({ url: '', username: 'johnnyblue', bucket: 'jarvis-backups', connected: false, last_backup: null });
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState('');

  useEffect(() => {
    api.getSupabase().then((s) => setSupa((prev) => ({ ...prev, ...s, username: s.username || 'johnnyblue' }))).catch(() => {});
  }, []);

  const downloadLocal = () => {
    // Let the browser/Electron save the streamed .zip.
    window.open(api.backupDownloadUrl(), '_blank');
    setToast({ text: 'Preparing your backup .zip…', tone: 'ok' });
  };

  const restoreLocal = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!window.confirm('Restore will overwrite current chats, notes, skills and settings with the backup. Continue?')) {
      e.target.value = ''; return;
    }
    setBusy('restore');
    try {
      const r = await api.restoreBackup(file);
      setToast({ text: `Restored ${r.restored} files ✓ — restart JARVIS to load them.`, tone: 'ok' });
    } catch (err) {
      setToast({ text: err.message || 'Restore failed', tone: 'error' });
    } finally { setBusy(''); e.target.value = ''; }
  };

  const saveSupabase = async () => {
    setBusy('save');
    try {
      const s = await api.setSupabase({ url: supa.url, key, username: supa.username, bucket: supa.bucket || 'jarvis-backups' });
      setSupa((prev) => ({ ...prev, ...s }));
      setKey('');
      setToast({ text: s.connected ? 'Supabase connected ✓' : 'Saved — add a URL and key to connect', tone: s.connected ? 'ok' : 'error' });
    } catch { setToast({ text: 'Could not save Supabase settings', tone: 'error' }); }
    finally { setBusy(''); }
  };

  const cloud = async (dir) => {
    setBusy(dir);
    try {
      if (dir === 'push') { const r = await api.pushSupabase(); setToast({ text: `Backed up to cloud: ${r.name} ✓`, tone: 'ok' }); setSupa((p) => ({ ...p, last_backup: { name: r.name } })); }
      else {
        if (!window.confirm('Pull the latest cloud backup and overwrite local data?')) { setBusy(''); return; }
        const r = await api.pullSupabase(); setToast({ text: `Restored ${r.restored} files from cloud ✓ — restart JARVIS.`, tone: 'ok' });
      }
    } catch (err) { setToast({ text: err.message || 'Cloud sync failed', tone: 'error' }); }
    finally { setBusy(''); }
  };

  const inp = {
    height: 36, padding: '0 10px', borderRadius: 9, width: '100%',
    border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
    color: 'var(--ink)', fontSize: 13, outline: 'none',
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div>
        <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--ink)' }}>Backup &amp; Restore</div>
        <div style={{ fontSize: 12, color: 'var(--ink-3)', marginTop: 2 }}>
          Everything that makes JARVIS yours — chats, notes, tasks, learned skills &amp; memory, preferences and instructions.
        </div>
      </div>

      {/* Local */}
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        <Button variant="primary" onClick={downloadLocal}>⬇ Download backup (.zip)</Button>
        <Button onClick={() => fileRef.current?.click()} disabled={busy === 'restore'}>
          {busy === 'restore' ? 'Restoring…' : '⬆ Restore from .zip'}
        </Button>
        <input ref={fileRef} type="file" accept=".zip" onChange={restoreLocal} style={{ display: 'none' }} />
      </div>

      {/* Cloud (Supabase) */}
      <div style={{
        display: 'flex', flexDirection: 'column', gap: 10, padding: 14,
        background: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12,
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--ink)', flex: 1 }}>Cloud sync (Supabase)</span>
          <span style={{
            fontSize: 11, fontWeight: 700, padding: '3px 8px', borderRadius: 999,
            background: supa.connected ? 'rgba(31,169,91,0.15)' : 'rgba(120,120,130,0.15)',
            color: supa.connected ? 'var(--ok)' : 'var(--ink-3)',
          }}>{supa.connected ? 'Connected' : 'Not connected'}</span>
        </div>
        <div style={{ fontSize: 11.5, color: 'var(--ink-3)', lineHeight: 1.5 }}>
          Paste your Supabase <b>Project URL</b> and a <b>service_role API key</b> (Supabase dashboard → Project Settings → API).
          Then back up / restore from anywhere with one click.
        </div>
        <input style={inp} placeholder="Account (username)" value={supa.username}
          onChange={(e) => setSupa((p) => ({ ...p, username: e.target.value }))} />
        <input style={inp} placeholder="Project URL — https://xxxx.supabase.co" value={supa.url}
          onChange={(e) => setSupa((p) => ({ ...p, url: e.target.value }))} />
        <input style={inp} type="password" placeholder={supa.connected ? 'API key saved — type to replace' : 'service_role API key'}
          value={key} onChange={(e) => setKey(e.target.value)} />
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <Button onClick={saveSupabase} disabled={busy === 'save'}>{busy === 'save' ? 'Saving…' : 'Save connection'}</Button>
          <Button variant="primary" onClick={() => cloud('push')} disabled={!supa.connected || busy === 'push'}>
            {busy === 'push' ? 'Backing up…' : '☁ Back up now'}
          </Button>
          <Button onClick={() => cloud('pull')} disabled={!supa.connected || busy === 'pull'}>
            {busy === 'pull' ? 'Restoring…' : '⬇ Restore latest'}
          </Button>
        </div>
        {supa.last_backup?.name && (
          <div style={{ fontSize: 11, color: 'var(--ink-3)' }}>Last cloud backup: {supa.last_backup.name}</div>
        )}
      </div>
    </div>
  );
}
