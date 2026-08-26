import React, { useState } from 'react';
import Modal from '../shared/Modal';
import Button from '../shared/Button';
import { Warning, Check, X as XIcon } from '../shared/Icons';
import { useAppStore } from '../../store/appStore';
import { api } from '../../api';

/**
 * Blocking approval gate. The apprentice calls request_approval before anything
 * irreversible (send / post / delete / purchase). Nothing happens until the user
 * clicks Approve or Deny.
 */
export default function ApprovalModal() {
  const queue = useAppStore((s) => s.approvalQueue);
  const clear = useAppStore((s) => s.clearApproval);
  const [busy, setBusy] = useState(false);

  const pending = queue[0] || null;
  const waiting = queue.length - 1;
  if (!pending) return null;

  const respond = async (approved) => {
    setBusy(true);
    try {
      await api.respondApproval(pending.approval_id, approved);
    } catch (e) {
      console.error('approval failed', e);
    } finally {
      setBusy(false);
      clear();
    }
  };

  return (
    <Modal open blocking width={460}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
        <span style={{ color: 'var(--accent)', display: 'flex' }}><Warning size={20} /></span>
        <span style={{ fontSize: 16, fontWeight: 600 }}>Approval needed</span>
        {waiting > 0 && (
          <span style={{
            marginLeft: 'auto', fontSize: 11, fontWeight: 700, padding: '2px 8px',
            borderRadius: 999, background: 'var(--accent-dim)', color: 'var(--accent)',
          }}>+{waiting} waiting</span>
        )}
      </div>
      <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 14 }}>
        JARVIS wants to do something sensitive and won't proceed without your OK.
      </div>

      {/* plain-language summary of exactly what will happen */}
      <div style={{
        padding: '12px 14px', marginBottom: pending.detail ? 8 : 16,
        background: 'var(--accent-dim)', borderLeft: '3px solid var(--accent)',
        borderRadius: 'var(--radius-sm)', fontSize: 14, fontWeight: 600,
      }}>
        {pending.action}
      </div>

      {pending.detail && (
        <>
          <div style={{ fontSize: 10.5, fontWeight: 700, letterSpacing: 0.3, textTransform: 'uppercase',
            color: 'var(--text-tertiary, #8a8a96)', margin: '0 2px 4px' }}>
            Technical details
          </div>
          <pre style={{
            margin: '0 0 16px', padding: '10px 12px', maxHeight: 200, overflow: 'auto',
            background: 'var(--bg-base)', border: '1px solid var(--border-subtle)',
            borderRadius: 'var(--radius-sm)', fontFamily: 'var(--font-mono)', fontSize: 11,
            color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', wordBreak: 'break-word',
          }}>
            {pending.detail}
          </pre>
        </>
      )}

      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
        <Button variant="danger" icon={<XIcon size={14} />} onClick={() => respond(false)} disabled={busy}>
          Deny
        </Button>
        <Button variant="primary" icon={<Check size={14} />} onClick={() => respond(true)} disabled={busy}>
          Approve
        </Button>
      </div>
    </Modal>
  );
}
