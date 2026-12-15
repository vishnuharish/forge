import { useEffect, useState } from "react";
import { api, type PreviewStatus } from "./api";

/** The project's preview server status, polled; a stopped server is started (again). */
export function usePreview(projectId: string) {
  const [status, setStatus] = useState<PreviewStatus | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    let last: PreviewStatus["status"] | null = null;

    const poll = async () => {
      try {
        let s = await api.previewStatus(projectId);
        // Start (or restart after idle shutdown) whenever the server is stopped.
        if (s.status === "stopped") {
          setStatus({ ...s, status: "starting" });
          s = await api.previewStart(projectId);
        }
        last = s.status;
        if (!cancelled) setStatus(s);
      } catch {
        /* backend down; keep polling */
      }
      // Poll fast while booting, slowly once running (also keeps the server from idling out).
      if (!cancelled) timer = setTimeout(poll, last === "running" ? 10_000 : 1_500);
    };
    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [projectId]);

  return status;
}
