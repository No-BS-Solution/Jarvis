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

  // ── Side icon rail (slide-in drawer) ───────────────────
  railOpen: false, // pinned-open; hover also peeks it open (see IconRail)
  toggleRail: () => set((s) => ({ railOpen: !s.railOpen })),
  setRailOpen: (open) => set({ railOpen: open }),

  // ── Background-agent fleet (live indicator) ────────────
  fleetAgents: [], // [{ id, status, task, elapsed_s, cost_usd, result }]
  setFleetAgents: (agents) => set({ fleetAgents: Array.isArray(agents) ? agents : [] }),

  // ── Meeting "want me to record this?" prompt ────────────
  meetingRecordPrompt: null, // { title } | null
  setMeetingRecordPrompt: (v) => set({ meetingRecordPrompt: v }),

  // ── Notes panel ────────────────────────────────────────
  notesOpen: false,
  setNotesOpen: (open) => set({ notesOpen: open }),

  // ── Tasks panel (todo list) ────────────────────────────
  tasksOpen: false,
  setTasksOpen: (open) => set({ tasksOpen: open }),
  tasksVersion: 0, // bumped on a tasks_update event so an open panel refetches
  bumpTasks: () => set((s) => ({ tasksVersion: s.tasksVersion + 1 })),

  // ── Chat history panel + command bridge to ChatDock ─────
  chatHistoryOpen: false,
  setChatHistoryOpen: (open) => set({ chatHistoryOpen: open }),
  // ChatDock consumes this: {type:'open', id} | {type:'new'}
  chatCommand: null,
  sendChatCommand: (cmd) => set({ chatCommand: { ...cmd, nonce: Date.now() } }),
  clearChatCommand: () => set({ chatCommand: null }),

  // ── Chat (center) ──────────────────────────────────────
  chatActive: false,
  setChatActive: (open) => set({ chatActive: open }),

  // ── Toast (transient pop-up) ───────────────────────────
  toast: null, // { text, tone }
  setToast: (toast) => set({ toast }),

  // ── Agent controlling the real desktop ─────────────────
  // Set while JARVIS is out driving the browser / another app. The window
  // steps aside so you watch the real screen; it pops back when done/stuck.
  agentControlling: null, // { label } | null
  setAgentControlling: (v) => set({ agentControlling: v }),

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

  // ── Approval gate (a QUEUE — parallel tasks can each need approval) ──
  // The modal shows the head of the queue; resolving it reveals the next one.
  approvalQueue: [], // [{ approval_id, action, detail }]
  setPendingApproval: (a) =>
    set((s) => (
      // de-dupe by approval_id so a re-broadcast doesn't double-enqueue
      s.approvalQueue.some((x) => x.approval_id === a.approval_id)
        ? s
        : { approvalQueue: [...s.approvalQueue, a] }
    )),
  clearApproval: () => set((s) => ({ approvalQueue: s.approvalQueue.slice(1) })),
  clearApprovalById: (id) =>
    set((s) => ({ approvalQueue: s.approvalQueue.filter((x) => x.approval_id !== id) })),

  // ── Workflow proposal (agent proposes, human enables) ──
  pendingProposal: null, // { name, steps, trigger_type }
  setPendingProposal: (p) => set({ pendingProposal: p }),
  clearProposal: () => set({ pendingProposal: null }),

  // ── Helpers ────────────────────────────────────────────
  selectedWorker: () => {
    const { workers, selectedWorkerId } = get();
    return workers.find((w) => w.id === selectedWorkerId) || null;
  },
}));
