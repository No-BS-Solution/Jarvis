import React, { useState } from 'react';
import { api } from '../../api';
import { useAppStore } from '../../store/appStore';
import { useWorkers } from '../../hooks/useWorkers';
import Button from '../shared/Button';
import WorkflowBuilder from '../workflows/WorkflowBuilder';
import { Plus, X as XIcon, Check } from '../shared/Icons';

const STEPS = ['Name & Role', 'App Access', 'Teach or Describe', 'Schedule'];

export default function WorkerOnboard() {
  const { refresh } = useWorkers();
  const selectWorker = useAppStore((s) => s.selectWorker);
  const setViewMode = useAppStore((s) => s.setViewMode);
  const startTeaching = useAppStore((s) => s.startTeaching);

  const [step, setStep] = useState(0);
  const [name, setName] = useState('');
  const [role, setRole] = useState('');
  const [workerId, setWorkerId] = useState(null);
  const [apps, setApps] = useState([]); // {app_name, username, password}
  const [steps, setSteps] = useState([]);
  const [describe, setDescribe] = useState('');
  const [parsing, setParsing] = useState(false);
  const [trigger, setTrigger] = useState({ type: 'manual', config: {} });
  const [busy, setBusy] = useState(false);

  const next = async () => {
    if (step === 0) {
      if (!name.trim()) return;
      setBusy(true);
      try {
        const res = await api.createWorker({ name: name.trim(), role_description: role.trim() });
        setWorkerId(res.worker.id);
        await refresh();
        setStep(1);
      } finally { setBusy(false); }
      return;
    }
    setStep((s) => Math.min(s + 1, 3));
  };

  const back = () => setStep((s) => Math.max(s - 1, 0));

  const parseDescription = async () => {
    if (!describe.trim()) return;
    setParsing(true);
    try {
      const res = await api.parseWorkflow(describe.trim());
      setSteps(res.steps || []);
    } finally { setParsing(false); }
  };

  const beginTeaching = async () => {
    try {
      await api.startTeaching(workerId);
      startTeaching(workerId);
      selectWorker(workerId);
      setViewMode('chat');
    } catch (e) { console.error(e); }
  };

  const launch = async () => {
    setBusy(true);
    try {
      await api.saveWorkflow(workerId, {
        name: `${name} workflow`,
        steps,
        trigger_type: trigger.type,
        trigger_config: trigger.config,
      });
      await refresh();
      selectWorker(workerId);
      setViewMode('chat');
    } finally { setBusy(false); }
  };

  return (
    <div style={{ flex: 1, overflowY: 'auto', display: 'flex', justifyContent: 'center' }}>
      <div style={{ width: 640, maxWidth: '90%', padding: '32px 0 64px' }}>
        {/* step indicator */}
        <div style={{ display: 'flex', gap: 8, marginBottom: 28 }}>
          {STEPS.map((label, i) => (
            <div key={i} style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div style={{
                height: 3, borderRadius: 2,
                background: i <= step ? 'var(--accent)' : 'var(--border-default)',
                transition: 'background var(--duration-ui) var(--ease-ui)',
              }} />
              <span style={{ fontSize: 11, color: i === step ? 'var(--text-primary)' : 'var(--text-dim)' }}>
                {label}
              </span>
            </div>
          ))}
        </div>

        {step === 0 && (
          <Section title="Hire a new worker">
            <input
              autoFocus value={name} placeholder="Worker name"
              onChange={(e) => setName(e.target.value)}
              style={{ ...bigInput }}
            />
            <label style={fieldLabel}>What is this worker's single primary job?</label>
            <textarea
              value={role} rows={3}
              placeholder="Monitors our Gmail support inbox, checks order status in Shopify, and responds to common questions using FAQ templates."
              onChange={(e) => setRole(e.target.value)}
              style={{ ...textArea }}
            />
          </Section>
        )}

        {step === 1 && (
          <Section title="App access">
            <p style={{ fontSize: 12, color: 'var(--text-dim)', marginBottom: 6 }}>
              This worker needs the same access a new employee would. Credentials are encrypted at rest.
            </p>
            <AppAccess workerId={workerId} apps={apps} setApps={setApps} />
          </Section>
        )}

        {step === 2 && (
          <Section title="Teach or describe the task">
            <div style={{ display: 'flex', gap: 12, marginBottom: 16 }}>
              <OptionCard
                title="Describe it" subtitle="I'll type out the steps"
                active={steps.length > 0}
                onClick={() => document.getElementById('describe-box')?.focus()}
              />
              <OptionCard
                title="Teach it" subtitle="I'll do it and you'll watch"
                onClick={beginTeaching}
              />
            </div>
            <textarea
              id="describe-box" value={describe} rows={3}
              placeholder="Describe the workflow in plain language…"
              onChange={(e) => setDescribe(e.target.value)}
              style={{ ...textArea, marginBottom: 8 }}
            />
            <Button variant="ghost" onClick={parseDescription} disabled={parsing || !describe.trim()}>
              {parsing ? 'Generating steps…' : 'Generate steps'}
            </Button>
            {steps.length > 0 && (
              <div style={{ marginTop: 16 }}>
                <WorkflowBuilder steps={steps} onChange={setSteps} />
              </div>
            )}
          </Section>
        )}

        {step === 3 && (
          <Section title="Schedule">
            <SchedulePicker trigger={trigger} setTrigger={setTrigger} />
          </Section>
        )}

        {/* nav */}
        <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 28 }}>
          <Button variant="ghost" onClick={step === 0 ? () => setViewMode('welcome') : back}>
            {step === 0 ? 'Cancel' : 'Back'}
          </Button>
          {step < 3 ? (
            <Button variant="primary" onClick={next} disabled={busy || (step === 0 && !name.trim())}>
              {busy ? 'Working…' : 'Continue'}
            </Button>
          ) : (
            <Button variant="primary" size="lg" onClick={launch} disabled={busy}>
              {busy ? 'Launching…' : 'Launch Worker'}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

/* ── sub-components ─────────────────────────────────────────── */
function Section({ title, children }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <h2 style={{ fontSize: 20, fontWeight: 600 }}>{title}</h2>
      {children}
    </div>
  );
}

function OptionCard({ title, subtitle, active, onClick }) {
  const [hover, setHover] = useState(false);
  return (
    <button
      onClick={onClick}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        flex: 1, height: 80, textAlign: 'left', padding: 16, cursor: 'pointer',
        background: active ? 'var(--accent-dim)' : 'var(--bg-surface)',
        border: `1px solid ${active ? 'var(--accent)' : 'var(--border-default)'}`,
        borderRadius: 'var(--radius-md)', color: 'var(--text-primary)',
        transform: hover ? 'translateY(-2px)' : 'none',
        transition: 'all 150ms var(--ease-ui)',
      }}
    >
      <div style={{ fontSize: 14, fontWeight: 600 }}>{title}</div>
      <div style={{ fontSize: 12, color: 'var(--text-dim)', marginTop: 4 }}>{subtitle}</div>
    </button>
  );
}

