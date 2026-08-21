import React, { useState } from 'react';
import Modal from '../shared/Modal';
import Button from '../shared/Button';
import { Warning } from '../shared/Icons';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * Blocking interrupt: a running worker needs a human decision. Shown center
 * screen with the worker's question and the screenshot it's looking at.
 */
export default function AmbiguityModal() {
  const pending = useAppStore((s) => s.pendingAmbiguity);
  const clear = useAppStore((s) => s.clearAmbiguity);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);

  if (!pending) return null;

  const submit = async () => {
    setSending(true);
    try {
      await api.respondToRun(pending.run_id, text.trim() || 'Use your best judgement.');
    } catch (e) {
      console.error('respond failed', e);
    } finally {
      setSending(false);
      setText('');
      clear();
    }
  };

  return (
    <Modal open blocking width={480}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8 }}>
        <span style={{ color: 'var(--accent)', display: 'flex' }}><Warning size={20} /></span>
        <span style={{ fontSize: 16, fontWeight: 600 }}>Worker needs your input</span>
      </div>
      <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 14 }}>
        {pending.worker_name || 'A worker'} paused and is waiting for you.
      </div>

      {pending.screenshot_b64 && (
        <img
          alt="worker view"
          src={`data:image/png;base64,${pending.screenshot_b64}`}
          style={{
            width: '100%', maxHeight: 220, objectFit: 'cover', marginBottom: 14,
            borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-default)',
          }}
        />
      )}

      <blockquote style={{
        margin: '0 0 14px', padding: '10px 14px',
        borderLeft: '3px solid var(--accent)', background: 'var(--accent-dim)',
        borderRadius: 'var(--radius-sm)', fontSize: 13, color: 'var(--text-primary)',
      }}>
        {pending.question}
      </blockquote>

      <textarea
        autoFocus
        rows={3}
        value={text}
        placeholder="Type your answer…"
        onChange={(e) => setText(e.target.value)}
        style={{
          width: '100%', resize: 'vertical', padding: '10px 12px', marginBottom: 16,
          background: 'var(--bg-surface)', border: '1px solid var(--border-default)',
          borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)',
          fontSize: 13, outline: 'none',
        }}
      />

      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
        <Button variant="ghost" onClick={() => { setText(''); clear(); }} disabled={sending}>
          Dismiss
        </Button>
        <Button variant="primary" onClick={submit} disabled={sending}>
          {sending ? 'Sending…' : 'Send Response'}
        </Button>
      </div>
    </Modal>
  );
}
