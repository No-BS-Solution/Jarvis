/**
 * JARVIS Worker OS — REST client.
 * Thin fetch wrapper around the FastAPI backend at :8000.
 */

export const API_BASE = 'http://localhost:8000';

async function req(path, opts = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch { /* ignore */ }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  // Workers
  listWorkers: () => req('/api/workers'),
  getWorker: (id) => req(`/api/workers/${id}`),
  createWorker: (body) => req('/api/workers', { method: 'POST', body: JSON.stringify(body) }),
  updateWorker: (id, body) => req(`/api/workers/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteWorker: (id) => req(`/api/workers/${id}`, { method: 'DELETE' }),
  runWorker: (id, workflow_id) =>
    req(`/api/workers/${id}/run`, { method: 'POST', body: JSON.stringify({ workflow_id }) }),
  stopWorker: (id) => req(`/api/workers/${id}/stop`, { method: 'POST' }),
  openApp: (app) => req('/api/open', { method: 'POST', body: JSON.stringify({ app }) }),

  // Workflows
  listWorkflows: (workerId) => req(`/api/workers/${workerId}/workflows`),
  saveWorkflow: (workerId, body) =>
    req(`/api/workers/${workerId}/workflows`, { method: 'POST', body: JSON.stringify(body) }),
  parseWorkflow: (description) =>
    req('/api/workflows/parse', { method: 'POST', body: JSON.stringify({ description }) }),

  // Teaching
  startTeaching: (worker_id) =>
    req('/api/teaching/start', { method: 'POST', body: JSON.stringify({ worker_id }) }),
  stopTeaching: (worker_id) =>
    req('/api/teaching/stop', { method: 'POST', body: JSON.stringify({ worker_id }) }),

  // Runs
  listRuns: (workerId) => req(`/api/workers/${workerId}/runs`),
  getRun: (runId) => req(`/api/runs/${runId}`),
  runLog: (runId) => req(`/api/runs/${runId}/log`),
  respondToRun: (runId, response) =>
    req(`/api/runs/${runId}/respond`, { method: 'POST', body: JSON.stringify({ response }) }),

  // Approvals (nothing irreversible without an explicit OK)
  respondApproval: (approvalId, approved) =>
    req(`/api/approvals/${approvalId}/respond`, { method: 'POST', body: JSON.stringify({ approved }) }),

  // Email accounts (Settings — IMAP mailboxes)
  listEmailAccounts: () => req('/api/email/accounts'),
  addEmailAccount: (body) => req('/api/email/accounts', { method: 'POST', body: JSON.stringify(body) }),
  patchEmailAccount: (id, active) =>
    req(`/api/email/accounts/${id}`, { method: 'PATCH', body: JSON.stringify({ active }) }),
  deleteEmailAccount: (id) => req(`/api/email/accounts/${id}`, { method: 'DELETE' }),
  testEmailAccount: (body) => req('/api/email/accounts/test', { method: 'POST', body: JSON.stringify(body) }),

  // Preferences (Settings)
  getPreferences: () => req('/preferences'),
  getPreferencesSchema: () => req('/preferences/schema'),
  setPreferences: (prefs) => req('/preferences', { method: 'PUT', body: JSON.stringify({ preferences: prefs }) }),

  // Apprentice
  getApprentice: () => req('/api/apprentice'),
  submitInterview: (answers) =>
    req('/api/apprentice/interview', { method: 'POST', body: JSON.stringify({ answers }) }),

  // Notes (meeting notes, action plans, summaries the apprentice saves)
  listNotes: () => req('/api/notes'),
  // id set → update that note; omit → create new.
  createNote: (title, content, id) => req('/api/notes', { method: 'POST', body: JSON.stringify({ title, content, id }) }),
  deleteNote: (id) => req(`/api/notes/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // Meetings (native capture: audio -> Whisper -> Claude)
  meetingStatus: () => req('/api/meetings/status'),
  startMeeting: () => req('/api/meetings/start', { method: 'POST' }),
  stopMeeting: () => req('/api/meetings/stop', { method: 'POST' }),
  listMeetings: () => req('/api/meetings'),

  // Background-agent fleet
  getFleet: () => req('/api/fleet'),
  cancelAgent: (id) => req(`/api/fleet/${id}/cancel`, { method: 'POST' }),

  // Tasks (todo list)
  listTasks: () => req('/api/tasks'),
  addTask: (text, category = 'private') => req('/api/tasks', { method: 'POST', body: JSON.stringify({ text, category }) }),
  setTaskCategory: (id, category) => req(`/api/tasks/${id}/category`, { method: 'POST', body: JSON.stringify({ category }) }),
  setTaskRemind: (id, at) => req(`/api/tasks/${id}/remind`, { method: 'POST', body: JSON.stringify({ at }) }),
  // Standalone reminders (not tied to a task) — shown in the To-do panel too.
  listReminders: () => req('/api/reminders'),
  rescheduleReminder: (id, at) => req(`/api/reminders/${id}/reschedule`, { method: 'POST', body: JSON.stringify({ at }) }),
  deleteReminder: (id) => req(`/api/reminders/${id}`, { method: 'DELETE' }),
  suggestTasks: () => req('/api/tasks/suggest', { method: 'POST' }),
  acceptTask: (id) => req(`/api/tasks/${id}/accept`, { method: 'POST' }),
  completeTask: (id) => req(`/api/tasks/${id}/complete`, { method: 'POST' }),
  reopenTask: (id) => req(`/api/tasks/${id}/reopen`, { method: 'POST' }),
  deleteTask: (id) => req(`/api/tasks/${id}`, { method: 'DELETE' }),

  // Chat sessions (history)
  listChats: () => req('/api/chats'),
  getChat: (id) => req(`/api/chats/${id}`),
  newChat: () => req('/api/chats', { method: 'POST' }),
  openChat: (id) => req(`/api/chats/${id}/open`, { method: 'POST' }),
  renameChat: (id, title) => req(`/api/chats/${id}`, { method: 'PATCH', body: JSON.stringify({ title }) }),
  deleteChat: (id) => req(`/api/chats/${id}`, { method: 'DELETE' }),

  // Custom instructions (Settings → Fine-tune JARVIS)
  getInstructions: () => req('/api/instructions'),
  setInstructions: (text) => req('/api/instructions', { method: 'PUT', body: JSON.stringify({ text }) }),

  // Skills (editable system-prompt blocks)
  listSkills: () => req('/api/skills'),
  setSkill: (key, text) => req(`/api/skills/${encodeURIComponent(key)}`, { method: 'PUT', body: JSON.stringify({ text }) }),
  resetSkill: (key) => req(`/api/skills/${encodeURIComponent(key)}/reset`, { method: 'POST' }),

  // Backup / Restore
  backupDownloadUrl: () => `${API_BASE}/api/backup/download`,
  restoreBackup: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return fetch(`${API_BASE}/api/backup/restore`, { method: 'POST', body: fd })
      .then(async (r) => { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Restore failed'); return r.json(); });
  },
  getSupabase: () => req('/api/backup/supabase'),
  setSupabase: (body) => req('/api/backup/supabase', { method: 'PUT', body: JSON.stringify(body) }),
  pushSupabase: () => req('/api/backup/supabase/push', { method: 'POST' }),
  pullSupabase: () => req('/api/backup/supabase/pull', { method: 'POST' }),

  // Credentials
  listCredentials: (workerId) => req(`/api/workers/${workerId}/credentials`),
  saveCredential: (workerId, body) =>
    req(`/api/workers/${workerId}/credentials`, { method: 'POST', body: JSON.stringify(body) }),
  deleteCredential: (workerId, credId) =>
    req(`/api/workers/${workerId}/credentials/${credId}`, { method: 'DELETE' }),
};

export const runStreamUrl = (runId) => `${API_BASE}/api/runs/${runId}/stream`;
