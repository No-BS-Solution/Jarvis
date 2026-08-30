import React, { useEffect, useState } from 'react';
import Button from '../shared/Button';
import { api } from '../../api';
import { useAppStore } from '../../store/appStore';

/**
 * Settings → Fine-tune JARVIS. A free-text box whose contents are appended to
 * the system prompt with the highest priority, so the user can adjust JARVIS's
 * behaviour themselves without touching code.
 */
export default function CustomInstructions() {
  const setToast = useAppStore((s) => s.setToast);
  const [text, setText] = useState('');
  const [placeholder, setPlaceholder] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getInstructions()
      .then((r) => { setText(r.text || ''); setPlaceholder(r.placeholder || ''); })
      .catch(() => {})
      .finally(() => setLoaded(true));
  }, []);

  const save = async () => {
    setSaving(true);
    try {
      await api.setInstructions(text);
      setDirty(false);
      setToast({ text: 'Instructions saved — JARVIS will follow them from your next message ✓', tone: 'ok' });
    } catch {
      setToast({ text: 'Could not save instructions', tone: 'error' });
    } finally { setSaving(false); }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
        <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--ink)' }}>Fine-tune JARVIS</div>
        <div style={{ fontSize: 12, color: 'var(--ink-3)', flex: 1 }}>
          Your own instructions, always applied on top of the defaults.
        </div>
        {dirty && <span style={{ fontSize: 11, color: 'var(--warn, #d9822b)', fontWeight: 700 }}>Unsaved</span>}
      </div>
      <textarea
        value={text}
        disabled={!loaded}
        placeholder={placeholder}
        onChange={(e) => { setText(e.target.value); setDirty(true); }}
        style={{
          minHeight: 150, resize: 'vertical', padding: 14, borderRadius: 12, fontSize: 13.5, lineHeight: 1.6,
          border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
          color: 'var(--ink)', outline: 'none', fontFamily: 'var(--font-mono)',
        }}
      />
      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
        <Button variant="primary" onClick={save} disabled={saving || !dirty}>{saving ? 'Saving…' : 'Save instructions'}</Button>
      </div>
    </div>
  );
}
