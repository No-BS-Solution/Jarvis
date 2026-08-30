import React, { useEffect, useState } from 'react';
import { api } from '../../api';
import { useAppStore } from '../../store/appStore';

/**
 * One-tap meeting capture — lives in the left icon rail. Records audio, then on
 * stop it's transcribed (Whisper) + summarised (Claude) into a note with action
 * items. Renders as a 40×40 circle to match the other rail icons: a red record
 * dot when idle, a pulsing stop-square while recording.
 */
export default function MeetingCapture() {
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const setToast = useAppStore((s) => s.setToast);
  const setNotesOpen = useAppStore((s) => s.setNotesOpen);

  useEffect(() => {
    api.meetingStatus().then((r) => setRecording(!!r?.recording)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!recording) { setElapsed(0); return; }
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [recording]);

  const mmss = `${String(Math.floor(elapsed / 60)).padStart(2, '0')}:${String(elapsed % 60).padStart(2, '0')}`;

  const start = async () => {
    setBusy(true);
    try {
      const r = await api.startMeeting();
      if (r && r.ok === false) setToast({ text: r.error || 'Could not start recording', tone: 'error' });
      else { setRecording(true); setToast({ text: 'Recording meeting…', tone: 'ok' }); }
    } catch { setToast({ text: 'Could not start recording', tone: 'error' }); }
    finally { setBusy(false); }
  };

  const stop = async () => {
    setBusy(true);
    setToast({ text: 'Transcribing & summarising…', tone: 'ok' });
    try {
      const r = await api.stopMeeting();
      setRecording(false);
      setToast({ text: `Captured: ${r?.meeting?.title || 'Meeting'} ✓`, tone: 'ok' });
      setNotesOpen(true);
    } catch { setRecording(false); setToast({ text: 'Capture failed while processing audio', tone: 'error' }); }
    finally { setBusy(false); }
  };

  return (
    <button
      onClick={recording ? stop : start}
      disabled={busy}
      title={recording ? `Stop & summarise · ${mmss}` : 'Capture a meeting (Teams/Zoom/in-person)'}
      className="glass-hoverable"
      style={{
        width: 40, height: 40, borderRadius: '50%', lineHeight: 0,
        cursor: busy ? 'default' : 'pointer',
        color: recording ? '#fff' : '#e5484d',
        border: recording ? 'none' : '1px solid var(--glass-border)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: recording ? '#e5484d' : 'var(--glass-strong)',
        backdropFilter: recording ? 'none' : 'blur(14px)',
        WebkitBackdropFilter: recording ? 'none' : 'blur(14px)',
        boxShadow: recording ? '0 0 0 2px rgba(229,72,77,0.55)' : 'var(--glass-shadow)',
        opacity: busy ? 0.6 : 1,
        animation: recording ? 'runPulse 1.4s ease-in-out infinite' : 'none',
      }}
    >
      {recording ? (
        <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" /></svg>
      ) : (
        // mic icon
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0" /><line x1="12" y1="18" x2="12" y2="21" />
        </svg>
      )}
    </button>
  );
}
