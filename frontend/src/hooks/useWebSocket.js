import { useState, useEffect, useRef, useCallback } from 'react';
import { useAppStore } from '../store/appStore';
import { LEAVES_JARVIS, humanizeTool } from '../activity';

/**
 * JARVIS WebSocket hook.
 *
 * Manages the connection to the FastAPI backend and
 * exposes reactive state for the entire UI.
 */
export function useWebSocket(url, { loadHistory = true } = {}) {
  const wsRef = useRef(null);
  const reconnectTimer = useRef(null);
  const idRef = useRef(0); // generation counter — ignore stale sockets

  // Connection status
  const [status, setStatus] = useState('disconnected'); // disconnected | connecting | connected

  // App state machine
  const [state, setState] = useState('idle');
  // idle → listening → transcribing → thinking → speaking → idle

  // Data
  const [transcript, setTranscript] = useState('');    // last STT result
  const [response, setResponse] = useState('');        // Claude's response (streamed)
  const [toolCalls, setToolCalls] = useState([]);      // {tool, input, result}
  const [integrations, setIntegrations] = useState({}); // from STATUS message
  const [error, setError] = useState(null);
  const [messages, setMessages] = useState([]);         // persistent chat history
  // Full {tool, input, result, ts} objects for the in-flight turn. Source of
  // truth — mirrored into `toolCalls` state for rendering and snapshotted onto
  // the assistant message when the turn completes.
  const pendingToolsRef = useRef([]);

  // Whether the agent has stepped out to the real desktop this turn (so we only
  // fire the step-aside / native toast once, and only bring back if we left).
  const leftJarvisRef = useRef(false);

  // Latest token/cost usage for the in-flight turn (attached to the reply).
  const usageRef = useRef(null);

  const setAgentControlling = useAppStore((s) => s.setAgentControlling);

  // TTS audio callback — set by App.jsx
  const onTtsAudioRef = useRef(null);
  // Stop TTS playback callback — set by App.jsx for barge-in
  const onStopTtsRef = useRef(null);

  /* ── Send message ─────────────────────────────────── */
  const send = useCallback((msg) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      if (msg.type === 'text_input' && msg.data?.text) {
        setMessages(prev => [...prev, { role: 'user', text: msg.data.text, ts: Date.now() }]);
        pendingToolsRef.current = [];
        leftJarvisRef.current = false;
        setToolCalls([]);
      }
      wsRef.current.send(JSON.stringify(msg));
    }
  }, []);

  /* ── Load / clear the visible conversation (chat sessions) ─────── */
  const loadMessages = useCallback((list) => {
    setMessages((list || []).map((m) => ({
      role: m.role === 'jarvis' ? 'jarvis' : 'user',
      text: m.text,
      ts: m.ts ? (new Date(m.ts).getTime() || Date.now()) : Date.now(),
    })));
    setResponse('');
    setToolCalls([]);
    pendingToolsRef.current = [];
  }, []);

  const clearMessages = useCallback(() => {
    setMessages([]);
    setResponse('');
    setToolCalls([]);
    pendingToolsRef.current = [];
  }, []);

  /* ── Connect ──────────────────────────────────────── */
  const connect = useCallback(() => {
    // Bump generation — any events from older sockets will be ignored
    const myId = ++idRef.current;

    // Close any leftover socket
    if (wsRef.current) {
      wsRef.current.onopen = null;
      wsRef.current.onclose = null;
      wsRef.current.onerror = null;
      wsRef.current.onmessage = null;
      // Only close if OPEN — avoid browser warning on CONNECTING sockets
      if (wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.close();
      }
      wsRef.current = null;
    }

    setStatus('connecting');
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      if (myId !== idRef.current) return; // stale
      setStatus('connected');
      setError(null);
      console.log('[JARVIS] Connected');
    };

    ws.onclose = () => {
      if (myId !== idRef.current) return; // stale — stay quiet
      setStatus('disconnected');
      setState('idle');
      console.log('[JARVIS] Disconnected — reconnecting in 3s');
      reconnectTimer.current = setTimeout(connect, 3000);
    };

    ws.onerror = () => {
      if (myId !== idRef.current) return; // stale — stay quiet
      console.error('[JARVIS] WebSocket error');
      setError('Connection error');
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        handleMessage(msg);
      } catch (e) {
        console.error('[JARVIS] Bad message', e);
      }
    };
  }, [url]);

  /* ── Message handler ──────────────────────────────── */
  const handleMessage = useCallback((msg) => {
    const { type, data } = msg;

    switch (type) {
      case 'status':
        setIntegrations(data.integrations || {});
        break;

      case 'listening':
        setState(data.active ? 'listening' : 'idle');
        if (data.active) {
          setTranscript('');
          setResponse('');
          setToolCalls([]);
          pendingToolsRef.current = [];
          leftJarvisRef.current = false;
        }
        break;

      case 'transcribing':
        setState('transcribing');
        break;

      case 'transcript':
        setTranscript(data.text || '');
        if (data.empty) setState('idle');
        else if (data.text) {
          setMessages(prev => [...prev, { role: 'user', text: data.text, ts: Date.now() }]);
        }
        break;

      case 'thinking':
        setState('thinking');
        setResponse('');
        // Every window gets this broadcast. Show the user's message here too so
        // the main window and the floating widget stay in sync. Dedupe: the
        // window that sent it already added it optimistically (send()), so skip
        // if the last message is the same user text.
        if (data?.query) {
          setMessages(prev => {
            const last = prev[prev.length - 1];
            if (last && last.role === 'user' && last.text === data.query) return prev;
            return [...prev, { role: 'user', text: data.query, ts: Date.now() }];
          });
        }
        // Don't clear toolCalls here — multi-step tool loops need to keep previous calls visible
        break;

      case 'tool_call': {
        const entry = { tool: data.tool, input: data.input, result: null, ts: Date.now() };
        pendingToolsRef.current = [...pendingToolsRef.current, entry];
        setToolCalls(pendingToolsRef.current.slice());

        // First time JARVIS leaves to drive the real desktop this turn: step the
        // window aside so the user watches the actual app, not a mirror of it.
        if (LEAVES_JARVIS.has(data.tool) && !leftJarvisRef.current) {
          leftJarvisRef.current = true;
          const { label } = humanizeTool(data.tool, data.input);
          setAgentControlling({ label });
          if (typeof window !== 'undefined' && window.jarvis) {
            try { window.jarvis.stepAside?.(); } catch { /* noop */ }
          }
        }
        break;
      }

      case 'tool_result': {
        const list = pendingToolsRef.current;
        for (let i = list.length - 1; i >= 0; i--) {
          if (list[i].tool === data.tool && list[i].result == null) {
            list[i] = { ...list[i], result: data.summary };
            break;
          }
        }
        setToolCalls(list.slice());
        break;
      }

      case 'browser_step': {
        // Fold browser-agent progress into its tool entry.
        const list = pendingToolsRef.current;
        for (let i = list.length - 1; i >= 0; i--) {
          if (list[i].tool === 'browser_agent') {
            list[i] = {
              ...list[i],
              browserStep: data.step,
              browserSummary: data.summary,
              browserUrl: data.url,
            };
            break;
          }
        }
        setToolCalls(list.slice());
        break;
      }

      case 'response_text':
        setState('responding');
        setResponse(prev => prev + (data.chunk || ''));
        break;

      case 'usage':
        usageRef.current = data;
        break;

      case 'response_done': {
        const leftJarvis = leftJarvisRef.current;
        if (data.text) {
          setResponse(data.text);
          setMessages(prev => [...prev, {
            role: 'jarvis',
            text: data.text,
            ts: Date.now(),
            tools: pendingToolsRef.current.slice(),
            usage: usageRef.current,
          }]);
        }
        usageRef.current = null;
        // The turn is over — stop treating the desktop as "controlled" and bring
        // JARVIS back to the front so you see the result. Native toast only when
        // it actually left (so plain chat replies don't nag you).
        setAgentControlling(null);
        if (typeof window !== 'undefined' && window.jarvis) {
          try { window.jarvis.focusWindow?.(); } catch { /* noop */ }
          if (leftJarvis && data.text) {
            try {
              const snippet = (data.text || '').replace(/\s+/g, ' ').trim().slice(0, 160);
              window.jarvis.notify?.({ title: 'JARVIS', body: snippet || 'Task finished — open JARVIS.' });
            } catch { /* noop */ }
          }
        }
        pendingToolsRef.current = [];
        leftJarvisRef.current = false;
        setState('idle');
        break;
      }

      case 'speaking':
        if (data.active) setState('speaking');
        break;

      case 'tts_audio':
        if (onTtsAudioRef.current && data.audio) {
          onTtsAudioRef.current(data.audio);
        }
        break;

      case 'tts_done':
        setState('idle');
        break;

      case 'stop_tts':
        // Barge-in: backend says stop playback (user started speaking)
        // Audio cleanup is handled by App.jsx via stopTtsPlayback
        break;

      case 'error':
        setError(data.message);
        setState('idle');
        // Show the error in the transcript so a failed turn is never silent.
        if (data.message) {
          setMessages(prev => [...prev, { role: 'jarvis', text: `⚠️ ${data.message}`, ts: Date.now(), isError: true }]);
        }
        // Stuck — surface JARVIS so the user sees what went wrong.
        setAgentControlling(null);
        if (leftJarvisRef.current && typeof window !== 'undefined' && window.jarvis) {
          try { window.jarvis.focusWindow?.(); } catch { /* noop */ }
          try { window.jarvis.notify?.({ title: 'JARVIS needs you', body: (data.message || 'Something went wrong.').slice(0, 160) }); } catch { /* noop */ }
        }
        leftJarvisRef.current = false;
        break;

      default:
        console.log('[JARVIS] Unknown message type:', type);
    }
  }, [setAgentControlling]);

  /* ── Load persistent history on mount ────────────────── */
  useEffect(() => {
    if (!loadHistory) return;   // worker chats start fresh, not from old global history
    fetch('http://localhost:8000/history?limit=200')
      .then(r => r.json())
      .then(res => {
        if (res.messages?.length) {
          setMessages(res.messages.map(m => ({
            role: m.role === 'jarvis' ? 'jarvis' : 'user',
            text: m.text,
            ts: new Date(m.ts).getTime(),
          })));
        }
      })
      .catch(() => {});
  }, [loadHistory]);

  /* ── Lifecycle ────────────────────────────────────── */
  useEffect(() => {
    connect();
    return () => {
      // Bump generation so the closing socket's events are ignored
      idRef.current++;
      clearTimeout(reconnectTimer.current);
      if (wsRef.current) {
        const ws = wsRef.current;
        ws.onopen = null;
        ws.onclose = null;
        ws.onerror = null;
        ws.onmessage = null;
        // Only close if already OPEN; if still CONNECTING, let it
        // die on its own — calling close() in CONNECTING state
        // triggers the browser's "closed before established" warning.
        if (ws.readyState === WebSocket.OPEN) {
          ws.close();
        }
        wsRef.current = null;
      }
    };
  }, [connect]);

  return {
    status,
    state,
    transcript,
    response,
    toolCalls,
    integrations,
    messages,
    error,
    send,
    loadMessages,
    clearMessages,
    onTtsAudioRef,
    onStopTtsRef,
  };
}
