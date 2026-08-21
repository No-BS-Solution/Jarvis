import { create } from 'zustand';

export const useAppStore = create((set, get) => ({
  // ── Selection ──────────────────────────────────────────
  selectedWorkerId: null,
  selectWorker: (id) => set({ selectedWorkerId: id, viewMode: 'chat' }),

  // ── View ───────────────────────────────────────────────
  viewMode: 'welcome', // welcome | chat | onboard | teaching
  setViewMode: (mode) => set({ viewMode: mode }),

  // ── HUD ────────────────────────────────────────────────
  hudOpen: true,
  toggleHud: () => set((s) => ({ hudOpen: !s.hudOpen })),
  setHudOpen: (open) => set({ hudOpen: open }),

  // ── Settings panel ─────────────────────────────────────
  settingsOpen: false,
  setSettingsOpen: (open) => set({ settingsOpen: open }),

  // ── Notes panel ────────────────────────────────────────
  notesOpen: false,
  setNotesOpen: (open) => set({ notesOpen: open }),

  // ── Chat (center) ──────────────────────────────────────
  chatActive: false,
  setChatActive: (open) => set({ chatActive: open }),

  // ── Toast (transient pop-up) ───────────────────────────
  toast: null, // { text, tone }
  setToast: (toast) => set({ toast }),

  // ── Workers data ───────────────────────────────────────
  workers: [],
  setWorkers: (workers) => set({ workers }),
  updateWorkerStatus: (id, status, runId) =>
    set((s) => ({
      workers: s.workers.map((w) =>
        w.id === id ? { ...w, status, current_run_id: runId ?? w.current_run_id } : w
      ),
    })),

  // ── Active run (for the selected worker) ───────────────
  activeRunId: null,
  setActiveRunId: (id) => set({ activeRunId: id }),

  // ── Selected skill (workflow) within the apprentice ────
  selectedSkillId: null,
  selectSkill: (id) => set({ selectedSkillId: id, viewMode: 'chat' }),

  // ── Teaching mode ──────────────────────────────────────
  teachingActive: false,
  teachingWorkerId: null,
  teachingStepCount: 0,
  startTeaching: (workerId) =>
    set({ teachingActive: true, teachingWorkerId: workerId }),
  bumpTeachingSteps: () => set((s) => ({ teachingStepCount: s.teachingStepCount + 1 })),
  stopTeaching: () => set({ teachingActive: false, teachingWorkerId: null, teachingStepCount: 0 }),

  // ── Ambiguity interrupt ────────────────────────────────
  pendingAmbiguity: null, // { run_id, question, screenshot_b64, worker_name }
  setPendingAmbiguity: (a) => set({ pendingAmbiguity: a }),
  clearAmbiguity: () => set({ pendingAmbiguity: null }),

  // ── Approval gate ──────────────────────────────────────
  pendingApproval: null, // { approval_id, action, detail }
  setPendingApproval: (a) => set({ pendingApproval: a }),
  clearApproval: () => set({ pendingApproval: null }),

  // ── Helpers ────────────────────────────────────────────
  selectedWorker: () => {
    const { workers, selectedWorkerId } = get();
    return workers.find((w) => w.id === selectedWorkerId) || null;
  },
}));
