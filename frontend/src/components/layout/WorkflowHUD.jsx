import React, { useEffect, useState } from 'react';
import { useAppStore } from '../../store/appStore';
import { useSkills } from '../../hooks/useSkills';
import { useRunStream } from '../../hooks/useRunStream';
import { api } from '../../api';
import { scheduleLabel, relativeTime } from '../../utils';
import Button from '../shared/Button';
import Badge from '../shared/Badge';
import StepCard from '../workflows/StepCard';
import RunLog from '../monitoring/RunLog';
import { ChevronRight, Play, Stop } from '../shared/Icons';

const header = {
  fontSize: 10, fontWeight: 600, letterSpacing: '0.08em',
  textTransform: 'uppercase', color: 'var(--text-dim)',
};

export default function WorkflowHUD() {
  const worker = useAppStore((s) => s.workers.find((w) => w.id === s.selectedWorkerId) || null);
  const toggleHud = useAppStore((s) => s.toggleHud);
  const setViewMode = useAppStore((s) => s.setViewMode);
  const startTeaching = useAppStore((s) => s.startTeaching);
  const activeRunId = useAppStore((s) => s.activeRunId);
  const setActiveRunId = useAppStore((s) => s.setActiveRunId);
  const selectedSkillId = useAppStore((s) => s.selectedSkillId);
  const selectSkill = useAppStore((s) => s.selectSkill);

  const { skills } = useSkills(worker?.id);
  const skill = skills.find((sk) => sk.id === selectedSkillId) || skills[0] || null;
  const steps = skill?.steps || [];

  const { status: runStatus, stepStatus, log } = useRunStream(activeRunId);
  const [lastRun, setLastRun] = useState(null);
  const [starting, setStarting] = useState(false);

  // Default-select the first skill so the sidebar highlight and HUD agree.
  useEffect(() => {
    if (!selectedSkillId && skills.length) selectSkill(skills[0].id);
  }, [selectedSkillId, skills, selectSkill]);

  // Last run for THIS skill.
  useEffect(() => {
    if (!worker?.id || !skill?.id) return;
    api.listRuns(worker.id)
      .then((res) => setLastRun((res.runs || []).find((r) => r.workflow_id === skill.id) || null))
      .catch(() => {});
  }, [worker?.id, skill?.id, runStatus]);

  if (!worker) return null;

  const isRunning = worker.status === 'running' || runStatus === 'running' || runStatus === 'paused';

  const runNow = async () => {
    if (!skill) return;
    setStarting(true);
    try {
      const res = await api.runWorker(worker.id, skill.id);
      setActiveRunId(res.run_id);
    } catch (e) { console.error(e); } finally { setStarting(false); }
  };

  const stop = async () => { try { await api.stopWorker(worker.id); } catch (e) { console.error(e); } };

  const teach = async () => {
    try { await api.startTeaching(worker.id); startTeaching(worker.id); } catch (e) { console.error(e); }
  };

  const runToneMap = { success: 'success', error: 'error', running: 'running', paused: 'paused' };

  return (
    <aside style={{
      width: 'var(--hud-w)', flexShrink: 0, height: '100%', display: 'flex',
      flexDirection: 'column', background: 'var(--bg-surface)',
      borderLeft: '1px solid var(--border-subtle)',
    }}>
      {/* header */}
      <div style={{
        height: 40, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 8,
        padding: '0 14px', borderBottom: '1px solid var(--border-subtle)',
      }}>
        <span style={header}>Skill</span>
        <span style={{ flex: 1 }} />
        <Badge tone="neutral">{scheduleLabel(skill)}</Badge>
        <button onClick={toggleHud} title="Collapse" style={iconBtn}><ChevronRight size={16} /></button>
      </div>

      {/* skill name */}
      {skill && (
        <div style={{ padding: '10px 14px 4px', fontSize: 13, fontWeight: 600, color: 'var(--text-primary)' }}>
          {skill.name}
        </div>
      )}

      {/* run status bar */}
      <div style={{
        minHeight: 44, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 8,
        padding: '8px 14px', borderBottom: '1px solid var(--border-subtle)',
      }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 11, color: 'var(--text-dim)' }}>Last run</div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            {lastRun ? (
              <>
                <Badge tone={runToneMap[lastRun.status] || 'idle'}>{lastRun.status}</Badge>
                <span style={{ fontSize: 11, color: 'var(--text-secondary)' }}>{relativeTime(lastRun.started_at)}</span>
              </>
            ) : (
              <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>Never run</span>
            )}
          </div>
        </div>
        {isRunning ? (
          <Button variant="danger" size="sm" icon={<Stop size={12} />} onClick={stop}>Stop</Button>
        ) : (
          <Button variant="primary" size="sm" icon={<Play size={12} />}
            onClick={runNow} disabled={starting || !steps.length}>
            {starting ? 'Starting…' : 'Run Now'}
          </Button>
        )}
      </div>

      {/* steps */}
      <div style={{ flex: 1, overflowY: 'auto', padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
        {steps.length === 0 && (
          <div style={{ color: 'var(--text-dim)', fontSize: 12, textAlign: 'center', padding: '24px 0' }}>
            No steps yet. Use <strong style={{ color: 'var(--text-secondary)' }}>Shadow Mode</strong> or{' '}
            <strong style={{ color: 'var(--text-secondary)' }}>Edit Skill</strong> to teach me some.
          </div>
        )}
        {steps.map((step, i) => (
          <StepCard key={step.id || i} index={i} step={step} state={stepStatus[i] || {}} connector={i > 0} />
        ))}

        {activeRunId && (
          <div style={{ marginTop: 8 }}>
            <div style={{ ...header, marginBottom: 6 }}>Run Log</div>
            <RunLog log={log} />
          </div>
        )}
      </div>

      {/* footer */}
      <div style={{
        minHeight: 48, flexShrink: 0, display: 'flex', gap: 8, alignItems: 'center',
        padding: '8px 14px', borderTop: '1px solid var(--border-subtle)',
      }}>
        <Button variant="ghost" fullWidth onClick={() => setViewMode('edit')}>Edit Skill</Button>
        <Button variant="danger" fullWidth onClick={teach}>Shadow Mode</Button>
      </div>
    </aside>
  );
}

const iconBtn = {
  display: 'flex', alignItems: 'center', justifyContent: 'center',
  width: 24, height: 24, border: 'none', borderRadius: 4,
  background: 'transparent', color: 'var(--text-dim)', cursor: 'pointer',
};
