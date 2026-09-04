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
  const clearApprovalById = useAppStore((s) => s.clearApprovalById);
  const setPendingProposal = useAppStore((s) => s.setPendingProposal);
  const setFleetAgents = useAppStore((s) => s.setFleetAgents);
  const setMeetingRecordPrompt = useAppStore((s) => s.setMeetingRecordPrompt);
  const bumpTasks = useAppStore((s) => s.bumpTasks);
  const setTasksOpen = useAppStore((s) => s.setTasksOpen);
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
            // The apprentice is stuck and needs the user — surface JARVIS (toast +
            // bring-to-front) so they see what happened and what's needed, even if
            // they're working in another app/browser.
            if (typeof window !== 'undefined' && window.jarvis) {
              try { window.jarvis.focusWindow?.(); } catch { /* noop */ }
              try {
                window.jarvis.notify?.({
                  title: `JARVIS needs you${data.worker_name ? ` · ${data.worker_name}` : ''}`,
                  body: (data.question || 'JARVIS is stuck and needs your input.').slice(0, 200),
                });
              } catch { /* noop */ }
            }
            break;
          case 'approval_request':
            setPendingApproval(data);
            if (typeof window !== 'undefined' && window.jarvis) {
              try { window.jarvis.focusWindow?.(); } catch { /* noop */ }
              try {
                window.jarvis.notify?.({
                  title: 'JARVIS needs approval',
                  body: (data.action ? `${data.action}: ` : '') + (data.detail || 'Approve to continue.').slice(0, 200),
                });
              } catch { /* noop */ }
            }
            break;
          case 'approval_resolved':
            clearApprovalById(data.approval_id);
            break;
          case 'workflow_proposal':
            if (data.proposal) setPendingProposal(data.proposal);
            break;
          case 'fleet_update':
            setFleetAgents(data.agents || []);
            break;
          case 'reminder':
            setToast({ text: data.text || 'Reminder', tone: 'ok' });
            // Do NOT pop the big window — the floating widget shows this now.
            // Keep the native OS toast so it's visible even if JARVIS is hidden.
            if (typeof window !== 'undefined' && window.jarvis) {
              try { window.jarvis.notify?.({ title: 'JARVIS reminder', body: (data.text || '').slice(0, 200) }); } catch { /* noop */ }
            }
            break;
          case 'tasks_update':
            bumpTasks();
            // A meeting (or similar) just proposed action points — surface them:
            // open the To-do panel and bring JARVIS forward so they can be
            // reviewed (Save / Delete) right away.
            if (data.open) {
              setTasksOpen(true);
              if (data.count) {
                setToast(`${data.count} action point${data.count > 1 ? 's' : ''} from "${data.title || 'your meeting'}" — review in To-do`);
              }
              if (typeof window !== 'undefined' && window.jarvis) {
                try { window.jarvis.focusWindow?.(); } catch { /* noop */ }
              }
            }
            break;
          case 'meeting_record_prompt':
            setMeetingRecordPrompt({ title: data.title || 'Meeting' });
            // The floating widget shows the Record card now — don't pop the big
            // window. Native toast still fires so it's visible when JARVIS is hidden.
            if (typeof window !== 'undefined' && window.jarvis) {
              try {
                window.jarvis.notify?.({
                  title: `"${data.title || 'Meeting'}" is starting`,
                  body: 'Want me to record this meeting? Tap Record on the JARVIS bar.',
                });
              } catch { /* noop */ }
            }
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
  }, [url, updateWorkerStatus, setPendingAmbiguity, setPendingApproval, clearApprovalById, setPendingProposal, setFleetAgents, setMeetingRecordPrompt, bumpTasks, setTasksOpen, setToast]);
}
