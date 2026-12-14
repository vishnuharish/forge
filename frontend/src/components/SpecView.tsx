import { useEffect, useState } from "react";
import Markdown from "react-markdown";
import { api, type ProjectSpecData } from "../lib/api";

/** Read-only view of the project's memory: the spec and change history given to the agents. */
export default function SpecView({ projectId, running }: { projectId: string; running: boolean }) {
  const [data, setData] = useState<ProjectSpecData | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Reload when the view opens and after each run, when the spec may have changed.
  useEffect(() => {
    if (running) return;
    api
      .getSpec(projectId)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, [projectId, running]);

  if (error) return <p className="p-6 text-sm text-red-400">Couldn't load the spec: {error}</p>;
  if (!data) return <p className="p-6 text-sm text-zinc-500">Loading…</p>;

  const changes = [...data.changes].reverse(); // newest first
  return (
    <div className="h-full overflow-auto p-6">
      <p className="mb-4 text-xs text-zinc-500">
        The agents read this on every edit, so changes stay true to what the app is for.
      </p>

      <section className="mb-8">
        <h2 className="mb-2 text-sm font-semibold text-zinc-200">Product spec</h2>
        {data.spec.trim() ? (
          <div className="prose prose-sm prose-invert max-w-none rounded-lg border border-zinc-800 bg-zinc-900/60 p-4 prose-p:my-1.5 prose-ul:my-1.5">
            <Markdown>{data.spec}</Markdown>
          </div>
        ) : (
          <p className="text-sm text-zinc-500">No spec yet. It is written when a new app is built.</p>
        )}
      </section>

      <section>
        <h2 className="mb-2 text-sm font-semibold text-zinc-200">
          Changes since <span className="font-normal text-zinc-500">({changes.length})</span>
        </h2>
        {changes.length === 0 ? (
          <p className="text-sm text-zinc-500">No edits yet.</p>
        ) : (
          <ol className="space-y-2">
            {changes.map((c) => (
              <li key={c.at + c.request} className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3 text-sm">
                <p className="text-zinc-200">{c.request}</p>
                <p className="mt-1 text-xs text-zinc-500">
                  {new Date(c.at).toLocaleString()} · {c.files.join(", ")}
                </p>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
