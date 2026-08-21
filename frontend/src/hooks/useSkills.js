import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';

/**
 * Loads the apprentice's skill library (all of a worker's workflows) and keeps
 * it fresh. A "skill" is just a named, saved workflow.
 */
export function useSkills(workerId) {
  const [skills, setSkills] = useState([]);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    if (!workerId) { setSkills([]); return; }
    setLoading(true);
    try {
      const res = await api.listWorkflows(workerId);
      setSkills(res.workflows || []);
    } catch {
      setSkills([]);
    } finally {
      setLoading(false);
    }
  }, [workerId]);

  useEffect(() => { refresh(); }, [refresh]);

  return { skills, loading, refresh };
}
