import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";

/**
 * The first prompt, sent from Home in the navigation state. Read once, then cleared from the
 * history entry so reloading the page doesn't send it again.
 */
export function useInitialPrompt(): string | null {
  const location = useLocation();
  const [prompt] = useState<string | null>(() => (location.state as { prompt?: string } | null)?.prompt ?? null);
  useEffect(() => {
    if (prompt) window.history.replaceState({}, "");
  }, [prompt]);
  return prompt;
}
