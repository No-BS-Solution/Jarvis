import React from 'react';
import { Bolt } from '../shared/Icons';

/**
 * Chat message. User → right-aligned amber-tinted bubble; assistant → left,
 * surface bubble. `tools` (if present) render as inline tool-call badges.
 */
export default function MessageBubble({ role, text, tools = [] }) {
  const isUser = role === 'user';
  return (
    <div style={{ display: 'flex', justifyContent: isUser ? 'flex-end' : 'flex-start' }}>
      <div style={{ maxWidth: '78%', display: 'flex', flexDirection: 'column', gap: 6 }}>
        {!isUser && tools.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {tools.map((t, i) => <ToolCallCard key={i} tool={t.tool} summary={t.input || t.summary} />)}
          </div>
        )}
        <div
          style={{
            padding: '10px 14px',
            fontSize: 13,
            lineHeight: 1.55,
            color: 'var(--text-primary)',
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
            borderRadius: 'var(--radius-md)',
            background: isUser ? 'var(--accent-dim)' : 'var(--bg-surface)',
            borderLeft: isUser ? '2px solid var(--accent)' : '1px solid var(--border-subtle)',
            border: isUser ? undefined : '1px solid var(--border-subtle)',
          }}
        >
          {text}
        </div>
      </div>
    </div>
  );
}

export function ToolCallCard({ tool, summary }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 8, height: 36, padding: '0 12px',
      width: '100%', background: 'var(--bg-elevated)',
      border: '1px solid var(--border-default)', borderRadius: 'var(--radius-sm)',
    }}>
      <span style={{ color: 'var(--accent)', display: 'flex' }}><Bolt size={13} /></span>
      <span style={{ fontFamily: 'var(--font-mono)', fontSize: 12, color: 'var(--text-primary)' }}>{tool}</span>
      {summary && (
        <span style={{
          fontSize: 11, color: 'var(--text-dim)', whiteSpace: 'nowrap',
          overflow: 'hidden', textOverflow: 'ellipsis', flex: 1,
        }}>
          {typeof summary === 'string' ? summary : JSON.stringify(summary)}
        </span>
      )}
    </div>
  );
}
