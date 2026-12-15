import { useEffect, useRef, useState } from "react";
import { api } from "./api";

/**
 * The project's saved human imitation setting, used from the next run. A run keeps the mode it
 * started with (useChat's runMode), so flipping the toggle mid-build changes nothing until the
 * next one. `value` is null while it loads for this project, or when loading failed (`error`):
 * the toggle is disabled then.
 */
export function useHumanImitation(projectId: string) {
  const [value, setValue] = useState<boolean | null>(null);
  const [error, setError] = useState(false);
  const saveSeq = useRef(0); // only the latest save's outcome may change the toggle

  useEffect(() => {
    let current = true; // ignore a response for a project we have left
    saveSeq.current++; // and the outcome of a save still in flight for it
    setValue(null);
    setError(false);
    api
      .getPreferences(projectId)
      .then((p) => current && setValue(p.human_imitation))
      .catch(() => current && setError(true));
    return () => {
      current = false;
    };
  }, [projectId]);

  const toggle = (on: boolean) => {
    const seq = ++saveSeq.current;
    setValue(on);
    api
      .savePreferences(projectId, { human_imitation: on })
      .then((p) => seq === saveSeq.current && setValue(p.human_imitation))
      .catch(() => {
        // Show what the server has, not a guess.
        if (seq !== saveSeq.current) return;
        api
          .getPreferences(projectId)
          .then((p) => seq === saveSeq.current && setValue(p.human_imitation))
          .catch(() => {
            if (seq !== saveSeq.current) return;
            setValue(null);
            setError(true);
          });
      });
  };

  return { value, error, toggle };
}
