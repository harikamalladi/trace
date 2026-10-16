import { useEffect, useRef, useState } from "react";
import { getStatus } from "../api/client";

// Polls GET /repos/{name}/status every 1.5s while a repo is still
// cloning/indexing, and stops automatically once it reaches "done" or
// "error" — so the UI can show live progress without the caller having
// to manage a timer themselves.
export function useRepoStatus(repoName) {
  const [status, setStatus] = useState(null);
  const intervalRef = useRef(null);

  useEffect(() => {
    if (!repoName) {
      setStatus(null);
      return;
    }

    let cancelled = false;

    async function poll() {
      try {
        const data = await getStatus(repoName);
        if (cancelled) return;
        setStatus(data);
        if (data.status === "done" || data.status === "error") {
          clearInterval(intervalRef.current);
        }
      } catch {
        // repo not known yet (e.g. right after a page refresh) — keep polling
      }
    }

    poll();
    intervalRef.current = setInterval(poll, 1500);

    return () => {
      cancelled = true;
      clearInterval(intervalRef.current);
    };
  }, [repoName]);

  return status;
}
