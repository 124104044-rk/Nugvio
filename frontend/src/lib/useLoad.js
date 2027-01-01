import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api, apiErrorMessage } from "@/lib/api";

/**
 * Load one GET endpoint for a page: const { data, error, loading, reload } = useLoad("/goals");
 * After a failed reload the last good data stays on screen and `error` explains what happened.
 */
export function useLoad(url) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const latest = useRef(0);
  const reload = useCallback(async () => {
    const call = ++latest.current; // a slow, older reply must not replace a newer one
    setState((s) => ({ ...s, loading: true }));
    try {
      const { data } = await api.get(url);
      if (call === latest.current) setState({ data, error: null, loading: false });
    } catch (e) {
      if (call === latest.current) {
        setState((s) => ({ ...s, loading: false, error: apiErrorMessage(e, "Couldn't load this right now. Your data is safe.") }));
      }
    }
  }, [url]);
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}

/**
 * Run a save/delete request and show a message if it fails. Returns the response data, or null on failure:
 *   if (await attempt(() => api.delete(`/goals/${id}`), "Couldn't delete the goal.")) reload();
 */
export async function attempt(work, fallback) {
  try {
    return (await work())?.data ?? true;
  } catch (e) {
    toast.error(apiErrorMessage(e, fallback));
    return null;
  }
}

export const confirmDelete = (what) => window.confirm(`Delete ${what}? This can't be undone.`);
