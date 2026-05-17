
const SERVICE_LABELS = {
  whisper:       'Whisper STT',
  tts:           'Text-to-Speech',
  browser:       'Browser Agent',
  filesystem:    'File System',
  terminal:      'Terminal',
  screen_vision: 'Screen Vision',
};

function dotColor(info) {
  if (!info) return '#334455';
  if (info === true || info?.status === 'ok') return '#00e676';
  if (info?.status === 'failed') return '#ff4444';
  return '#334455';
}

function dotTitle(key, info) {
  const label = SERVICE_LABELS[key];
  if (!info) return `${label}: Not configured`;
  if (info === true || info?.status === 'ok') return `${label}: ${info?.message || 'Active'}`;
  if (info?.status === 'failed') return `${label}: ${info?.message || 'Error'}`;
  return `${label}: Not configured`;
}

export default function StatusBar({ connectionStatus, integrations = {} }) {
  return (
    <div style={{
      position: 'absolute', top: 16, right: 16,
      display: 'flex', alignItems: 'center', gap: 10,
      zIndex: 10,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
        {Object.keys(SERVICE_LABELS).map(key => {
          const color = dotColor(integrations[key]);
          return (
            <div
              key={key}
              title={dotTitle(key, integrations[key])}
              style={{
                width: 6, height: 6, borderRadius: '50%',
                background: color,
                opacity: color === '#334455' ? 0.35 : 0.8,
              }}
            />
          );
        })}
      </div>
      <div style={{
        padding: '5px 14px', borderRadius: 20, fontSize: 10,
        fontFamily: 'monospace',
        background: connectionStatus === 'connected' ? 'rgba(0,130,255,0.07)' : 'rgba(255,80,80,0.06)',
        border: `1px solid ${connectionStatus === 'connected' ? 'rgba(0,130,255,0.18)' : 'rgba(255,80,80,0.15)'}`,
        display: 'flex', alignItems: 'center', gap: 6,
      }}>
        <span style={{ color: '#0af', fontWeight: 700, letterSpacing: 2 }}>JARVIS</span>
        <span style={{ color: '#1e3a50' }}>·</span>
        <span style={{ color: '#336688', letterSpacing: 0.5 }}>Claude AI</span>
        <span style={{
          width: 5, height: 5, borderRadius: '50%', flexShrink: 0,
          background: connectionStatus === 'connected' ? '#00e676' : '#ff4444',
          boxShadow: connectionStatus === 'connected' ? '0 0 5px #00e67666' : 'none',
        }} />
      </div>
    </div>
  );
}
