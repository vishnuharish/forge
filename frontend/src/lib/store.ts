import { create } from "zustand";

/** The file an agent is "typing" right now. `target` is what the editor animates towards. */
export interface LiveFile {
  path: string;
  agent: string;
  base: string; // content before the agent started (empty for new files)
  target: string;
  done: boolean;
  seq: number; // increments on every startLive so the editor resets even for the same path
}

/** Cross-component signals for the project workspace. */
interface WorkspaceStore {
  fileVersion: number; // bumped whenever agents write files
  previewVersion: number; // bumped to force-reload the preview iframe
  selectedFile: string | null;
  liveFile: LiveFile | null;
  followAgents: boolean; // auto-switch to the code tab while agents type
  bumpFiles: () => void;
  reloadPreview: () => void;
  selectFile: (path: string | null) => void;
  startLive: (path: string, agent: string, base: string) => void;
  updateLive: (path: string, target: string, done?: boolean) => void;
  endLive: () => void;
  setFollow: (v: boolean) => void;
}

export const useWorkspace = create<WorkspaceStore>((set) => ({
  fileVersion: 0,
  previewVersion: 0,
  selectedFile: "src/App.tsx",
  liveFile: null,
  followAgents: true,
  bumpFiles: () => set((s) => ({ fileVersion: s.fileVersion + 1 })),
  reloadPreview: () => set((s) => ({ previewVersion: s.previewVersion + 1 })),
  selectFile: (path) => set({ selectedFile: path }),
  startLive: (path, agent, base) =>
    set((s) => ({
      liveFile: { path, agent, base, target: base, done: false, seq: (s.liveFile?.seq ?? 0) + 1 },
      selectedFile: path,
    })),
  updateLive: (path, target, done = false) =>
    set((s) =>
      s.liveFile && s.liveFile.path === path ? { liveFile: { ...s.liveFile, target, done } } : {},
    ),
  endLive: () => set({ liveFile: null }),
  setFollow: (v) => set({ followAgents: v }),
}));
