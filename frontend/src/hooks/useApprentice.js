import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';

/**
 * Loads the single apprentice + onboarding-interview state. The whole app is
 * built around this one entity, so this is the first thing the shell fetches.
 */
export function useApprentice() {
  const [data, setData] = useState(null); // {apprentice, interview_done, questions, answers}
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const res = await api.getApprentice();
      setData(res);
    } catch {
      /* backend booting */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const submitInterview = useCallback(async (answers) => {
    await api.submitInterview(answers);
    await refresh();
  }, [refresh]);

  return {
    loading,
    apprentice: data?.apprentice || null,
    interviewDone: !!data?.interview_done,
    questions: data?.questions || [],
    answers: data?.answers || {},
    refresh,
    submitInterview,
  };
}
