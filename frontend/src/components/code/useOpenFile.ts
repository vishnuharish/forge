import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useWorkspace } from "../../lib/store";

/**
 * The selected file's text, as the user edits it, and saving it.
 * `locked`: a build is running; saving is refused until it ends.
 */
export function useOpenFile(projectId: string, locked: boolean) {
  const { fileVersion, selectedFile, selectFile } = useWorkspace();
  const [content, setContent] = useState("");
  const [saved, setSaved] = useState(""); // the text on disk when it was loaded or saved
  const [saveError, setSaveError] = useState<string | null>(null);
  const dirty = content !== saved;

  // biome-ignore lint/correctness/useExhaustiveDependencies: reload when the file is rewritten (fileVersion), but not on every keystroke (dirty)
  useEffect(() => {
    if (!selectedFile) return;
    if (dirty) return; // don't clobber unsaved manual edits
    api
      .readFile(projectId, selectedFile)
      .then((r) => {
        setContent(r.content);
        setSaved(r.content);
      })
      .catch(() => selectFile(null));
  }, [projectId, selectedFile, fileVersion]);

  const save = useCallback(async () => {
    if (!selectedFile || locked) return;
    try {
      // The agents may have rewritten the file while it had unsaved edits (the reload is
      // skipped then). Don't overwrite their version without asking.
      const onDisk = await api
        .readFile(projectId, selectedFile)
        .then((r) => r.content)
        .catch(() => null);
      if (onDisk !== saved && !confirm(`${selectedFile} has changed since you opened it. Save your version over it?`)) {
        setSaveError("Not saved: the file changed since you opened it");
        return;
      }
      await api.writeFile(projectId, selectedFile, content);
      setSaved(content);
      setSaveError(null);
    } catch (e) {
      setSaveError((e as Error).message);
    }
  }, [projectId, selectedFile, content, saved, locked]);

  /** Open another file, after asking whether to drop unsaved edits. */
  const open = (path: string) => {
    if (dirty && !confirm("Discard unsaved changes?")) return;
    setSaved(content); // no longer dirty, so the next file loads
    selectFile(path);
  };

  return { path: selectedFile, content, setContent, dirty, saveError, save, open };
}
