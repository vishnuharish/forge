import { beforeEach, describe, expect, it } from "vitest";
import { useWorkspace } from "./store";

const initial = useWorkspace.getState();

describe("workspace store", () => {
  beforeEach(() => useWorkspace.setState(initial, true));

  it("opens the file an agent starts typing", () => {
    useWorkspace.getState().startLive("src/App.tsx", "coder", "old");
    const { liveFile, selectedFile } = useWorkspace.getState();
    expect(selectedFile).toBe("src/App.tsx");
    expect(liveFile).toMatchObject({ path: "src/App.tsx", base: "old", target: "old", done: false });
  });

  it("restarts the editor even when the same file starts again", () => {
    const { startLive } = useWorkspace.getState();
    startLive("a.ts", "coder", "");
    const first = useWorkspace.getState().liveFile?.seq ?? 0;
    startLive("a.ts", "fixer", "");
    expect(useWorkspace.getState().liveFile?.seq).toBe(first + 1);
  });

  it("only updates the file being typed", () => {
    const { startLive, updateLive } = useWorkspace.getState();
    startLive("a.ts", "coder", "");
    updateLive("b.ts", "other");
    expect(useWorkspace.getState().liveFile?.target).toBe("");
    updateLive("a.ts", "export {}", true);
    expect(useWorkspace.getState().liveFile).toMatchObject({ target: "export {}", done: true });
  });

  it("hands the editor back", () => {
    useWorkspace.getState().startLive("a.ts", "coder", "");
    useWorkspace.getState().endLive();
    expect(useWorkspace.getState().liveFile).toBeNull();
  });

  it("counts file writes and preview reloads", () => {
    const { bumpFiles, reloadPreview } = useWorkspace.getState();
    bumpFiles();
    bumpFiles();
    reloadPreview();
    expect(useWorkspace.getState()).toMatchObject({ fileVersion: 2, previewVersion: 1 });
  });
});
