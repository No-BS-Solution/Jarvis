import React, { useState } from 'react';
import Button from '../shared/Button';
import { Plus, X as XIcon, ChevronRight, ChevronLeft } from '../shared/Icons';

/**
 * Editable, reorderable step list. Steps are plain objects
 * {id, title, description, expected_outcome}. onChange receives the new array.
 */
export default function WorkflowBuilder({ steps, onChange }) {
  const update = (i, patch) =>
    onChange(steps.map((s, idx) => (idx === i ? { ...s, ...patch } : s)));

  const remove = (i) => onChange(steps.filter((_, idx) => idx !== i));

  const move = (i, dir) => {
    const j = i + dir;
    if (j < 0 || j >= steps.length) return;
    const next = [...steps];
    [next[i], next[j]] = [next[j], next[i]];
    onChange(next);
  };

  const add = () =>
    onChange([
      ...steps,
      { id: `step-${Date.now()}`, title: '', description: '', expected_outcome: '' },
    ]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {steps.map((step, i) => (
        <div key={step.id || i} style={{
          display: 'flex', gap: 10, padding: 12,
          background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-sm)',
        }}>
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4 }}>
            <span style={{
              width: 20, height: 20, borderRadius: '50%', background: 'var(--bg-elevated)',
              color: 'var(--text-dim)', fontSize: 11, fontWeight: 700,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>{i + 1}</span>
            <button onClick={() => move(i, -1)} disabled={i === 0} style={reorderBtn(i === 0)}>
              <ChevronLeft size={12} style={{ transform: 'rotate(90deg)' }} />
            </button>
            <button onClick={() => move(i, 1)} disabled={i === steps.length - 1} style={reorderBtn(i === steps.length - 1)}>
              <ChevronRight size={12} style={{ transform: 'rotate(90deg)' }} />
            </button>
          </div>
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <input
              value={step.title}
              placeholder="Step title"
              onChange={(e) => update(i, { title: e.target.value })}
              style={inputStyle(true)}
            />
            <textarea
              value={step.description}
              placeholder="What should the worker do?"
              onChange={(e) => update(i, { description: e.target.value })}
              rows={2}
              style={{ ...inputStyle(false), resize: 'vertical' }}
            />
          </div>
          <button onClick={() => remove(i)} style={reorderBtn(false)} title="Remove step">
            <XIcon size={13} />
          </button>
        </div>
      ))}
      <Button variant="ghost" icon={<Plus size={14} />} onClick={add}>Add step</Button>
    </div>
  );
}

const inputStyle = (bold) => ({
  width: '100%', padding: '8px 10px',
  background: 'var(--bg-elevated)', border: '1px solid var(--border-default)',
  borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)',
  fontSize: bold ? 13 : 12, fontWeight: bold ? 600 : 400, outline: 'none',
});

const reorderBtn = (disabled) => ({
  display: 'flex', alignItems: 'center', justifyContent: 'center',
  width: 20, height: 20, border: 'none', borderRadius: 4,
  background: 'transparent', color: 'var(--text-dim)',
  cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.4 : 1,
});
