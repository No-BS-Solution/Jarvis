import React, { useEffect, useState } from 'react';
import SlideOver from '../os/SlideOver';
import { Gear } from '../shared/Icons';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';
import EmailAccounts from './EmailAccounts';
import WallpaperPicker from './WallpaperPicker';
import CustomInstructions from './CustomInstructions';
import SkillsEditor from './SkillsEditor';
import BackupPanel from './BackupPanel';

function Divider() {
  return <div style={{ height: 1, background: 'var(--glass-border)', margin: '6px 0' }} />;
}

/**
 * Working settings — default-app preferences. Slides in full-width from the left.
 * Reads the schema + current values and saves each change immediately.
 */
export default function SettingsPanel() {
  const open = useAppStore((s) => s.settingsOpen);
  const setOpen = useAppStore((s) => s.setSettingsOpen);
  const [schema, setSchema] = useState({});
  const [prefs, setPrefs] = useState({});
  const [savedKey, setSavedKey] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    Promise.all([api.getPreferencesSchema(), api.getPreferences()])
      .then(([s, p]) => { setSchema(s.schema || {}); setPrefs(p.preferences || {}); })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [open]);

  const change = async (key, value) => {
    setPrefs((p) => ({ ...p, [key]: value }));
    try {
      await api.setPreferences({ [key]: value });
      setSavedKey(key);
      setTimeout(() => setSavedKey(null), 1200);
    } catch (e) { console.error(e); }
  };

  return (
    <SlideOver open={open} onClose={() => setOpen(false)} title="Settings"
      icon={<span style={{ color: 'var(--os-accent)', display: 'flex' }}><Gear size={20} /></span>}>
      <div style={{ maxWidth: 560, margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ fontSize: 13, color: 'var(--ink-3)', marginBottom: 4 }}>
          Default apps the apprentice uses. Changes save automatically.
        </div>
        {loading && <div style={{ color: 'var(--ink-3)' }}>Loading…</div>}
        {Object.entries(schema).map(([key, def]) => (
          <div key={key} style={{
            display: 'flex', alignItems: 'center', gap: 12, padding: '12px 14px',
            background: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12,
          }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--ink)' }}>{def.label || key}</div>
              <div style={{ fontSize: 12, color: 'var(--ink-3)' }}>{def.description}</div>
            </div>
            {savedKey === key && <span style={{ fontSize: 11, color: 'var(--ok)', fontWeight: 700 }}>Saved ✓</span>}
            <select
              value={prefs[key] || def.default}
              onChange={(e) => change(key, e.target.value)}
              style={{
                minWidth: 170, height: 36, padding: '0 10px', borderRadius: 9,
                border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
                color: 'var(--ink)', fontSize: 13, cursor: 'pointer', outline: 'none',
              }}>
              {(def.options || []).map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </div>
        ))}

        <WallpaperPicker />

        <EmailAccounts />

        <Divider />
        <CustomInstructions />

        <Divider />
        <SkillsEditor />

        <Divider />
        <BackupPanel />
      </div>
    </SlideOver>
  );
}
