import React from 'react';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * Fixed recording banner shown at the top of the window while teaching mode is
 * active. Stopping calls the backend, which returns synthesized steps; those are
 * saved onto the worker's workflow.
 */
export default function TeachingOverlay({ onSaved }) {
  const teachingActive = useAppStore((s) => s.teachingActive);
  const teachingWorkerId = useAppStore((s) => s.teachingWorkerId);
  const stopTeaching = useAppStore((s) => s.stopTeaching);
  const setToast = useAppStore((s) => s.setToast);
  const [saving, setSaving] = React.useState(false);

  if (!teachingActive) return null;

  const stop = async () => {
    setSaving(true);
    try {
      const res = await api.stopTeaching(teachingWorkerId);
      const steps = res.steps || [];
      if (steps.length) {
        await api.saveWorkflow(teachingWorkerId, { steps });
        setToast({ text: `Learned a skill: ${steps.length} step${steps.length > 1 ? 's' : ''} saved ✓ — see it in the apprentice's skills.`, tone: 'ok' });
      } else {
        // Zero steps almost always means capture saw nothing — surface it instead
        // of silently "succeeding", which is what made this feel broken.
        setToast({
          text: "Nothing was captured. Do the task in normal (non-elevated) apps while REC is on — if the target app runs as administrator it blocks recording. Try again.",
          tone: 'error',
        });
      }
      onSaved?.(steps);
    } catch (e) {
      console.error('teaching stop failed', e);
      setToast({ text: 'Could not save the skill — the recorder errored. Check the backend log.', tone: 'error' });
    } finally {
      setSaving(false);
      stopTeaching();
    }
  };

  return (
    <div
      style={{
        position: 'fixed', top: 0, left: 0, right: 0, height: 40, zIndex: 9999,
        background: 'rgba(239,68,68,0.92)', color: '#fff',
        display: 'flex', alignItems: 'center', gap: 16, padding: '0 16px',
        fontSize: 13, animation: 'slideDown 200ms var(--ease-ui)',
      }}
    >
      <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700 }}>
        <span style={{
          width: 10, height: 10, borderRadius: '50%', background: '#fff',
          animation: 'blink 1s steps(2, start) infinite',
        }} />
        REC
      </span>
      <span>Shadow Mode — do the task as you normally would; I'm learning how you work.</span>
      <span style={{ flex: 1 }} />
      <button
        onClick={stop}
        disabled={saving}
        style={{
          height: 26, padding: '0 14px', border: '1px solid rgba(255,255,255,0.6)',
          borderRadius: 'var(--radius-sm)', background: 'rgba(255,255,255,0.15)',
          color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer',
        }}
      >
        {saving ? 'Synthesizing…' : 'Stop & Save'}
      </button>
    </div>
  );
}
