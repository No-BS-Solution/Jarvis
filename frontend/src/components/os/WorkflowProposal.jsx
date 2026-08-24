import React, { useState } from 'react';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * "Agent proposes, human enables" — when JARVIS drafts an automation via the
 * propose_workflow tool, this card appears. JARVIS can't save/enable it itself;
 * only the user clicking "Save & enable" writes it (to the apprentice worker).
 */
export default function WorkflowProposal() {
  const proposal = useAppStore((s) => s.pendingProposal);
  const clear = useAppStore((s) => s.clearProposal);
  const setToast = useAppStore((s) => s.setToast);
  const worker = useAppStore((s) => s.workers[0] || null);
  const [busy, setBusy] = useState(false);

  if (!proposal) return null;
  const steps = proposal.steps || [];

  const save = async () => {
    if (!worker) { setToast({ text: 'No worker to save to', tone: 'error' }); return; }
    setBusy(true);
    try {
      await api.saveWorkflow(worker.id, {
        name: proposal.name,
        steps,
        trigger_type: proposal.trigger_type || 'manual',
        trigger_config: {},
      });
      setToast({ text: `Workflow "${proposal.name}" saved ✓`, tone: 'ok' });
      clear();
    } catch (e) {
      setToast({ text: 'Could not save workflow', tone: 'error' });
    } finally { setBusy(false); }
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 1850, display: 'flex',
      alignItems: 'center', justifyContent: 'center',
      background: 'rgba(20,20,30,0.28)', animation: 'fadeIn var(--duration-ui) var(--ease-ui)',
    }}>
      <div style={{
        width: 'min(520px, 92%)', maxHeight: '80vh', overflow: 'auto',
        background: 'rgba(255,255,255,0.92)', border: '1px solid var(--glass-border)',
        borderRadius: 'var(--radius-glass)', boxShadow: 'var(--glass-shadow)',
        backdropFilter: 'blur(28px)', padding: 22, animation: 'panelIn 220ms var(--ease-ui)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 9, marginBottom: 4 }}>
          <span style={{ fontSize: 18 }}>⚙️</span>
          <span style={{ fontSize: 16, fontWeight: 800, color: 'var(--ink)' }}>JARVIS suggests an automation</span>
        </div>
        <div style={{ fontSize: 12.5, color: 'var(--ink-3)', marginBottom: 14 }}>
          Review the steps. Nothing is saved until you enable it.
        </div>

        <div style={{ fontSize: 14, fontWeight: 700, color: 'var(--ink)', marginBottom: 8 }}>
          {proposal.name}
          <span style={{ marginLeft: 8, fontSize: 11, fontWeight: 600, color: 'var(--ink-3)' }}>
            · {proposal.trigger_type || 'manual'}
          </span>
        </div>

        <ol style={{ margin: '0 0 18px', paddingLeft: 20, display: 'flex', flexDirection: 'column', gap: 7 }}>
          {steps.map((s, i) => (
            <li key={i} style={{ fontSize: 13, color: 'var(--ink)' }}>
              <span style={{ fontWeight: 600 }}>{s.title}</span>
              {s.description && s.description !== s.title && (
                <div style={{ fontSize: 12, color: 'var(--ink-3)', marginTop: 1 }}>{s.description}</div>
              )}
            </li>
          ))}
        </ol>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <button onClick={clear} disabled={busy} className="glass-hoverable" style={{
            height: 34, padding: '0 16px', borderRadius: 9, cursor: 'pointer',
            border: '1px solid var(--glass-border)', background: 'var(--glass-strong)', color: 'var(--ink-2)', fontWeight: 600,
          }}>Dismiss</button>
          <button onClick={save} disabled={busy} style={{
            height: 34, padding: '0 16px', borderRadius: 9, cursor: busy ? 'default' : 'pointer',
            border: 'none', background: 'var(--os-accent)', color: '#fff', fontWeight: 700,
          }}>{busy ? 'Saving…' : 'Save & enable'}</button>
        </div>
      </div>
    </div>
  );
}
