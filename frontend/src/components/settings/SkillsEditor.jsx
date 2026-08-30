import React, { useEffect, useState } from 'react';
import Button from '../shared/Button';
import { api } from '../../api';
import { useAppStore } from '../../store/appStore';

/**
 * Settings → Skills. View and edit the built-in behavioural instructions that
 * drive JARVIS (agenda, start-day, email, auth walls, UI automation, …). Each
 * skill can be edited and saved, or reset back to its default. Edits take effect
 * on your next message — no code change, no restart.
 */
export default function SkillsEditor() {
  const setToast = useAppStore((s) => s.setToast);
  const [skills, setSkills] = useState([]);
  const [openKey, setOpenKey] = useState(null);
  const [drafts, setDrafts] = useState({});   // key → edited text
  const [busy, setBusy] = useState('');
  const [loaded, setLoaded] = useState(false);

  const load = () => api.listSkills()
    .then((r) => { setSkills(r.skills || []); })
    .catch(() => {})
    .finally(() => setLoaded(true));

  useEffect(() => { load(); }, []);

  const draftFor = (s) => (drafts[s.key] !== undefined ? drafts[s.key] : s.text);
  const isDirty = (s) => drafts[s.key] !== undefined && drafts[s.key] !== s.text;

  const save = async (s) => {
    setBusy(s.key);
    try {
      await api.setSkill(s.key, draftFor(s));
      await load();
      setDrafts((d) => { const n = { ...d }; delete n[s.key]; return n; });
      setToast({ text: `Saved “${s.label}” ✓ — active on your next message.`, tone: 'ok' });
    } catch { setToast({ text: 'Could not save skill', tone: 'error' }); }
    finally { setBusy(''); }
  };

  const reset = async (s) => {
    if (!window.confirm(`Reset “${s.label}” to its default text? Your edits will be lost.`)) return;
    setBusy(s.key);
    try {
      await api.resetSkill(s.key);
      await load();
      setDrafts((d) => { const n = { ...d }; delete n[s.key]; return n; });
      setToast({ text: `“${s.label}” reset to default ✓`, tone: 'ok' });
    } catch { setToast({ text: 'Could not reset skill', tone: 'error' }); }
    finally { setBusy(''); }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div>
        <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--ink)' }}>Skills</div>
        <div style={{ fontSize: 12, color: 'var(--ink-3)', marginTop: 2 }}>
          The actual instructions behind each routine. Edit one and it takes effect on your next message.
          Use <b>Fine-tune JARVIS</b> above for extra rules; use this to change how a specific skill works.
        </div>
      </div>

      {!loaded && <div style={{ color: 'var(--ink-3)', fontSize: 12 }}>Loading…</div>}

      {skills.map((s) => {
        const open = openKey === s.key;
        return (
          <div key={s.key} style={{
            border: '1px solid var(--glass-border)', borderRadius: 12, overflow: 'hidden',
            background: 'var(--glass-strong)',
          }}>
            <button onClick={() => setOpenKey(open ? null : s.key)} className="glass-hoverable"
              style={{
                width: '100%', textAlign: 'left', padding: '12px 14px', cursor: 'pointer',
                border: 'none', background: 'transparent', display: 'flex', alignItems: 'center', gap: 10,
              }}>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13.5, fontWeight: 600, color: 'var(--ink)' }}>
                  {s.label}
                  {s.overridden && <span style={{ marginLeft: 8, fontSize: 10.5, fontWeight: 700, color: 'var(--os-accent)',
                    background: 'var(--os-accent-soft)', padding: '2px 7px', borderRadius: 999 }}>edited</span>}
                </div>
                <div style={{ fontSize: 11.5, color: 'var(--ink-3)', marginTop: 2 }}>{s.description}</div>
              </div>
              <span style={{ color: 'var(--ink-3)', fontSize: 13 }}>{open ? '▴' : '▾'}</span>
            </button>

            {open && (
              <div style={{ padding: '0 14px 14px', display: 'flex', flexDirection: 'column', gap: 10 }}>
                <textarea
                  value={draftFor(s)}
                  onChange={(e) => setDrafts((d) => ({ ...d, [s.key]: e.target.value }))}
                  style={{
                    minHeight: 200, resize: 'vertical', padding: 12, borderRadius: 10, fontSize: 12.5, lineHeight: 1.55,
                    border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.92)',
                    color: 'var(--ink)', outline: 'none', fontFamily: 'var(--font-mono)', whiteSpace: 'pre-wrap',
                  }}
                />
                <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                  {isDirty(s) && <span style={{ fontSize: 11, color: 'var(--warn, #d9822b)', fontWeight: 700 }}>Unsaved</span>}
                  <span style={{ flex: 1 }} />
                  <Button variant="ghost" size="sm" onClick={() => reset(s)}
                    disabled={busy === s.key || !s.overridden}>Reset to default</Button>
                  <Button variant="primary" size="sm" onClick={() => save(s)}
                    disabled={busy === s.key || !isDirty(s)}>{busy === s.key ? 'Saving…' : 'Save'}</Button>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
