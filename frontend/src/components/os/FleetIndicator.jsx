import React, { useEffect, useState } from 'react';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * Live "agents working" indicator for the background-agent fleet. Sits bottom-left
 * as a small pill whenever agents are running; click to expand a popover listing
 * each agent (status, task, elapsed, cost) with a cancel button for running ones.
 *
 * State arrives instantly over the WebSocket (`fleet_update`) and is also polled
 * every few seconds while anything is running so the elapsed/cost stay fresh.
 */
const ICON = { running: '⏳', done: '✅', error: '⚠️', cancelled: '🚫' };

function fmtElapsed(s) {
  if (s == null) return '';
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return `${m}m ${s % 60}s`;
}

export default function FleetIndicator() {
  const agents = useAppStore((s) => s.fleetAgents);
  const setFleetAgents = useAppStore((s) => s.setFleetAgents);
  const [open, setOpen] = useState(false);

  const running = agents.filter((a) => a.status === 'running');
  const runningCount = running.length;

  // Initial snapshot on mount (covers reconnect / first load).
  useEffect(() => {
    api.getFleet().then((r) => setFleetAgents(r.agents || [])).catch(() => {});
  }, [setFleetAgents]);

  // Keep elapsed/cost fresh while anything is running.
  useEffect(() => {
    if (runningCount === 0) return;
    const t = setInterval(() => {
      api.getFleet().then((r) => setFleetAgents(r.agents || [])).catch(() => {});
    }, 3000);
    return () => clearInterval(t);
  }, [runningCount, setFleetAgents]);

  // Nothing running and popover closed → hide entirely (results already went to chat).
  if (runningCount === 0 && !open) return null;

  const shown = open ? agents.slice().reverse() : [];
  const totalCost = agents.reduce((sum, a) => sum + (a.cost_usd || 0), 0);

  return (
    <div style={{ position: 'fixed', left: 18, bottom: 18, zIndex: 1800, display: 'flex', flexDirection: 'column', gap: 8 }}>
      {/* expanded list (renders above the pill) */}
      {open && (
        <div style={{
          width: 320, maxHeight: 340, overflowY: 'auto', padding: 10,
          background: 'var(--glass-strong)', border: '1px solid var(--glass-border)',
          borderRadius: 14, boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(24px)',
          animation: 'toastIn 200ms var(--ease-ui)',
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--ink)' }}>Background agents</span>
            {totalCost > 0 && (
              <span style={{ fontSize: 11, color: 'var(--ink-3)' }}>${totalCost.toFixed(4)} total</span>
            )}
          </div>
          {shown.length === 0 && (
            <div style={{ fontSize: 12, color: 'var(--ink-3)', padding: '6px 2px' }}>No agents yet.</div>
          )}
          {shown.map((a) => (
            <div key={a.id} style={{
              display: 'flex', gap: 8, padding: '8px 6px', borderTop: '1px solid var(--glass-border)',
            }}>
              <span style={{ fontSize: 14, lineHeight: '18px' }}>{ICON[a.status] || '•'}</span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 12, color: 'var(--ink)', fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  {a.task}
                </div>
                <div style={{ fontSize: 11, color: 'var(--ink-3)' }}>
                  {a.status}{a.elapsed_s != null ? ` · ${fmtElapsed(a.elapsed_s)}` : ''}
                  {a.cost_usd ? ` · $${a.cost_usd.toFixed(4)}` : ''}
                </div>
                {a.result && a.status !== 'running' && (
                  <div style={{ fontSize: 11, color: 'var(--ink-2)', marginTop: 3, maxHeight: 48, overflow: 'hidden' }}>
                    {a.result}
                  </div>
                )}
              </div>
              {a.status === 'running' && (
                <button title="Cancel agent"
                  onClick={() => api.cancelAgent(a.id).catch(() => {})}
                  style={{
                    alignSelf: 'flex-start', width: 22, height: 22, borderRadius: 6, cursor: 'pointer',
                    border: '1px solid var(--glass-border)', background: 'var(--glass)',
                    color: 'var(--ink-2)', fontSize: 12, lineHeight: 0,
                  }}>×</button>
              )}
            </div>
          ))}
        </div>
      )}

      {/* the pill */}
      <button onClick={() => setOpen((o) => !o)}
        title={runningCount > 0 ? `${runningCount} background agent(s) working` : 'Background agents'}
        className="glass-hoverable"
        style={{
          display: 'flex', alignItems: 'center', gap: 9, alignSelf: 'flex-start',
          height: 34, padding: '0 14px', borderRadius: 999, cursor: 'pointer',
          border: '1px solid var(--glass-border)', background: 'var(--glass-strong)',
          color: 'var(--ink)', fontSize: 13, fontWeight: 600,
          boxShadow: 'var(--glass-shadow)', backdropFilter: 'blur(20px)',
        }}>
        <span style={{
          width: 8, height: 8, borderRadius: '50%', background: 'var(--run)',
          animation: runningCount > 0 ? 'runPulse 1.4s ease-in-out infinite' : 'none',
        }} />
        {runningCount > 0 ? `${runningCount} agent${runningCount > 1 ? 's' : ''} working` : 'Agents'}
      </button>
    </div>
  );
}
