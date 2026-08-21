import React from 'react';

/**
 * Base modal with a dark backdrop. Click backdrop to close (unless blocking).
 */
export default function Modal({ open, onClose, width = 480, blocking = false, children }) {
  if (!open) return null;
  return (
    <div
      onClick={() => { if (!blocking && onClose) onClose(); }}
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.7)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
        animation: 'fadeIn var(--duration-ui) var(--ease-ui)',
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width,
          maxWidth: '92vw',
          maxHeight: '88vh',
          overflowY: 'auto',
          background: 'var(--bg-elevated)',
          border: '1px solid var(--border-default)',
          borderRadius: 'var(--radius-lg)',
          padding: 24,
          animation: 'modalIn var(--duration-ui) var(--ease-ui)',
        }}
      >
        {children}
      </div>
    </div>
  );
}
