import { useCallback, useEffect } from 'react';
import { api } from '../api';
import { useAppStore } from '../store/appStore';

/**
 * Fetches the worker roster and polls it. Syncs into the Zustand store so any
 * component can read `workers` without prop-drilling.
 */
export function useWorkers(intervalMs = 3000) {
  const workers = useAppStore((s) => s.workers);
  const setWorkers = useAppStore((s) => s.setWorkers);

  const refresh = useCallback(async () => {
    try {
      const res = await api.listWorkers();
      setWorkers(res.workers || []);
    } catch {
      /* backend may be booting — keep last known */
    }
  }, [setWorkers]);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, intervalMs);
    return () => clearInterval(t);
  }, [refresh, intervalMs]);

  return { workers, refresh };
}
