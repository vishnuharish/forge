import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useWorkspace } from "../lib/store";
import FileEditor from "./code/FileEditor";
import FileTree from "./code/FileTree";
import HistoryPanel from "./code/HistoryPanel";
import LiveEditor from "./code/LiveEditor";
import { useOpenFile } from "./code/useOpenFile";

/** The Code tab: file tree and history on the left; the selected file, or the file an agent
 *  is typing, on the right.
 *  `locked`: a build is running. The agents may rewrite any file, so the editor is read-only
 *  until it ends; saving a stale buffer would overwrite their work. */
export default function CodeView({ projectId, locked = false }: { projectId: string; locked?: boolean }) {
  const { fileVersion, liveFile } = useWorkspace();
  const [files, setFiles] = useState<string[]>([]);
  const file = useOpenFile(projectId, locked);

  // biome-ignore lint/correctness/useExhaustiveDependencies: fileVersion changes when the agents write files; list them again
  useEffect(() => {
    api.listFiles(projectId).then((r) => setFiles(r.files));
  }, [projectId, fileVersion]);

  return (
    <div className="flex h-full bg-zinc-950">
      <div className="flex w-56 shrink-0 flex-col border-r border-zinc-800 text-sm">
        <div className="flex-1 overflow-y-auto py-2">
          <FileTree
            files={files}
            selected={liveFile?.path ?? file.path}
            onSelect={(path) => {
              if (!liveFile) file.open(path); // while agents type, the tree follows them
            }}
          />
        </div>
        <HistoryPanel projectId={projectId} version={fileVersion} />
      </div>
      {liveFile ? <LiveEditor live={liveFile} /> : <FileEditor file={file} locked={locked} />}
    </div>
  );
}
