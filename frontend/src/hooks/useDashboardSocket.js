import { useEffect, useRef } from 'react';
import { useAppStore } from '../store/appStore';

/**
 * A lightweight WebSocket that listens for worker-OS events broadcast by the
 * backend event bus (worker_status, run_complete, ambiguity) and reflects them
 * into the global store. Separate from the voice socket used by ChatPane.
 */
export function useDashboardSocket(url = 'ws://localhost:8000/ws', onRunComplete) {
  const updateWorkerStatus = useAppStore((s) => s.updateWorkerStatus);
  const setPendingAmbiguity = useAppStore((s) => s.setPendingAmbiguity);
  const setPendingApproval = useAppStore((s) => s.setPendingApproval);
  const clearApproval = useAppStore((s) => s.clearApproval);
  const setToast = useAppStore((s) => s.setToast);
  const wsRef = useRef(null);
  const cbRef = useRef(onRunComplete);
  cbRef.current = onRunComplete;

  useEffect(() => {
    let closed = false;
    let reconnect;

    const connect = () => {
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onmessage = (evt) => {
        let msg;
        try { msg = JSON.parse(evt.data); } catch { return; }
        const data = msg.data || {};
        switch (msg.type) {
          case 'worker_status':
            if (data.worker_id) updateWorkerStatus(data.worker_id, data.status, data.run_id);
            break;
          case 'ambiguity':
            setPendingAmbiguity(data);
            // The apprentice is stuck and needs the user — surface JARVIS so they
            // see what happened and where help is needed, without hunting for it.
            if (typeof window !== 'undefined' && window.jarvis?.focusWindow) {
              try { window.jarvis.focusWindow(); } catch { /* noop */ }
            }
            break;
          case 'approval_request':
            setPendingApproval(data);
            if (typeof window !== 'undefined' && window.jarvis?.focusWindow) {
              try { window.jarvis.focusWindow(); } catch { /* noop */ }
            }
            break;
          case 'approval_resolved':
            clearApproval();
            break;
          case 'run_complete':
            setToast(data.status === 'success'
              ? { text: 'Skill completed ✓', tone: 'ok' }
              : { text: 'Skill stopped', tone: 'error' });
            cbRef.current?.(data);
            break;
          default:
            break;
        }
      };

      ws.onclose = () => {
        if (!closed) reconnect = setTimeout(connect, 3000);
      };
      ws.onerror = () => { try { ws.close(); } catch { /* noop */ } };
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(reconnect);
      try { wsRef.current?.close(); } catch { /* noop */ }
    };
  }, [url, updateWorkerStatus, setPendingAmbiguity, setPendingApproval, clearApproval, setToast]);
}
