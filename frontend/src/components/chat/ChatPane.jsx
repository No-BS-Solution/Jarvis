import React, { useCallback, useEffect, useRef } from 'react';
import { useWebSocket } from '../../hooks/useWebSocket';
import { useAppStore } from '../../store/appStore';
import MessageBubble, { ToolCallCard } from './MessageBubble';
import InputBar from './InputBar';
import StatusDot from '../shared/StatusDot';
import Button from '../shared/Button';
import { Eye } from '../shared/Icons';
import { avatarColor, initial } from '../../utils';

/**
 * Chat surface for talking to a worker. Uses the existing voice WebSocket
 * (STT/TTS still work) and renders the streamed response plus live tool calls.
 */
export default function ChatPane({ worker }) {
  const {
    state, response, toolCalls, messages, send, onTtsAudioRef, onStopTtsRef,
  } = useWebSocket('ws://localhost:8000/ws', { loadHistory: false });

  const setHudOpen = useAppStore((s) => s.setHudOpen);
  const scrollRef = useRef(null);

  // ── audio playback (barge-in aware) ──
  const audioQueueRef = useRef([]);
  const isPlayingRef = useRef(false);
  const currentAudioRef = useRef(null);

  const stopTtsPlayback = useCallback(() => {
    if (currentAudioRef.current) {
      currentAudioRef.current.pause();
      currentAudioRef.current = null;
    }
    audioQueueRef.current = [];
    isPlayingRef.current = false;
  }, []);

  const playNext = useCallback(() => {
    if (isPlayingRef.current || audioQueueRef.current.length === 0) return;
    isPlayingRef.current = true;
    const blob = audioQueueRef.current.shift();
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    currentAudioRef.current = audio;
    const done = () => {
      URL.revokeObjectURL(url);
      currentAudioRef.current = null;
      isPlayingRef.current = false;
      playNext();
    };
    audio.onended = done;
    audio.onerror = done;
    audio.play().catch(done);
  }, []);

  useEffect(() => {
    onStopTtsRef.current = stopTtsPlayback;
    return () => { onStopTtsRef.current = null; };
  }, [stopTtsPlayback, onStopTtsRef]);

  useEffect(() => {
    onTtsAudioRef.current = (b64) => {
      try {
        const bin = atob(b64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        audioQueueRef.current.push(new Blob([bytes], { type: 'audio/mpeg' }));
        playNext();
      } catch (e) { console.error(e); }
    };
    return () => { onTtsAudioRef.current = null; };
  }, [playNext, onTtsAudioRef]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, response, toolCalls]);

  const handleSend = (text) => {
    stopTtsPlayback();
    send({ type: 'text_input', data: { text } });
  };

  const toggleVoice = () => {
    if (state === 'listening' || state === 'transcribing') {
      send({ type: 'stop_listening' });
    } else {
      stopTtsPlayback();
      send({ type: 'start_listening' });
    }
  };

  const busy = ['thinking', 'responding'].includes(state);
  const hue = avatarColor(worker.avatar_color);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', minWidth: 0, flex: 1 }}>
      {/* header */}
      <div style={{
        height: 48, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 10,
        padding: '0 16px', borderBottom: '1px solid var(--border-subtle)',
      }}>
        <span style={{
          width: 24, height: 24, borderRadius: 'var(--radius-sm)', background: hue,
          color: 'var(--text-inverse)', display: 'flex', alignItems: 'center',
          justifyContent: 'center', fontWeight: 700, fontSize: 12,
        }}>{initial(worker.name)}</span>
        <span style={{ fontSize: 14, fontWeight: 600 }}>{worker.name}</span>
        <StatusDot status={worker.status} />
        <span style={{ flex: 1 }} />
        <Button variant="ghost" size="sm" icon={<Eye size={13} />} onClick={() => setHudOpen(true)}>
          View Skill
        </Button>
      </div>

      {/* messages */}
      <div ref={scrollRef} style={{
        flex: 1, overflowY: 'auto', padding: 16, display: 'flex',
        flexDirection: 'column', gap: 12,
      }}>
        {messages.length === 0 && (
          <div style={{ margin: 'auto', textAlign: 'center', color: 'var(--text-dim)', fontSize: 13 }}>
            Ask {worker.name} to do something, or run its workflow from the panel on the right.
          </div>
        )}
        {messages.map((m, i) => (
          <MessageBubble key={i} role={m.role === 'jarvis' ? 'assistant' : 'user'} text={m.text} tools={m.tools} />
        ))}

        {/* live tool calls for the in-flight turn */}
        {busy && toolCalls.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4, maxWidth: '78%' }}>
            {toolCalls.map((t, i) => <ToolCallCard key={i} tool={t.tool} summary={t.result || t.input} />)}
          </div>
        )}
        {state === 'responding' && response && (
          <MessageBubble role="assistant" text={response} />
        )}
        {state === 'thinking' && (
          <div style={{ fontSize: 12, color: 'var(--text-dim)', paddingLeft: 4 }}>Thinking…</div>
        )}
      </div>

      <InputBar
        onSend={handleSend}
        onToggleVoice={toggleVoice}
        listening={state === 'listening' || state === 'transcribing'}
      />
    </div>
  );
}
