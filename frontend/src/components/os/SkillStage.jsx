import React, { useEffect } from 'react';
import { useAppStore } from '../../store/appStore';
import { useSkills } from '../../hooks/useSkills';
import { useRunStream } from '../../hooks/useRunStream';
import { api } from '../../api';

/**
 * Center "browser window" that visualizes the agent working: window chrome +
 * address bar + Agent Controlling badge + a segmented progress bar + a live
 * step checklist. Pure UI over existing run data — no real browser embedding.
 */
export default function SkillStage() {
  const worker = useAppStore((s) => s.workers.find((w) => w.id === s.selectedWorkerId) || s.workers[0] || null);
  const selectedSkillId = useAppStore((s) => s.selectedSkillId);
  const selectSkill = useAppStore((s) => s.selectSkill);
  const activeRunId = useAppStore((s) => s.activeRunId);
  const setActiveRunId = useAppStore((s) => s.setActiveRunId);
  const agentControlling = useAppStore((s) => s.agentControlling);

  const { skills } = useSkills(worker?.id);
  const skill = skills.find((sk) => sk.id === selectedSkillId) || skills[0] || null;
  const steps = skill?.steps || [];
  const { status: runStatus, stepStatus, preview } = useRunStream(activeRunId);
  const [starting, setStarting] = React.useState(false);

  useEffect(() => { if (!selectedSkillId && skills.length) selectSkill(skills[0].id); }, [selectedSkillId, skills, selectSkill]);

  const running = worker?.status === 'running' || runStatus === 'running' || runStatus === 'paused';

  const run = async () => {
    if (!skill) return;
    setStarting(true);
    try { const r = await api.runWorker(worker.id, skill.id); setActiveRunId(r.run_id); }
    catch (e) { console.error(e); } finally { setStarting(false); }
  };
  const stop = async () => { try { await api.stopWorker(worker.id); } catch (e) { console.error(e); } };

  const stateOf = (i) => stepStatus[i]?.status || (activeRunId ? 'pending' : 'idle');
  const runningIdx = steps.findIndex((_, i) => stateOf(i) === 'running');
  const actionText = running
    ? (runningIdx >= 0 ? `Working: ${steps[runningIdx]?.title}` : 'Starting…')
    : (runStatus === 'success' ? 'Completed' : runStatus === 'error' ? 'Stopped' : 'Ready');

  return (
    <div style={{
      flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column',
      background: 'rgba(255,255,255,0.82)', border: '1px solid var(--glass-border)',
      borderRadius: 'var(--radius-glass)', boxShadow: 'var(--glass-shadow)',
      backdropFilter: 'blur(24px)', WebkitBackdropFilter: 'blur(24px)', overflow: 'hidden',
      animation: 'panelIn 320ms var(--ease-ui)',
    }}>
      {/* ── window chrome ── */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '11px 16px' }}>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 7, padding: '5px 12px',
          background: 'rgba(255,255,255,0.9)', border: '1px solid var(--glass-border)',
          borderRadius: '9px 9px 0 0', fontSize: 12.5, fontWeight: 600, color: 'var(--ink)',
        }}>
          <span style={{ width: 8, height: 8, borderRadius: 3, background: 'var(--os-accent)' }} />
          {skill?.name || 'Skill'}
        </div>
        <span style={{ flex: 1 }} />
        {running ? (
          <button onClick={stop} title="Stop" style={{
            display: 'flex', alignItems: 'center', gap: 7, height: 26, padding: '0 12px',
            borderRadius: 999, border: 'none', cursor: 'pointer',
            background: 'var(--run-soft)', color: 'var(--run)', fontSize: 11.5, fontWeight: 700,
          }}>
            <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'var(--run)',
              animation: 'runPulse 1.4s ease-in-out infinite' }} />
            Agent Controlling
          </button>
        ) : (
          <button onClick={run} disabled={starting || !steps.length} className="glass-hoverable" style={{
            height: 26, padding: '0 14px', borderRadius: 999, border: 'none',
            cursor: 'pointer', background: 'var(--os-accent)', color: '#fff',
            fontSize: 11.5, fontWeight: 700,
          }}>
            {starting ? 'Starting…' : '▶ Run'}
          </button>
        )}
      </div>

      {/* ── address bar ── */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '0 16px 10px' }}>
        <div style={{
          flex: 1, display: 'flex', alignItems: 'center', gap: 8, height: 30, padding: '0 12px',
          background: 'rgba(245,245,248,0.9)', borderRadius: 9, border: '1px solid var(--glass-border)',
          fontSize: 12.5, color: 'var(--ink-2)',
        }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--ink-3)' }} />
          apprentice · {(skill?.name || 'skill').toLowerCase().replace(/[^a-z0-9]+/g, '-')}
        </div>
      </div>

      {/* ── progress segments + action text ── */}
      <div style={{ padding: '0 16px 12px', borderBottom: '1px solid var(--glass-border)' }}>
        <div style={{ display: 'flex', gap: 5, marginBottom: 7 }}>
          {steps.map((_, i) => {
            const st = stateOf(i);
            const col = st === 'done' ? 'var(--ok)' : st === 'running' ? 'var(--run)'
              : st === 'error' ? '#e5484d' : 'rgba(0,0,0,0.12)';
            return <span key={i} style={{
              flex: 1, height: 4, borderRadius: 2, background: col,
              animation: st === 'running' ? 'runPulse 1.4s ease-in-out infinite' : 'none',
            }} />;
          })}
        </div>
        <div style={{ fontSize: 12, color: 'var(--ink-3)' }}>{actionText}</div>
      </div>

      {/* When JARVIS is out driving the real desktop, don't mirror the screen
          inside here — you can see the actual app. Show a compact status instead. */}
      {agentControlling ? (
        <div style={{ padding: '14px 22px 0' }}>
          <div style={{
            display: 'flex', alignItems: 'center', gap: 12, padding: '14px 16px',
            border: '1px solid var(--glass-border)', borderRadius: 14,
            background: 'var(--run-soft)', animation: 'previewIn 260ms var(--ease-ui)',
          }}>
            <span style={{ width: 10, height: 10, borderRadius: '50%', background: 'var(--run)',
              animation: 'runPulse 1.4s ease-in-out infinite', flexShrink: 0 }} />
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--run)' }}>
                Working on your desktop{agentControlling.label ? ` · ${agentControlling.label}` : ''}
              </div>
              <div style={{ fontSize: 12, color: 'var(--ink-3)', marginTop: 2 }}>
                Watch the real app — JARVIS will come back when it's done or needs you.
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {/* ── live preview (watch it work) — hidden while controlling desktop ── */}
      {!agentControlling && running && preview && (preview.content || preview.kind === 'image') && (
        <div style={{ padding: '14px 22px 0' }}>
          <div style={{
            border: '1px solid var(--glass-border)', borderRadius: 14, overflow: 'hidden',
            background: 'rgba(255,255,255,0.7)', animation: 'previewIn 260ms var(--ease-ui)',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 12px',
              borderBottom: '1px solid var(--glass-border)', fontSize: 11.5, fontWeight: 700, color: 'var(--run)' }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'var(--run)',
                animation: 'runPulse 1.4s ease-in-out infinite' }} />
              LIVE · {preview.label}
            </div>
            {preview.kind === 'image' ? (
              <img alt="live" src={`data:image/png;base64,${preview.content}`}
                style={{ width: '100%', maxHeight: 300, objectFit: 'contain', display: 'block', background: '#000' }} />
            ) : (
              <pre style={{ margin: 0, padding: 14, maxHeight: 260, overflow: 'auto',
                whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontFamily: 'var(--font-mono)',
                fontSize: 12.5, color: 'var(--ink)', lineHeight: 1.6 }}>
                {preview.content}<span style={{ animation: 'blink 1s steps(2,start) infinite' }}>▌</span>
              </pre>
            )}
          </div>
        </div>
      )}

      {/* ── step checklist (the "page") ── */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '18px 22px', display: 'flex', flexDirection: 'column', gap: 4 }}>
        <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--ink)', marginBottom: 12 }}>{skill?.name}</div>
        {steps.map((step, i) => {
          const st = stateOf(i);
          const done = st === 'done';
          return (
            <div key={step.id || i} className="glass-hoverable" style={{
              display: 'flex', alignItems: 'flex-start', gap: 12, padding: '10px 12px', borderRadius: 12,
              background: st === 'done' ? 'var(--ok-soft)' : st === 'running' ? 'var(--run-soft)' : 'transparent',
              animation: `popIn 340ms var(--ease-ui) both`,
              animationDelay: `${i * 70}ms`,
            }}>
              <Check status={st} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{
                  fontSize: 14, fontWeight: 600,
                  color: done ? 'var(--ink-3)' : st === 'running' ? 'var(--run)' : 'var(--ink)',
                  textDecoration: done ? 'line-through' : 'none',
                }}>{step.title}</div>
                <div style={{ fontSize: 12, color: 'var(--ink-3)', marginTop: 2 }}>
                  {stepStatus[i]?.summary || step.description}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

const Dot = ({ c }) => <span style={{ width: 12, height: 12, borderRadius: '50%', background: c }} />;

function Check({ status }) {
  const base = { width: 20, height: 20, borderRadius: 6, flexShrink: 0, marginTop: 1,
    display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 800, color: '#fff' };
  if (status === 'done') return <span style={{ ...base, background: 'var(--ok)', animation: 'checkPop 260ms var(--ease-ui)' }}>✓</span>;
  if (status === 'running') return <span style={{ ...base, background: 'var(--run)' }}>
    <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#fff' }} /></span>;
  if (status === 'error') return <span style={{ ...base, background: '#e5484d' }}>✕</span>;
  return <span style={{ ...base, background: 'transparent', border: '2px solid rgba(0,0,0,0.22)' }} />;
}
