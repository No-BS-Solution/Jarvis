import React, { useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';

const SKILLS = [
  { icon: '📸', label: 'Screen' },
  { icon: '🌐', label: 'Browser' },
  { icon: '📁', label: 'Files' },
  { icon: '💻', label: 'Terminal' },
  { icon: '📅', label: 'Calendar' },
  { icon: '📧', label: 'Email' },
  { icon: '📝', label: 'Notes' },
  { icon: '🔍', label: 'Search' },
  { icon: '🔔', label: 'Reminders' },
  { icon: '🎵', label: 'Music' },
  { icon: '🗺️', label: 'Maps' },
  { icon: '👁', label: 'Vision' },
];

const TOOL_ICONS = {
  take_screenshot: '📸',
  get_calendar_events: '📅',
  get_emails: '📧',
  read_file: '📄',
  write_file: '✍️',
  list_directory: '📁',
  run_terminal_command: '💻',
  open_browser: '🌐',
  browser_search: '🔍',
  browser_agent: '🤖',
  create_note: '📝',
  set_reminder: '🔔',
  web_search: '🔍',
  get_weather: '🌤',
  open_app: '📱',
  play_music: '🎵',
};

export default function ContextPanel({ open, messages = [] }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    if (open && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages.length, open]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ x: -340, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          exit={{ x: -340, opacity: 0 }}
          transition={{ type: 'spring', damping: 25, stiffness: 250 }}
          style={{
            position: 'absolute', top: 0, left: 0,
            width: 340, height: '100%',
            background: 'rgba(7,9,16,0.98)',
            borderRight: '1px solid rgba(255,255,255,0.06)',
            backdropFilter: 'blur(20px)',
            zIndex: 5,
            display: 'flex', flexDirection: 'column',
          }}
        >
          {/* Header */}
          <div style={{
            padding: '62px 16px 14px',
            borderBottom: '1px solid rgba(255,255,255,0.05)',
            flexShrink: 0,
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 14 }}>
              <div style={{
                fontFamily: 'monospace', fontSize: 15, fontWeight: 800,
                letterSpacing: 3, color: '#0af',
              }}>JARVIS</div>
              <div style={{ flex: 1 }} />
              <div style={{
                fontFamily: 'monospace', fontSize: 9, letterSpacing: 0.8,
                color: '#4488aa',
                padding: '3px 9px', borderRadius: 12,
                background: 'rgba(0,130,255,0.07)',
                border: '1px solid rgba(0,130,255,0.15)',
                display: 'flex', alignItems: 'center', gap: 5,
              }}>
                <span style={{
                  width: 5, height: 5, borderRadius: '50%',
                  background: '#00b4ff', display: 'inline-block',
                  boxShadow: '0 0 5px #00b4ff88',
                }} />
                Claude AI
              </div>
            </div>

            {/* Skills chips — horizontal scroll */}
            <div style={{
              display: 'flex', gap: 4, overflowX: 'auto', paddingBottom: 2,
              scrollbarWidth: 'none', msOverflowStyle: 'none',
            }}>
              {SKILLS.map(skill => (
                <div key={skill.label} style={{
                  fontFamily: 'monospace', fontSize: 9,
                  padding: '3px 7px', borderRadius: 10,
                  background: 'rgba(255,255,255,0.025)',
                  border: '1px solid rgba(255,255,255,0.06)',
                  color: '#445566',
                  display: 'flex', alignItems: 'center', gap: 3,
                  flexShrink: 0, userSelect: 'none',
                }}>
                  <span style={{ fontSize: 10 }}>{skill.icon}</span>
                  <span>{skill.label}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Chat area */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '14px 12px 20px' }}>
            {messages.length === 0 ? (
              <div style={{
                fontFamily: 'monospace', fontSize: 12, color: '#2a3d4d',
                textAlign: 'center', marginTop: 60, lineHeight: 2,
              }}>
                No messages yet.<br />
                <span style={{ fontSize: 10, color: '#1e2d38' }}>
                  Tap the orb or type below.
                </span>
              </div>
            ) : (
              messages.map((msg, i) => (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  style={{
                    marginBottom: 14,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: msg.role === 'user' ? 'flex-end' : 'flex-start',
                  }}
                >
                  {/* Role label */}
                  <div style={{
                    fontFamily: 'monospace', fontSize: 9, letterSpacing: 1,
                    color: msg.role === 'user' ? '#2a5580' : '#1e4455',
                    marginBottom: 4, textTransform: 'uppercase',
                  }}>
                    {msg.role === 'user' ? 'You' : 'JARVIS'}
                  </div>

                  {/* Bubble */}
                  <div style={{
                    maxWidth: '90%',
                    padding: '9px 13px',
                    borderRadius: msg.role === 'user'
                      ? '12px 12px 4px 12px'
                      : '12px 12px 12px 4px',
                    background: msg.role === 'user'
                      ? 'rgba(0,140,255,0.09)'
                      : 'rgba(255,255,255,0.03)',
                    border: msg.role === 'user'
                      ? '1px solid rgba(0,140,255,0.18)'
                      : '1px solid rgba(255,255,255,0.06)',
                    fontFamily: 'monospace',
                    fontSize: 12,
                    color: msg.role === 'user' ? '#7ab8e8' : '#99aabb',
                    lineHeight: 1.6,
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                  }}>
                    {msg.text}
                  </div>

                  {/* Tool tags (JARVIS turns only) */}
                  {msg.role === 'jarvis' && msg.tools && msg.tools.length > 0 && (
                    <div style={{
                      display: 'flex', flexWrap: 'wrap', gap: 3,
                      marginTop: 5, maxWidth: '90%',
                    }}>
                      {[...new Set(msg.tools.map(t => t.tool))].map(tool => (
                        <span key={tool} style={{
                          fontFamily: 'monospace', fontSize: 9,
                          padding: '2px 6px', borderRadius: 8,
                          background: 'rgba(0,170,255,0.05)',
                          border: '1px solid rgba(0,170,255,0.1)',
                          color: '#2d5566',
                        }}>
                          {TOOL_ICONS[tool] || '🔧'} {tool.replace(/_/g, ' ')}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Timestamp */}
                  <div style={{
                    fontFamily: 'monospace', fontSize: 9,
                    color: '#1e2d38', marginTop: 4,
                  }}>
                    {new Date(msg.ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </div>
                </motion.div>
              ))
            )}
            <div ref={bottomRef} />
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
