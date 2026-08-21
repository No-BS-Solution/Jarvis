import React, { useEffect, useState } from 'react';
import { useAppStore } from '../../store/appStore';
import { useWorkflow } from '../../hooks/useWorkflow';
import { api } from '../../api';
import { relativeTime, scheduleLabel } from '../../utils';
import Button from '../shared/Button';
import Badge from '../shared/Badge';
import WorkflowBuilder from '../workflows/WorkflowBuilder';

/**
 * Editor + history view for a worker: edit steps, tweak the trigger, and review
 * past runs. Reached via "Edit Workflow".
 */
export default function WorkerDetail({ worker }) {
  const setViewMode = useAppStore((s) => s.setViewMode);
  const { workflow, save } = useWorkflow(worker.id);
  const [steps, setSteps] = useState([]);
  const [trigger, setTrigger] = useState({ type: 'manual', config: {} });
  const [runs, setRuns] = useState([]);
  const [saving, setSaving] = useState(false);
  const [savedFlag, setSavedFlag] = useState(false);

  useEffect(() => {
    if (workflow) {
      setSteps(workflow.steps || []);
      setTrigger({ type: workflow.trigger_type || 'manual', config: workflow.trigger_config || {} });
    }
  }, [workflow]);

  useEffect(() => {
    api.listRuns(worker.id).then((res) => setRuns(res.runs || [])).catch(() => {});
  }, [worker.id]);

  const onSave = async () => {
    setSaving(true);
    try {
      await save({ steps, trigger_type: trigger.type, trigger_config: trigger.config });
      setSavedFlag(true);
      setTimeout(() => setSavedFlag(false), 1500);
    } finally { setSaving(false); }
  };

  const runToneMap = { success: 'success', error: 'error', running: 'running', paused: 'paused' };

  return (
    <div style={{ flex: 1, overflowY: 'auto', display: 'flex', justifyContent: 'center' }}>
      <div style={{ width: 720, maxWidth: '92%', padding: '28px 0 64px' }}>
        <div style={{ display: 'flex', alignItems: 'center', marginBottom: 20 }}>
          <h2 style={{ fontSize: 20, fontWeight: 600, flex: 1 }}>{worker.name} — Workflow</h2>
          <Badge tone="neutral" style={{ marginRight: 8 }}>{scheduleLabel(workflow)}</Badge>
          <Button variant="ghost" onClick={() => setViewMode('chat')} style={{ marginRight: 8 }}>Done</Button>
          <Button variant="primary" onClick={onSave} disabled={saving}>
            {saving ? 'Saving…' : savedFlag ? 'Saved ✓' : 'Save'}
          </Button>
        </div>

        <SectionLabel>Steps</SectionLabel>
        <WorkflowBuilder steps={steps} onChange={setSteps} />

        <SectionLabel style={{ marginTop: 28 }}>Run History</SectionLabel>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {runs.length === 0 && (
            <div style={{ fontSize: 12, color: 'var(--text-dim)' }}>No runs yet.</div>
          )}
          {runs.map((r) => (
            <div key={r.id} style={{
              display: 'flex', alignItems: 'center', gap: 10, padding: '8px 12px',
              background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-sm)',
            }}>
              <Badge tone={runToneMap[r.status] || 'idle'}>{r.status}</Badge>
              <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{relativeTime(r.started_at)}</span>
              {r.error_message && (
                <span style={{ fontSize: 11, color: 'var(--status-error)', marginLeft: 'auto',
                  whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '50%' }}>
                  {r.error_message}
                </span>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function SectionLabel({ children, style }) {
  return (
    <div style={{
      fontSize: 10, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase',
      color: 'var(--text-dim)', marginBottom: 10, ...style,
    }}>
      {children}
    </div>
  );
}
