import React, { useEffect, useState } from 'react';
import { api } from '../../api';
import { useAppStore } from '../../store/appStore';

/**
 * One-tap meeting capture — like the Flow app. Records system/mic audio, then on
 * stop it's transcribed (Whisper) + summarised (Claude) into a note with action
 * items. Reflects the real backend recording state (survives reloads).
 */
export default function MeetingCapture() {
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const setToast = useAppStore((s) => s.setToast);
  const setNotesOpen = useAppStore((s) => s.setNotesOpen);

  // Sync with the backend (in case a capture is already running).
  useEffect(() => {
    api.meetingStatus().then((r) => setRecording(!!r?.recording)).catch(() => {});
  }, []);

  // Tick the elapsed timer while recording.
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
      if (r && r.ok === false) {
        setToast({ text: r.error || 'Could not start recording', tone: 'error' });
      } else {
        setRecording(true);
        setToast({ text: 'Recording meeting…', tone: 'ok' });
      }
    } catch (e) {
      setToast({ text: 'Could not start recording', tone: 'error' });
    } finally { setBusy(false); }
  };

  const stop = async () => {
    setBusy(true);
    setToast({ text: 'Transcribing & summarising…', tone: 'ok' });
    try {
      const r = await api.stopMeeting();
      setRecording(false);
      const title = r?.meeting?.title || 'Meeting';
      setToast({ text: `Captured: ${title} ✓`, tone: 'ok' });
      setNotesOpen(true); // show the freshly saved summary + action items
    } catch (e) {
      setRecording(false);
      setToast({ text: 'Capture failed while processing audio', tone: 'error' });
    } finally { setBusy(false); }
  };

  return (
    <button
      onClick={recording ? stop : start}
      disabled={busy}
      title={recording ? 'Stop & summarise the meeting' : 'Capture a meeting (Teams/Zoom/in-person)'}
      className="glass-hoverable"
      style={{
        position: 'fixed', top: 16, right: 16, zIndex: 1500,
        display: 'flex', alignItems: 'center', gap: 9, height: 38, padding: '0 16px',
        borderRadius: 999, border: '1px solid var(--glass-border)', cursor: busy ? 'default' : 'pointer',
        background: recording ? 'rgba(229,72,77,0.14)' : 'var(--glass-strong)',
        color: recording ? '#e5484d' : 'var(--ink)', fontSize: 13, fontWeight: 700,
        boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)', WebkitBackdropFilter: 'blur(24px)',
        opacity: busy ? 0.7 : 1,
      }}
    >
      <span style={{
        width: 11, height: 11, borderRadius: recording ? 2 : '50%',
        background: '#e5484d',
        animation: recording ? 'runPulse 1.3s ease-in-out infinite' : 'none',
      }} />
      {busy ? 'Working…' : recording ? `Stop · ${mmss}` : 'Capture meeting'}
    </button>
  );
}
