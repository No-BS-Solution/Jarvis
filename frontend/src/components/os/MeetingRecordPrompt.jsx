import React, { useState } from 'react';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * "Your meeting is starting — want me to record it?" — fired by the backend when
 * a scheduled meeting begins. A non-blocking card (bottom-center); tap Record to
 * start capture (system audio + mic, works with Teams in front) or Dismiss.
 */
export default function MeetingRecordPrompt() {
  const prompt = useAppStore((s) => s.meetingRecordPrompt);
  const setPrompt = useAppStore((s) => s.setMeetingRecordPrompt);
  const setToast = useAppStore((s) => s.setToast);
  const [busy, setBusy] = useState(false);

  if (!prompt) return null;

  const record = async () => {
    setBusy(true);
    try {
      await api.startMeeting();
      setToast({ text: `Recording "${prompt.title}" 🔴`, tone: 'ok' });
    } catch {
      setToast({ text: 'Could not start recording', tone: 'error' });
    } finally {
      setBusy(false);
      setPrompt(null);
    }
  };

  return (
    <div style={{
      position: 'fixed', left: '50%', bottom: 92, transform: 'translateX(-50%)', zIndex: 2100,
      display: 'flex', alignItems: 'center', gap: 14, padding: '12px 14px 12px 18px',
      background: 'var(--glass-strong)', border: '1px solid var(--glass-border)',
      borderRadius: 16, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)',
      animation: 'toastIn 240ms var(--ease-ui)', maxWidth: 460,
    }}>
      <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#e5484d',
        animation: 'runPulse 1.4s ease-in-out infinite', flexShrink: 0 }} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--ink)' }}>
          "{prompt.title}" is starting
        </div>
        <div style={{ fontSize: 12, color: 'var(--ink-3)' }}>Want me to record it?</div>
      </div>
      <button onClick={record} disabled={busy} title="Record meeting"
        style={{
          display: 'flex', alignItems: 'center', gap: 7, height: 34, padding: '0 16px', borderRadius: 999,
          border: 'none', cursor: busy ? 'default' : 'pointer', background: '#e5484d', color: '#fff',
          fontSize: 13, fontWeight: 700, flexShrink: 0,
        }}>
        <span style={{ width: 9, height: 9, borderRadius: '50%', background: '#fff' }} /> Record
      </button>
      <button onClick={() => setPrompt(null)} title="Dismiss"
        style={{
          height: 34, padding: '0 12px', borderRadius: 999, cursor: 'pointer', flexShrink: 0,
          border: '1px solid var(--glass-border)', background: 'transparent', color: 'var(--ink-3)', fontSize: 13,
        }}>
        Not now
      </button>
    </div>
  );
}
