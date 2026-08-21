import React from 'react';

/**
 * Animated status indicator. status: running | idle | success | error | paused | teaching
 * running/teaching pulse; others are static.
 */
const COLORS = {
  running: 'var(--status-running)',
  idle: 'var(--status-idle)',
  success: 'var(--status-success)',
  error: 'var(--status-error)',
  paused: 'var(--status-paused)',
  teaching: 'var(--status-teaching)',
};

export default function StatusDot({ status = 'idle', size = 8, style = {} }) {
  const color = COLORS[status] || COLORS.idle;
  const animated = status === 'running' || status === 'teaching' || status === 'paused';
  return (
    <span
      title={status}
      style={{
        display: 'inline-block',
        width: size,
        height: size,
        borderRadius: '50%',
        background: color,
        flexShrink: 0,
        animation: animated ? 'pulse 1.6s var(--ease-ui) infinite' : 'none',
        ...style,
      }}
    />
  );
}
