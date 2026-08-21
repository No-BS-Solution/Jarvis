import React from 'react';
import { useAppStore } from '../../store/appStore';
import ChatPane from '../chat/ChatPane';
import WorkerOnboard from '../workers/WorkerOnboard';
import WorkerDetail from '../workers/WorkerDetail';
import Button from '../shared/Button';
import { Robot, Plus } from '../shared/Icons';

export default function MainPane() {
  const viewMode = useAppStore((s) => s.viewMode);
  const setViewMode = useAppStore((s) => s.setViewMode);
  const worker = useAppStore((s) => s.workers.find((w) => w.id === s.selectedWorkerId) || null);

  let content;
  if (viewMode === 'onboard') {
    content = <WorkerOnboard />;
  } else if (!worker) {
    content = <Welcome onHire={() => setViewMode('onboard')} />;
  } else if (viewMode === 'edit') {
    content = <WorkerDetail worker={worker} />;
  } else {
    content = <ChatPane worker={worker} />;
  }

  return (
    <main style={{
      flex: 1, minWidth: 0, height: '100%', display: 'flex',
      flexDirection: 'column', background: 'var(--bg-base)',
    }}>
      {content}
    </main>
  );
}

function Welcome({ onHire }) {
  return (
    <div style={{
      flex: 1, display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center', gap: 20, padding: 24,
    }}>
      <div style={{
        width: 64, height: 64, borderRadius: 'var(--radius-lg)',
        background: 'var(--accent-dim)', color: 'var(--accent)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        <Robot size={32} />
      </div>
      <div style={{ textAlign: 'center' }}>
        <div style={{ fontSize: 22, fontWeight: 600, marginBottom: 6 }}>Hire your first AI worker</div>
        <div style={{ fontSize: 13, color: 'var(--text-secondary)', maxWidth: 380 }}>
          Define a job, grant app access, teach or describe the workflow, and let it run
          in the background — on a schedule or on demand.
        </div>
      </div>
      <Button variant="primary" size="lg" icon={<Plus size={16} />} onClick={onHire}>
        Get Started
      </Button>
    </div>
  );
}
