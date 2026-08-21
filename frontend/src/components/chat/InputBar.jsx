import React, { useRef, useState, useEffect } from 'react';
import { Mic, Send } from '../shared/Icons';

/**
 * Auto-growing multiline input with a voice toggle and send button.
 * Enter sends; Shift+Enter inserts a newline.
 */
export default function InputBar({ onSend, onToggleVoice, listening = false, disabled = false }) {
  const [value, setValue] = useState('');
  const ref = useRef(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  const send = () => {
    const text = value.trim();
    if (!text) return;
    onSend(text);
    setValue('');
  };

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div style={{
      display: 'flex', alignItems: 'flex-end', gap: 8, padding: 12,
      borderTop: '1px solid var(--border-subtle)', background: 'var(--bg-base)',
    }}>
      <button
        onClick={onToggleVoice}
        title={listening ? 'Stop listening' : 'Talk'}
        style={{
          flexShrink: 0, width: 36, height: 36, borderRadius: 'var(--radius-sm)',
          border: '1px solid var(--border-default)', cursor: 'pointer',
          background: listening ? 'var(--accent-dim)' : 'transparent',
          color: listening ? 'var(--accent)' : 'var(--text-secondary)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          transition: 'all var(--duration-ui) var(--ease-ui)',
        }}
      >
        <Mic size={16} />
      </button>
      <textarea
        ref={ref}
        rows={1}
        value={value}
        disabled={disabled}
        placeholder={listening ? 'Listening…' : 'Message this worker…'}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={onKeyDown}
        style={{
          flex: 1, resize: 'none', maxHeight: 160, padding: '9px 12px',
          background: 'var(--bg-surface)', border: '1px solid var(--border-default)',
          borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)',
          fontSize: 13, lineHeight: 1.5, outline: 'none',
        }}
      />
      <button
        onClick={send}
        disabled={!value.trim()}
        title="Send"
        style={{
          flexShrink: 0, width: 36, height: 36, borderRadius: 'var(--radius-sm)',
          border: 'none', cursor: value.trim() ? 'pointer' : 'not-allowed',
          background: value.trim() ? 'var(--accent)' : 'var(--bg-hover)',
          color: value.trim() ? 'var(--text-inverse)' : 'var(--text-dim)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          transition: 'all var(--duration-ui) var(--ease-ui)',
        }}
      >
        <Send size={16} />
      </button>
    </div>
  );
}
