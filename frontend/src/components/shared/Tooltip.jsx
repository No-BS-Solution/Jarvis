import React, { useState } from 'react';

/**
 * Lightweight hover tooltip. Wraps children; shows `label` on hover.
 */
export default function Tooltip({ label, placement = 'top', children }) {
  const [show, setShow] = useState(false);

  const pos = {
    top:    { bottom: '125%', left: '50%', transform: 'translateX(-50%)' },
    bottom: { top: '125%', left: '50%', transform: 'translateX(-50%)' },
    right:  { left: '125%', top: '50%', transform: 'translateY(-50%)' },
    left:   { right: '125%', top: '50%', transform: 'translateY(-50%)' },
  }[placement];

  return (
    <span
      style={{ position: 'relative', display: 'inline-flex' }}
      onMouseEnter={() => setShow(true)}
      onMouseLeave={() => setShow(false)}
    >
      {children}
      {show && label && (
        <span
          style={{
            position: 'absolute',
            ...pos,
            padding: '4px 8px',
            background: 'var(--bg-elevated)',
            border: '1px solid var(--border-default)',
            borderRadius: 'var(--radius-sm)',
            color: 'var(--text-primary)',
            fontSize: 11,
            whiteSpace: 'nowrap',
            zIndex: 1200,
            pointerEvents: 'none',
            animation: 'fadeIn var(--duration-fast) var(--ease-ui)',
          }}
        >
          {label}
        </span>
      )}
    </span>
  );
}
