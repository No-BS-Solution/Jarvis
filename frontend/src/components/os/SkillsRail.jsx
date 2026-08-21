import React from 'react';
import { useAppStore } from '../../store/appStore';
import { useSkills } from '../../hooks/useSkills';
import { api } from '../../api';
import { scheduleLabel } from '../../utils';

/**
 * Left "ACTIVE SKILLS" glass rail. Each skill is a card; selected is highlighted
 * with a blue rule. "Teach new skill" sits at the bottom.
 */
export default function SkillsRail({ runningSkillId }) {
  const workers = useAppStore((s) => s.workers);
  const selectedWorkerId = useAppStore((s) => s.selectedWorkerId);
  const selectedSkillId = useAppStore((s) => s.selectedSkillId);
  const selectSkill = useAppStore((s) => s.selectSkill);
  const selectWorker = useAppStore((s) => s.selectWorker);
  const startTeaching = useAppStore((s) => s.startTeaching);

  const apprentice = workers.find((w) => w.id === selectedWorkerId) || workers[0] || null;
  const { skills } = useSkills(apprentice?.id);

  const subtitle = (sk) => {
    if (sk.id === runningSkillId) return 'Running seamlessly';
    if (sk.trigger_type === 'daily' || sk.trigger_type === 'weekly') return `Scheduled · ${scheduleLabel(sk)}`;
    if (/inbox|review/i.test(sk.name)) return 'Awaiting validation';
    if (/research/i.test(sk.name)) return 'Triggered via prompt';
    return 'Ready';
  };

  const teach = async () => {
    if (!apprentice) return;
    try { await api.startTeaching(apprentice.id); startTeaching(apprentice.id); } catch (e) { console.error(e); }
  };

  return (
    <div style={{
      width: 250, flexShrink: 0, display: 'flex', flexDirection: 'column',
      background: 'var(--glass-panel)', border: '1px solid var(--glass-border)',
      borderRadius: 'var(--radius-glass)', boxShadow: 'var(--glass-shadow)',
      backdropFilter: 'blur(24px)', WebkitBackdropFilter: 'blur(24px)', overflow: 'hidden',
    }}>
      <div style={{ padding: '14px 16px 8px', fontSize: 11, fontWeight: 700, letterSpacing: '0.06em', color: 'var(--ink-3)' }}>
        ACTIVE SKILLS
      </div>
      <div style={{ flex: 1, overflowY: 'auto', padding: '4px 10px', display: 'flex', flexDirection: 'column', gap: 6 }}>
        {skills.map((sk, i) => {
          const active = sk.id === (selectedSkillId || (skills[0] && skills[0].id));
          const running = sk.id === runningSkillId;
          return (
            <button key={sk.id}
              onClick={() => { if (apprentice) selectWorker(apprentice.id); selectSkill(sk.id); }}
              className="glass-hoverable"
              style={{
                textAlign: 'left', padding: '11px 13px', borderRadius: 14, cursor: 'pointer',
                background: active ? 'var(--glass-hover)' : 'transparent',
                border: active ? '1px solid var(--glass-border)' : '1px solid transparent',
                boxShadow: active ? '0 2px 10px rgba(30,30,50,0.08)' : 'none',
                borderLeft: active ? '3px solid var(--os-accent)' : '3px solid transparent',
                animation: 'slideInLeft 320ms var(--ease-ui) both',
                animationDelay: `${i * 55}ms`,
              }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                {running && <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'var(--run)' }} />}
                <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--ink)',
                  whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{sk.name}</span>
              </div>
              <div style={{ fontSize: 11, color: 'var(--ink-3)', marginTop: 2 }}>{subtitle(sk)}</div>
            </button>
          );
        })}
      </div>
      <div style={{ padding: 10 }}>
        <button onClick={teach} style={{
          width: '100%', padding: '11px', borderRadius: 14, cursor: 'pointer',
          background: 'rgba(60,60,70,0.9)', color: '#fff', border: 'none',
          fontSize: 13, fontWeight: 600, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
        }}>
          <span style={{ fontSize: 16 }}>+</span> Teach new skill
        </button>
      </div>
    </div>
  );
}