function AppAccess({ workerId, apps, setApps }) {
  const [form, setForm] = useState({ app_name: '', username: '', password: '' });
  const [saved, setSaved] = useState([]);

  const save = async () => {
    if (!form.app_name.trim()) return;
    await api.saveCredential(workerId, form);
    setSaved((s) => [...s, form.app_name]);
    setApps((a) => [...a, { app_name: form.app_name }]);
    setForm({ app_name: '', username: '', password: '' });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {saved.map((a, i) => (
        <div key={i} style={{
          display: 'flex', alignItems: 'center', gap: 8, padding: '8px 12px',
          background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-sm)',
        }}>
          <span style={{ color: 'var(--status-success)', display: 'flex' }}><Check size={14} /></span>
          <span style={{ fontSize: 13 }}>{a}</span>
        </div>
      ))}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr auto', gap: 8 }}>
        <input placeholder="App (e.g. Gmail)" value={form.app_name}
          onChange={(e) => setForm({ ...form, app_name: e.target.value })} style={smallInput} />
        <input placeholder="Username" value={form.username}
          onChange={(e) => setForm({ ...form, username: e.target.value })} style={smallInput} />
        <input placeholder="Password" type="password" value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} style={smallInput} />
        <Button variant="ghost" icon={<Plus size={14} />} onClick={save}>Add</Button>
      </div>
    </div>
  );
}

function SchedulePicker({ trigger, setTrigger }) {
  const opts = [
    { key: 'once', label: 'Once' },
    { key: 'daily', label: 'Daily' },
    { key: 'weekly', label: 'Weekly' },
    { key: 'continuous', label: 'Continuous' },
  ];
  const pad = (n) => String(n).padStart(2, '0');
  const cfg = trigger.config || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 8 }}>
        {opts.map((o) => (
          <button key={o.key}
            onClick={() => setTrigger({ type: o.key, config: o.key === 'continuous' ? { interval_minutes: 5 } : { hour: 9, minute: 0 } })}
            style={{
              height: 56, cursor: 'pointer', fontSize: 13, fontWeight: 600,
              background: trigger.type === o.key ? 'var(--accent-dim)' : 'var(--bg-surface)',
              border: `1px solid ${trigger.type === o.key ? 'var(--accent)' : 'var(--border-default)'}`,
              borderRadius: 'var(--radius-md)',
              color: trigger.type === o.key ? 'var(--accent)' : 'var(--text-secondary)',
            }}>
            {o.label}
          </button>
        ))}
      </div>

      {(trigger.type === 'daily' || trigger.type === 'weekly') && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <label style={{ fontSize: 12, color: 'var(--text-dim)' }}>Time</label>
          <input type="time" value={`${pad(cfg.hour ?? 9)}:${pad(cfg.minute ?? 0)}`}
            onChange={(e) => {
              const [h, m] = e.target.value.split(':').map(Number);
              setTrigger({ ...trigger, config: { ...cfg, hour: h, minute: m } });
            }}
            style={smallInput} />
        </div>
      )}
      {trigger.type === 'continuous' && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <label style={{ fontSize: 12, color: 'var(--text-dim)' }}>Every</label>
          <input type="number" min={1} value={cfg.interval_minutes ?? 5}
            onChange={(e) => setTrigger({ ...trigger, config: { interval_minutes: Number(e.target.value) } })}
            style={{ ...smallInput, width: 80 }} />
          <span style={{ fontSize: 12, color: 'var(--text-dim)' }}>minutes</span>
        </div>
      )}
    </div>
  );
}

/* ── styles ─────────────────────────────────────────────────── */
const bigInput = {
  width: '100%', padding: '12px 14px', fontSize: 24, fontWeight: 600,
  background: 'var(--bg-surface)', border: '1px solid var(--border-default)',
  borderRadius: 'var(--radius-md)', color: 'var(--text-primary)', outline: 'none',
};
const textArea = {
  width: '100%', padding: '10px 12px', fontSize: 13, resize: 'vertical',
  background: 'var(--bg-surface)', border: '1px solid var(--border-default)',
  borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)', outline: 'none',
};
const smallInput = {
  padding: '8px 10px', fontSize: 13,
  background: 'var(--bg-surface)', border: '1px solid var(--border-default)',
  borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)', outline: 'none',
};
const fieldLabel = { fontSize: 12, color: 'var(--text-dim)', marginTop: 4 };
