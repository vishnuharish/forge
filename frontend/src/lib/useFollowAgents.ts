import { useEffect, useRef, useState } from "react";

export type ProjectTab = "preview" | "code" | "spec";

/**
 * The project page's tab. With `follow` (human imitation), it moves to the code tab while the
 * agents type, then back to the preview when the run ends. Otherwise the tab stays as it is.
 */
export function useFollowAgents({ follow, running, typing }: { follow: boolean; running: boolean; typing: boolean }) {
  const [tab, setTab] = useState<ProjectTab>("preview");
  const wasRunning = useRef(running);
  const [returnToPreview, setReturnToPreview] = useState(false);

  useEffect(() => {
    if (follow && typing) setTab("code");
  }, [typing, follow]);

  // When a followed run ends, go back to the preview once the editor has finished replaying
  // the typing (it runs behind the stream); switching earlier would cut the live editor off.
  useEffect(() => {
    if (wasRunning.current && !running && follow) setReturnToPreview(true);
    if (running) setReturnToPreview(false);
    wasRunning.current = running;
  }, [running, follow]);

  useEffect(() => {
    if (returnToPreview && !typing) {
      setTab("preview");
      setReturnToPreview(false);
    }
  }, [returnToPreview, typing]);

  /** Choosing a tab yourself cancels a pending return, even if the replay finishes later. */
  const pickTab = (next: ProjectTab) => {
    setReturnToPreview(false);
    setTab(next);
  };

  return { tab, pickTab };
}
