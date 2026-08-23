import React, { useState } from 'react';
import { humanizeTool } from '../../activity';

/**
 * Claude-style activity trace.
 *
 * `live`  → JARVIS is working right now: shows a single pulsing status line for
 *           the current step, with a chevron to expand the full step list.
 * default → a finished turn's tools, collapsed into "Worked on it · N steps"
 *           that you can expand. Each row expands again to show input/result.
 *
 * One component, two moods — same as Claude's inline "thinking / tool use" block.
 */
export default function ActivityTrace({ tools = [], live = false, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen);
  if (!tools.length && !live) return null;

  const last = tools[tools.length - 1];
  const current = last ? humanizeTool(last.tool, last.input) : { icon: '⚡', label: 'Working…' };
  const doneCount = tools.filter((t) => t.result != null).length;

  // ── header (the always-visible one-liner) ──
  const headerLabel = live
    ? current.label
    : `Worked on it · ${tools.length} step${tools.length === 1 ? '' : 's'}`;

  return (
    <div style={{
      alignSelf: 'flex-start', maxWidth: '92%', width: live ? 'min(520px, 92%)' : 'auto',
      border: '1px solid var(--glass-border)', borderRadius: 12,
      background: live ? 'var(--glass-strong)' : 'rgba(255,255,255,0.5)',
      overflow: 'hidden', animation: 'previewIn 200ms var(--ease-ui)',
    }}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="glass-hoverable"
        style={{
          display: 'flex', alignItems: 'center', gap: 9, width: '100%',
          padding: '8px 11px', border: 'none', background: 'transparent',
          cursor: 'pointer', textAlign: 'left', color: 'var(--ink-2)', fontSize: 12.5,
        }}
      >
        {live ? (
          <span style={{
            width: 8, height: 8, borderRadius: '50%', background: 'var(--os-accent)',
            flexShrink: 0, animation: 'runPulse 1.2s ease-in-out infinite',
          }} />
        ) : (
          <span style={{ fontSize: 13, flexShrink: 0 }}>✓</span>
        )}
        <span style={{
          flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
          fontWeight: live ? 600 : 500, color: live ? 'var(--ink)' : 'var(--ink-2)',
        }}>
          {live && <span style={{ marginRight: 6 }}>{current.icon}</span>}
          {headerLabel}
        </span>
        {live && tools.length > 1 && (
          <span style={{ fontSize: 11, color: 'var(--ink-3)', flexShrink: 0 }}>
            {doneCount}/{tools.length}
          </span>
        )}
        <Chevron open={open} />
      </button>

      {open && (
        <div style={{ borderTop: '1px solid var(--glass-border)', padding: '4px 0' }}>
          {tools.map((t, i) => (
            <ToolRow key={i} tool={t} active={live && i === tools.length - 1 && t.result == null} />
          ))}
          {live && tools.length === 0 && (
            <div style={{ padding: '8px 12px', fontSize: 12, color: 'var(--ink-3)' }}>Thinking…</div>
          )}
        </div>
      )}
    </div>
  );
}

function ToolRow({ tool, active }) {
  const [open, setOpen] = useState(false);
  const { icon, label } = humanizeTool(tool.tool, tool.input);
  const hasDetail = tool.input != null || tool.result != null;

  return (
    <div style={{ padding: '0 4px' }}>
      <button
        onClick={() => hasDetail && setOpen((o) => !o)}
        className="glass-hoverable"
        style={{
          display: 'flex', alignItems: 'center', gap: 8, width: '100%',
          padding: '6px 8px', border: 'none', background: 'transparent', borderRadius: 8,
          cursor: hasDetail ? 'pointer' : 'default', textAlign: 'left',
        }}
      >
        <span style={{ fontSize: 12, flexShrink: 0, opacity: 0.9 }}>{icon}</span>
        <span style={{ flex: 1, minWidth: 0, fontSize: 12.5, color: 'var(--ink)',
          overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {label}
        </span>
        {active ? (
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--os-accent)',
            animation: 'runPulse 1.2s ease-in-out infinite', flexShrink: 0 }} />
        ) : tool.result != null ? (
          <span style={{ fontSize: 11, color: 'var(--ok)', flexShrink: 0 }}>✓</span>
        ) : null}
        {hasDetail && <Chevron open={open} small />}
      </button>

      {open && (
        <div style={{ padding: '2px 10px 10px 28px', display: 'flex', flexDirection: 'column', gap: 8 }}>
          {tool.input != null && (
            <Detail label="Input" body={stringify(tool.input)} />
          )}
          {tool.result != null && (
            <Detail label="Result" body={stringify(tool.result)} />
          )}
        </div>
      )}
    </div>
  );
}

function Detail({ label, body }) {
  return (
    <div>
      <div style={{ fontSize: 10.5, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase',
        color: 'var(--ink-3)', marginBottom: 3 }}>{label}</div>
      <pre style={{
        margin: 0, padding: '8px 10px', maxHeight: 200, overflow: 'auto',
        background: 'rgba(0,0,0,0.04)', border: '1px solid var(--glass-border)', borderRadius: 8,
        fontFamily: 'var(--font-mono)', fontSize: 11.5, lineHeight: 1.5, color: 'var(--ink-2)',
        whiteSpace: 'pre-wrap', wordBreak: 'break-word',
      }}>{body}</pre>
    </div>
  );
}

function Chevron({ open, small }) {
  const s = small ? 11 : 13;
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
      style={{ color: 'var(--ink-3)', flexShrink: 0, transform: open ? 'rotate(180deg)' : 'none',
        transition: 'transform 160ms var(--ease-ui)' }}>
      <polyline points="6 9 12 15 18 9" />
    </svg>
  );
}

function stringify(v) {
  if (v == null) return '';
  if (typeof v === 'string') return v;
  try { return JSON.stringify(v, null, 2); } catch { return String(v); }
}
