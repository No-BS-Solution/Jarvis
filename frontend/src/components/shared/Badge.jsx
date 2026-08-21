import React from 'react';
import StatusDot from './StatusDot';

/**
 * Status badge chip. tone: running | idle | success | error | paused | neutral
 * Optionally shows a leading StatusDot.
 */
const TONES = {
  running: { color: 'var(--status-running)', bg: 'rgba(245,166,35,0.12)' },
  success: { color: 'var(--status-success)', bg: 'rgba(34,197,94,0.12)' },
  error:   { color: 'var(--status-error)',   bg: 'rgba(239,68,68,0.12)' },
  paused:  { color: 'var(--status-paused)',  bg: 'rgba(129,140,248,0.12)' },
  idle:    { color: 'var(--text-secondary)', bg: 'var(--bg-hover)' },
  neutral: { color: 'var(--text-secondary)', bg: 'var(--bg-hover)' },
};

export default function Badge({ tone = 'neutral', dot = false, children, style = {} }) {
  const t = TONES[tone] || TONES.neutral;
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 5,
        height: 20,
        padding: '0 8px',
        borderRadius: 999,
        fontSize: 11,
        fontWeight: 500,
        color: t.color,
        background: t.bg,
        whiteSpace: 'nowrap',
        ...style,
      }}
    >
      {dot && <StatusDot status={tone === 'neutral' ? 'idle' : tone} size={6} />}
      {children}
    </span>
  );
}
