/** Small shared UI helpers. */

const HUE_VARS = {
  amber: 'var(--hue-amber)',
  violet: 'var(--hue-violet)',
  cyan: 'var(--hue-cyan)',
  rose: 'var(--hue-rose)',
  emerald: 'var(--hue-emerald)',
  sky: 'var(--hue-sky)',
};

export function avatarColor(key) {
  return HUE_VARS[key] || HUE_VARS.amber;
}

export function initial(name) {
  return (name || '?').trim().charAt(0).toUpperCase();
}

export function relativeTime(iso) {
  if (!iso) return '—';
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return '—';
  const diff = Date.now() - then;
  const s = Math.round(diff / 1000);
  if (s < 60) return `${s}s ago`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.round(h / 24);
  return `${d}d ago`;
}

export function clockTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

/** Human-readable schedule chip label from a workflow. */
export function scheduleLabel(wf) {
  if (!wf) return 'Manual';
  const cfg = wf.trigger_config || {};
  const pad = (n) => String(n).padStart(2, '0');
  switch (wf.trigger_type) {
    case 'daily':
      return `Daily ${pad(cfg.hour ?? 9)}:${pad(cfg.minute ?? 0)}`;
    case 'weekly':
      return `Weekly ${(cfg.days || []).join(', ') || 'Mon'}`;
    case 'continuous':
      return `Every ${cfg.interval_minutes ?? 5}m`;
    case 'once':
      return 'Once';
    default:
      return 'Manual';
  }
}
