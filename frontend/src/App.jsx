import React, { useEffect } from 'react';
import { useAppStore } from './store/appStore';
import { loadSavedWallpaper } from './design/wallpapers';
import { useWorkers } from './hooks/useWorkers';
import { useApprentice } from './hooks/useApprentice';
import { useDashboardSocket } from './hooks/useDashboardSocket';
import IconRail from './components/os/IconRail';
import TopBar from './components/os/TopBar';
import WorkflowProposal from './components/os/WorkflowProposal';
import ChatDock from './components/os/ChatDock';
import FleetIndicator from './components/os/FleetIndicator';
import ChatHistoryPanel from './components/os/ChatHistoryPanel';
import TasksPanel from './components/os/TasksPanel';
import MeetingRecordPrompt from './components/os/MeetingRecordPrompt';
import TeachingOverlay from './components/workflows/TeachingOverlay';
import AmbiguityModal from './components/monitoring/AmbiguityModal';
import ApprovalModal from './components/monitoring/ApprovalModal';
import NotesPanel from './components/notes/NotesPanel';
import SettingsPanel from './components/settings/SettingsPanel';
import Interview from './components/apprentice/Interview';
import MiniWidget from './components/os/MiniWidget';

// The floating Flow-style quick bar runs in its own frameless window, opened
// with ?mini=1. It shares nothing with the full desktop shell below.
const IS_MINI = typeof window !== 'undefined'
  && new URLSearchParams(window.location.search).get('mini') === '1';

export default function App() {
  if (IS_MINI) return <MiniWidget />;
  return <DesktopApp />;
}

function DesktopApp() {
  const { refresh } = useWorkers();
  useDashboardSocket('ws://localhost:8000/ws', () => refresh());
  const { loading, apprentice, interviewDone, questions, submitInterview } = useApprentice();

  const selectedWorkerId = useAppStore((s) => s.selectedWorkerId);
  const selectWorker = useAppStore((s) => s.selectWorker);
  const toast = useAppStore((s) => s.toast);
  const setToast = useAppStore((s) => s.setToast);
  const agentControlling = useAppStore((s) => s.agentControlling);

  useEffect(() => { loadSavedWallpaper(); }, []);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast, setToast]);

  useEffect(() => {
    if (apprentice && interviewDone && !selectedWorkerId) selectWorker(apprentice.id);
  }, [apprentice, interviewDone, selectedWorkerId, selectWorker]);

  if (!loading && apprentice && !interviewDone) {
    return (
      <Interview
        questions={questions}
        onComplete={async (answers) => { await submitInterview(answers); selectWorker(apprentice.id); refresh(); }}
      />
    );
  }

  return (
    <div style={{
      position: 'relative', height: '100vh', width: '100vw', overflow: 'hidden',
      background: 'var(--wallpaper)', backgroundSize: 'cover',
    }}>
      {/* gooey filter for the icon rail */}
      <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden>
        <defs>
          <filter id="goo">
            <feGaussianBlur in="SourceGraphic" stdDeviation="6" result="blur" />
            <feColorMatrix in="blur" mode="matrix"
              values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 18 -8" result="goo" />
            <feComposite in="SourceGraphic" in2="goo" operator="atop" />
          </filter>
        </defs>
      </svg>

      {/* draggable window title bar (frameless) */}
      <TopBar />

      {/* left slide-in icon drawer (self-positioned) */}
      <IconRail />

      <ChatDock />

      {/* background-agent fleet indicator (bottom-left) */}
      <FleetIndicator />

      {/* "meeting starting — record it?" prompt */}
      <MeetingRecordPrompt />

      {/* help */}
      <button title="Help" style={{
        position: 'absolute', right: 18, bottom: 18, width: 30, height: 30, borderRadius: '50%',
        border: '1px solid var(--glass-border)', background: 'var(--glass-strong)',
        color: 'var(--ink-2)', cursor: 'pointer', fontSize: 14, boxShadow: 'var(--glass-shadow)',
      }}>?</button>

      {agentControlling && (
        <div style={{
          position: 'fixed', left: '50%', bottom: 90, transform: 'translateX(-50%)', zIndex: 1900,
          display: 'flex', alignItems: 'center', gap: 10, padding: '10px 18px',
          background: 'var(--glass-strong)', border: '1px solid var(--glass-border)',
          borderRadius: 999, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)',
          fontSize: 13, fontWeight: 600, color: 'var(--ink)', animation: 'toastIn 260ms var(--ease-ui)',
        }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%', background: 'var(--run)',
            animation: 'runPulse 1.4s ease-in-out infinite' }} />
          JARVIS is working on your desktop{agentControlling.label ? ` · ${agentControlling.label}` : ''}…
          <span style={{ color: 'var(--ink-3)', fontWeight: 500 }}>— you'll be brought back when it's done</span>
        </div>
      )}

      {toast && (
        <div style={{
          position: 'fixed', left: '50%', top: 18, transform: 'translateX(-50%)', zIndex: 2000,
          display: 'flex', alignItems: 'center', gap: 8, padding: '10px 18px',
          background: 'var(--glass-strong)', border: '1px solid var(--glass-border)',
          borderRadius: 999, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)',
          fontSize: 13, fontWeight: 600, color: 'var(--ink)', animation: 'toastIn 260ms var(--ease-ui)',
        }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%',
            background: toast.tone === 'error' ? '#e5484d' : 'var(--ok)' }} />
          {toast.text}
        </div>
      )}

      <TeachingOverlay onSaved={() => refresh()} />
      <AmbiguityModal />
      <ApprovalModal />
      <WorkflowProposal />
      <NotesPanel />
      <SettingsPanel />
      <ChatHistoryPanel />
      <TasksPanel />
    </div>
  );
}
