import { ChevronDown, ChevronRight, GitCommitHorizontal } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Commit } from "../../lib/api";

/** The project's git commits, loaded when the panel is opened. */
export default function HistoryPanel({ projectId, version }: { projectId: string; version: number }) {
  const [open, setOpen] = useState(false);
  const [commits, setCommits] = useState<Commit[]>([]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: version changes when files are written (new commits)
  useEffect(() => {
    if (open)
      api
        .history(projectId)
        .then((r) => setCommits(r.commits))
        .catch(() => setCommits([]));
  }, [open, projectId, version]);

  return (
    <div className="border-t border-zinc-800">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-1.5 px-2 py-1.5 text-xs text-zinc-400 hover:text-zinc-200"
      >
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        <GitCommitHorizontal className="h-3.5 w-3.5" /> History
      </button>
      {open && (
        <ol className="max-h-64 space-y-1.5 overflow-y-auto px-2 pb-2 text-xs">
          {commits.length === 0 && <li className="text-zinc-600">No commits yet</li>}
          {commits.map((c) => (
            <li key={c.hash} title={c.files.join("\n")}>
              <div className="truncate text-zinc-300">{c.message}</div>
              <div className="text-zinc-600">
                <span className="font-mono">{c.hash}</span> · {new Date(c.date).toLocaleTimeString()}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
