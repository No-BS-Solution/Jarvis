import React from 'react';
import { useAppStore } from '../../store/appStore';
import { useSkills } from '../../hooks/useSkills';
import { api } from '../../api';
import WorkerCard from '../workers/WorkerCard';
import Button from '../shared/Button';
import { Plus, Gear, Doc, Bolt } from '../shared/Icons';

const label = {
  fontSize: 10, fontWeight: 600, letterSpacing: '0.08em',
  textTransform: 'uppercase', color: 'var(--text-dim)',
};

export default function Sidebar() {
  const workers = useAppStore((s) => s.workers);
  const selectedWorkerId = useAppStore((s) => s.selectedWorkerId);
  const selectWorker = useAppStore((s) => s.selectWorker);
  const setViewMode = useAppStore((s) => s.setViewMode);
  const setSettingsOpen = useAppStore((s) => s.setSettingsOpen);
  const setNotesOpen = useAppStore((s) => s.setNotesOpen);
  const selectedSkillId = useAppStore((s) => s.selectedSkillId);
  const selectSkill = useAppStore((s) => s.selectSkill);
  const startTeaching = useAppStore((s) => s.startTeaching);

  // The apprentice = the selected worker, or the first one.
  const apprentice = workers.find((w) => w.id === selectedWorkerId) || workers[0] || null;
  const { skills } = useSkills(apprentice?.id);

  const teachNewSkill = async () => {
    if (!apprentice) return;
    try {
      await api.startTeaching(apprentice.id);
      startTeaching(apprentice.id);
    } catch (e) { console.error(e); }
  };

  const [recording, setRecording] = React.useState(false);
  const [processing, setProcessing] = React.useState(false);
  React.useEffect(() => {
    api.meetingStatus().then((r) => setRecording(!!r.recording)).catch(() => {});
  }, []);

  const toggleRecord = async () => {
    if (processing) return;
    if (!recording) {
      const r = await api.startMeeting().catch(() => ({ ok: false }));
      if (r.ok) setRecording(true);
      else alert('Could not start meeting capture (no audio input).');
    } else {
      setProcessing(true);
      setRecording(false);
      try {
        const r = await api.stopMeeting();
        const m = r.meeting || {};
        alert(`Meeting captured: ${m.title || 'Meeting'}\n\n${(m.summary || '').slice(0, 400)}`);
      } catch (e) {
        alert('Failed to process meeting.');
      } finally {
        setProcessing(false);
      }
    }
  };

  return (
    <aside
      style={{
        width: 'var(--sidebar-w)', flexShrink: 0, height: '100%',
        display: 'flex', flexDirection: 'column',
        background: 'var(--bg-base)', borderRight: '1px solid var(--border-subtle)',
      }}
    >
      {/* Top: wordmark */}
      <div style={{ padding: '16px 14px 10px', display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ width: 14, height: 14, borderRadius: 4, background: 'var(--accent)' }} />
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-dim)' }}>
            JARVIS OS
          </span>
        </div>
      </div>

      {/* Apprentice card */}
      <div style={{ padding: '0 8px 6px' }}>
        <div style={{ ...label, padding: '6px 6px 8px' }}>Apprentice</div>
        {!apprentice && (
          <div style={{ padding: '8px', fontSize: 12, color: 'var(--text-dim)' }}>Setting up…</div>
        )}
        {apprentice && (
          <WorkerCard
            worker={apprentice}
            selected={apprentice.id === selectedWorkerId}
            onClick={() => selectWorker(apprentice.id)}
          />
        )}
      </div>

      {/* Skills library */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '6px 8px' }}>
        <div style={{ ...label, padding: '6px 6px 8px' }}>Skills</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {skills.map((sk) => {
            const active = sk.id === selectedSkillId;
            return (
              <button
                key={sk.id}
                onClick={() => { if (apprentice) selectWorker(apprentice.id); selectSkill(sk.id); }}
                style={{
                  display: 'flex', alignItems: 'center', gap: 8, width: '100%',
                  padding: '8px 10px', border: 'none', borderRadius: 'var(--radius-sm)',
                  cursor: 'pointer', textAlign: 'left',
                  background: active ? 'var(--accent-dim)' : 'transparent',
                  color: active ? 'var(--accent)' : 'var(--text-secondary)',
                }}
              >
                <Bolt size={13} />
                <span style={{
                  fontSize: 12, fontWeight: active ? 600 : 500, minWidth: 0, flex: 1,
                  whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                }}>
                  {sk.name}
                </span>
              </button>
            );
          })}
        </div>
        <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
          <Button variant="ghost" fullWidth icon={<Plus size={14} />} onClick={teachNewSkill}>
            Teach new skill
          </Button>
          <Button
            variant={recording ? 'danger' : 'ghost'}
            fullWidth
            onClick={toggleRecord}
            disabled={processing}
          >
            {processing ? 'Processing…' : recording ? '● Stop & Save Meeting' : 'Record Meeting'}
          </Button>
        </div>
      </div>

      {/* Bottom nav */}
      <div style={{ borderTop: '1px solid var(--border-subtle)', padding: 8 }}>
        <NavItem icon={<Doc size={15} />} label="Notes & Action Plans" onClick={() => setNotesOpen(true)} />
        <NavItem icon={<Gear size={15} />} label="Settings" onClick={() => setSettingsOpen(true)} />
        <NavItem
          icon={<Doc size={15} />}
          label="Documentation"
          onClick={() => window.open('https://github.com/SekeNikola/Jarvis#readme', '_blank')}
        />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 8px 4px' }}>
          <span style={{
            width: 24, height: 24, borderRadius: '50%',
            background: 'var(--bg-elevated)', border: '1px solid var(--border-default)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 11, color: 'var(--text-secondary)',
          }}>N</span>
          <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>You</span>
        </div>
      </div>
    </aside>
  );
}

function NavItem({ icon, label, onClick }) {
  const [hover, setHover] = React.useState(false);
  return (
    <button
      onClick={onClick}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        display: 'flex', alignItems: 'center', gap: 10,
        width: '100%', height: 32, padding: '0 8px',
        border: 'none', borderRadius: 'var(--radius-sm)', cursor: 'pointer',
        background: hover ? 'var(--bg-hover)' : 'transparent',
        color: 'var(--text-secondary)', fontSize: 12,
        transition: 'background var(--duration-fast) var(--ease-ui)',
      }}
    >
      {icon}
      {label}
    </button>
  );
}
