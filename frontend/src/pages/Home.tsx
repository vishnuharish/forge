import { ArrowUp, Loader2, Settings, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import Logo from "../components/Logo";
import { api, type Project } from "../lib/api";

const EXAMPLES = [
  "A habit tracker with streaks and a weekly heatmap",
  "A recipe book where I can add, search and tag recipes",
  "A pomodoro timer with task list and session stats",
  "A landing page for a coffee shop with a menu section",
];

export default function Home() {
  const [prompt, setPrompt] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    api
      .listProjects()
      .then(setProjects)
      .catch(() => setError("Backend not reachable on :8000"));
  }, []);

  const create = async (text: string) => {
    if (!text.trim() || creating) return;
    setCreating(true);
    setError(null);
    try {
      const project = await api.createProject(text);
      navigate(`/projects/${project.id}`, { state: { prompt: text } });
    } catch (e) {
      setError((e as Error).message);
      setCreating(false);
    }
  };

  const remove = async (id: string) => {
    if (!confirm("Delete this project and its files?")) return;
    await api.deleteProject(id);
    setProjects((ps) => ps.filter((p) => p.id !== id));
  };

  return (
    <div className="min-h-full bg-[radial-gradient(ellipse_at_top,_rgba(99,102,241,0.25),_transparent_60%)]">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
        <Logo />
        <Link to="/settings" className="flex items-center gap-1.5 text-sm text-zinc-400 hover:text-zinc-100">
          <Settings className="h-4 w-4" /> Models
        </Link>
      </header>

      <section className="mx-auto max-w-3xl px-6 pt-20 pb-16 text-center">
        <h1 className="bg-gradient-to-r from-white to-zinc-400 bg-clip-text text-5xl font-bold tracking-tight text-transparent">
          Build something with words
        </h1>
        <p className="mt-4 text-zinc-400">
          A team of AI agents plans, codes, type-checks and fixes a React app for you — on local models or Claude.
        </p>

        <div className="mt-10 rounded-2xl border border-zinc-800 bg-zinc-900/80 p-3 text-left shadow-2xl shadow-indigo-950/40 backdrop-blur focus-within:border-zinc-600">
          <textarea
            // biome-ignore lint/a11y/noAutofocus: typing a prompt is the only thing to do on this page
            autoFocus
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                create(prompt);
              }
            }}
            rows={3}
            aria-label="Describe your app"
            placeholder="Describe the app you want to build…"
            className="w-full resize-none bg-transparent px-2 py-1 outline-none placeholder:text-zinc-500"
          />
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => create(prompt)}
              disabled={!prompt.trim() || creating}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium hover:bg-indigo-500 disabled:opacity-40"
            >
              {creating ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
              Build
            </button>
          </div>
        </div>
        {error && <p className="mt-3 text-sm text-red-400">{error}</p>}

        <div className="mt-5 flex flex-wrap justify-center gap-2">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setPrompt(ex)}
              className="rounded-full border border-zinc-800 bg-zinc-900/60 px-3 py-1 text-xs text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
            >
              {ex}
            </button>
          ))}
        </div>
      </section>

      {projects.length > 0 && (
        <section className="mx-auto max-w-6xl px-6 pb-20">
          <h2 className="mb-4 text-sm font-medium text-zinc-400">Your projects</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((p) => (
              <ProjectCard key={p.id} project={p} onDelete={() => remove(p.id)} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function ProjectCard({ project, onDelete }: { project: Project; onDelete: () => void }) {
  return (
    <div className="group relative rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 hover:border-zinc-600">
      <Link to={`/projects/${project.id}`} className="block">
        <h3 className="font-medium">{project.name}</h3>
        <p className="mt-1 line-clamp-2 text-sm text-zinc-500">{project.description || "No description"}</p>
        <p className="mt-3 text-xs text-zinc-600">Updated {localTime(project.updated_at)}</p>
      </Link>
      <button
        type="button"
        onClick={onDelete}
        title="Delete project"
        className="absolute top-3 right-3 rounded p-1 text-zinc-600 opacity-0 hover:bg-zinc-800 hover:text-red-400 group-hover:opacity-100"
      >
        <Trash2 className="h-4 w-4" />
      </button>
    </div>
  );
}

/** SQLite gives timestamps back without a zone; they are UTC, so read them as UTC. */
function localTime(timestamp: string): string {
  const withZone = /(Z|[+-]\d\d:?\d\d)$/.test(timestamp) ? timestamp : `${timestamp}Z`;
  return new Date(withZone).toLocaleString();
}
