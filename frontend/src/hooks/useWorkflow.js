import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';

/**
 * Fetch + mutate the (single) workflow for a worker. The backend upserts the
 * worker's workflow, so we treat the first as canonical.
 */
export function useWorkflow(workerId) {
  const [workflow, setWorkflow] = useState(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    if (!workerId) { setWorkflow(null); return; }
    setLoading(true);
    try {
      const res = await api.listWorkflows(workerId);
      setWorkflow((res.workflows && res.workflows[0]) || null);
    } catch {
      setWorkflow(null);
    } finally {
      setLoading(false);
    }
  }, [workerId]);

  useEffect(() => { refresh(); }, [refresh]);

  const save = useCallback(async (patch) => {
    if (!workerId) return null;
    const body = { id: workflow?.id, ...patch };
    const res = await api.saveWorkflow(workerId, body);
    setWorkflow(res.workflow);
    return res.workflow;
  }, [workerId, workflow]);

  return { workflow, steps: workflow?.steps || [], loading, refresh, save };
}
