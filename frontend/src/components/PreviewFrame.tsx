import { AlertTriangle, Loader2, Play } from "lucide-react";
import { useState } from "react";
import { api, type PreviewStatus } from "../lib/api";
import { useWorkspace } from "../lib/store";

export default function PreviewFrame({
  projectId,
  status,
  device,
}: {
  projectId: string;
  status: PreviewStatus | null;
  device: "desktop" | "mobile";
}) {
  const previewVersion = useWorkspace((s) => s.previewVersion);

  if (status?.status !== "running" || !status.url) return <PreviewPlaceholder projectId={projectId} status={status} />;

  return (
    <div className="flex h-full items-stretch justify-center bg-zinc-900">
      <iframe
        key={previewVersion}
        src={status.url}
        title="App preview"
        className={`h-full border-0 bg-white ${
          device === "mobile" ? "my-4 h-[calc(100%-2rem)] w-[390px] rounded-2xl shadow-2xl" : "w-full"
        }`}
      />
    </div>
  );
}

/** While the server installs or starts: a spinner. When it failed: its output and a retry. */
function PreviewPlaceholder({ projectId, status }: { projectId: string; status: PreviewStatus | null }) {
  const [restarting, setRestarting] = useState(false);
  const failed = status?.status === "error";
  return (
    <div className="grid h-full place-items-center bg-zinc-900 p-6 text-sm text-zinc-400">
      <div className="max-w-lg space-y-3 text-center">
        {failed ? (
          <>
            <AlertTriangle className="mx-auto h-8 w-8 text-amber-400" />
            <p>The preview server failed to start.</p>
            <pre className="max-h-60 overflow-auto rounded bg-zinc-950 p-3 text-left text-xs text-zinc-500">
              {status?.error}
            </pre>
            <button
              type="button"
              disabled={restarting}
              onClick={async () => {
                setRestarting(true);
                await api.previewStart(projectId).finally(() => setRestarting(false));
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-700 px-3 py-1.5 text-zinc-100 hover:bg-zinc-600"
            >
              <Play className="h-3.5 w-3.5" /> Retry
            </button>
          </>
        ) : (
          <>
            <Loader2 className="mx-auto h-8 w-8 animate-spin text-indigo-400" />
            <p>
              {status?.status === "installing"
                ? "Installing dependencies (first run takes ~20s)…"
                : "Starting preview server…"}
            </p>
          </>
        )}
      </div>
    </div>
  );
}
