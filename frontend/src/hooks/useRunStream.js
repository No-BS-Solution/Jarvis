import { useEffect, useRef, useState } from 'react';
import { runStreamUrl } from '../api';
import { useAppStore } from '../store/appStore';

const EVENT_TYPES = [
  'snapshot', 'step_update', 'tool_call', 'tool_result',
  'run_log', 'run_complete', 'ambiguity', 'worker_status',
];

/**
 * Subscribe to a run's live SSE stream. Returns run status, per-step status,
 * and a rolling log. Ambiguity events are surfaced to the global store so the
 * AmbiguityModal can render regardless of which pane is focused.
 */
export function useRunStream(runId) {
  const [status, setStatus] = useState(null);
  const [stepStatus, setStepStatus] = useState({}); // index -> {status, summary, screenshot_b64, error}
  const [log, setLog] = useState([]);
  const [preview, setPreview] = useState(null); // { kind:'image'|'text', label, content }
  const esRef = useRef(null);
  const setPendingAmbiguity = useAppStore((s) => s.setPendingAmbiguity);

  useEffect(() => {
    if (!runId) { setStatus(null); setStepStatus({}); setLog([]); setPreview(null); return; }

    const es = new EventSource(runStreamUrl(runId));
    esRef.current = es;

    const mergeStep = (i, patch) =>
      setStepStatus((prev) => ({ ...prev, [i]: { ...(prev[i] || {}), ...patch } }));

    const handlers = {
      snapshot: (d) => {
        setStatus(d.status);
        if (Array.isArray(d.log)) setLog(d.log);
        if (typeof d.current_step_index === 'number' && d.status === 'running') {
          mergeStep(d.current_step_index, { status: 'running' });
        }
      },
      step_update: (d) => mergeStep(d.step_index, {
        status: d.status,
        summary: d.summary,
        screenshot_b64: d.screenshot_b64,
        error: d.error,
      }),
      tool_call: (d) => {
        const inp = d.input || {};
        // Live "watch it work" preview of what it's producing right now.
        if (d.tool === 'create_note') {
          setPreview({ kind: 'text', label: `Writing note: ${inp.title || ''}`, content: inp.content || '' });
        } else if (d.tool === 'type_text' || d.tool === 'ui_type') {
          setPreview({ kind: 'text', label: 'Typing', content: inp.text || '' });
        } else if (d.tool === 'web_search') {
          setPreview({ kind: 'text', label: 'Searching the web', content: inp.query || '' });
        } else if (d.tool === 'read_emails' || d.tool === 'read_meetings') {
          setPreview({ kind: 'text', label: `Reading ${d.tool === 'read_emails' ? 'email' : 'meetings'}…`, content: '' });
        }
        setLog((l) => [...l, {
          ts: new Date().toISOString(), level: 'info',
          message: `→ ${d.tool}`, step_index: d.step_index,
        }]);
      },
      tool_result: (d) => {
        if (d.screenshot_b64) {
          mergeStep(d.step_index, { screenshot_b64: d.screenshot_b64 });
          setPreview({ kind: 'image', label: 'On screen', content: d.screenshot_b64 });
        }
        setLog((l) => [...l, {
          ts: new Date().toISOString(), level: 'info',
          message: `✓ ${d.tool}: ${d.summary || ''}`, step_index: d.step_index,
        }]);
      },
      run_log: (d) => { if (d.entry) setLog((l) => [...l, d.entry]); },
      run_complete: (d) => setStatus(d.status),
      worker_status: (d) => { if (d.status) setStatus((s) => (d.status === 'paused' ? 'paused' : s)); },
      ambiguity: (d) => setPendingAmbiguity(d),
    };

    EVENT_TYPES.forEach((type) => {
      es.addEventListener(type, (e) => {
        try {
          const data = JSON.parse(e.data);
          handlers[type]?.(data);
        } catch { /* ignore malformed */ }
      });
    });

    es.onerror = () => { /* browser auto-reconnects */ };

    return () => { es.close(); esRef.current = null; };
  }, [runId, setPendingAmbiguity]);

  return { status, stepStatus, log, preview };
}
