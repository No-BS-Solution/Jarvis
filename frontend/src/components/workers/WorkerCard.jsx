import React, { useState } from 'react';
import StatusDot from '../shared/StatusDot';
import { avatarColor, initial } from '../../utils';

/**
 * Sidebar-compact worker card: avatar + name + status dot, with a truncated
 * task summary underneath. Selected state gets an amber-tinted background.
 */
export default function WorkerCard({ worker, selected, onClick }) {
  const [hover, setHover] = useState(false);
  const hue = avatarColor(worker.avatar_color);

  return (
    <button
      onClick={onClick}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 10,
        width: '100%',
        padding: '8px 10px',
        border: 'none',
        borderRadius: 'var(--radius-sm)',
        cursor: 'pointer',
        textAlign: 'left',
        background: selected ? 'var(--accent-dim)' : hover ? 'var(--bg-hover)' : 'transparent',
        transition: 'background var(--duration-fast) var(--ease-ui)',
      }}
    >
      <span
        style={{
          width: 28, height: 28, flexShrink: 0,
          borderRadius: 'var(--radius-sm)',
          background: hue,
          color: 'var(--text-inverse)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontWeight: 700, fontSize: 13,
        }}
      >
        {initial(worker.name)}
      </span>
      <span style={{ minWidth: 0, flex: 1 }}>
        <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{
            fontSize: 12, fontWeight: 600, color: 'var(--text-primary)',
            whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
          }}>
            {worker.name}
          </span>
          <StatusDot status={worker.status} />
        </span>
        <span style={{
          display: 'block', fontSize: 11, color: 'var(--text-dim)',
          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
        }}>
          {worker.role_description || 'No task assigned'}
        </span>
      </span>
    </button>
  );
}
