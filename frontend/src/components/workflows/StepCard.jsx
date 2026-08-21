import React, { useState } from 'react';
import Badge from '../shared/Badge';
import { Check, X as XIcon } from '../shared/Icons';
import { clockTime } from '../../utils';

/**
 * A single workflow step. Collapsed 64px; expands on click to show the full
 * description, the last screenshot, and any error. Colors track run status.
 */
export default function StepCard({ index, step, state = {}, connector = true }) {
  const [expanded, setExpanded] = useState(false);
  const status = state.status || 'pending';
  const isError = status === 'error';

  const numColor = {
    running: 'var(--status-running)',
    done: 'var(--status-success)',
    error: 'var(--status-error)',
  }[status] || 'var(--text-dim)';

  return (
    <div style={{ position: 'relative' }}>
      {connector && (
        <span style={{
          position: 'absolute', left: 21, top: -8, width: 2, height: 8,
          background: 'var(--border-default)',
        }} />
      )}
      <div
        onClick={() => setExpanded((e) => !e)}
        style={{
          display: 'flex', flexDirection: 'column', gap: 6,
          padding: '12px', cursor: 'pointer',
          background: isError ? 'rgba(239,68,68,0.05)' : 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          borderLeft: isError ? '3px solid var(--status-error)' : '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-sm)',
          transition: 'background var(--duration-fast) var(--ease-ui)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{
            width: 20, height: 20, flexShrink: 0, borderRadius: '50%',
            background: 'var(--bg-elevated)', color: numColor,
            border: `1px solid ${numColor === 'var(--text-dim)' ? 'var(--border-default)' : numColor}`,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 11, fontWeight: 700,
          }}>
            {status === 'done' ? <Check size={11} /> : status === 'error' ? <XIcon size={11} /> : index + 1}
          </span>
          <span style={{
            flex: 1, minWidth: 0, fontSize: 13, fontWeight: 600, color: 'var(--text-primary)',
            whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
          }}>
            {step.title}
          </span>
          <StepBadge status={status} timestamp={state.timestamp} />
        </div>

        {!expanded && step.description && (
          <span style={{
            fontSize: 11, color: 'var(--text-dim)', paddingLeft: 30,
            whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
          }}>
            {step.description}
          </span>
        )}

        {expanded && (
          <div style={{ paddingLeft: 30, display: 'flex', flexDirection: 'column', gap: 8 }}>
            {step.description && (
              <span style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                {step.description}
              </span>
            )}
            {step.expected_outcome && (
              <span style={{ fontSize: 11, color: 'var(--text-dim)' }}>
                Expected: {step.expected_outcome}
              </span>
            )}
            {state.screenshot_b64 && (
              <img
                alt="step screenshot"
                src={`data:image/png;base64,${state.screenshot_b64}`}
                style={{
                  width: '100%', maxHeight: 160, objectFit: 'cover',
                  borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-default)',
                }}
              />
            )}
            {isError && state.error && (
              <span style={{
                fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--status-error)',
                background: 'rgba(239,68,68,0.08)', padding: 8, borderRadius: 'var(--radius-sm)',
              }}>
                {state.error}
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function StepBadge({ status, timestamp }) {
  switch (status) {
    case 'running': return <Badge tone="running" dot>Running</Badge>;
    case 'done': return <Badge tone="success">{timestamp ? clockTime(timestamp) : 'Done'}</Badge>;
    case 'error': return <Badge tone="error">Failed</Badge>;
    case 'skipped': return <Badge tone="idle">Skipped</Badge>;
    default: return null;
  }
}
