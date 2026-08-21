import React, { useEffect, useRef } from 'react';

/**
 * Live, auto-scrolling execution log for a run. Each entry: {ts, level, message}.
 */
export default function RunLog({ log = [] }) {
  const ref = useRef(null);
  useEffect(() => {
    ref.current?.scrollTo({ top: ref.current.scrollHeight });
  }, [log]);

  const levelColor = (lvl) => ({
    warn: 'var(--status-paused)',
    error: 'var(--status-error)',
  }[lvl] || 'var(--text-secondary)');

  return (
    <div
      ref={ref}
      style={{
        fontFamily: 'var(--font-mono)', fontSize: 11, lineHeight: 1.7,
        background: 'var(--bg-base)', border: '1px solid var(--border-subtle)',
        borderRadius: 'var(--radius-sm)', padding: 10, overflowY: 'auto',
        maxHeight: 180,
      }}
    >
      {log.length === 0 && <span style={{ color: 'var(--text-dim)' }}>No activity yet.</span>}
      {log.map((e, i) => (
        <div key={i} style={{ color: levelColor(e.level), whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
          <span style={{ color: 'var(--text-dim)' }}>
            {e.ts ? new Date(e.ts).toLocaleTimeString([], { hour12: false }) : ''}
          </span>{' '}
          {e.message}
        </div>
      ))}
    </div>
  );
}
