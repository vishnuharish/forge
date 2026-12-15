import { ArrowLeft, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Logo from "../components/Logo";
import AgentModelCard, { type TestResult } from "../components/settings/AgentModelCard";
import { api, type ModelsData } from "../lib/api";

export default function SettingsPage() {
  const [agents, setAgents] = useState<string[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [models, setModels] = useState<ModelsData | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [tests, setTests] = useState<Record<string, TestResult>>({});

  const loadModels = () => api.listModels().then(setModels);

  // biome-ignore lint/correctness/useExhaustiveDependencies: load once when the page opens
  useEffect(() => {
    api.getSettings().then((s) => {
      setAgents(s.agents);
      setValues(s.values);
    });
    loadModels();
  }, []);

  const set = (key: string, value: string) => setValues((v) => ({ ...v, [key]: value }));

  const applyToAll = (spec: string) => {
    setValues((v) => {
      const next = { ...v };
      for (const a of agents) next[`model.${a}`] = spec;
      return next;
    });
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const s = await api.saveSettings(values);
      setValues(s.values);
      setMessage({ ok: true, text: "Saved. New settings apply to the next message." });
      loadModels();
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const test = async (agent: string) => {
    const spec = values[`model.${agent}`];
    setTests((t) => ({ ...t, [agent]: { state: "loading" } }));
    const r = await api.testModel(spec).catch((e: Error) => ({ ok: false, error: e.message, reply: "" }));
    setTests((t) => ({
      ...t,
      [agent]: r.ok ? { state: "ok", text: `Replied: ${r.reply}` } : { state: "error", text: r.error ?? "failed" },
    }));
  };

  return (
    <div className="min-h-full">
      <header className="mx-auto flex max-w-4xl items-center justify-between px-6 py-4">
        <Logo />
        <Link to="/" className="flex items-center gap-1.5 text-sm text-zinc-400 hover:text-zinc-100">
          <ArrowLeft className="h-4 w-4" /> Back
        </Link>
      </header>

      <main className="mx-auto max-w-4xl space-y-8 px-6 pb-20">
        <div>
          <h1 className="text-2xl font-semibold">Models</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Each agent can use a different model. Mix local models for cheap steps with Claude for the hard ones, or run
            everything locally.
          </p>
        </div>

        <section className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/50 p-5">
          <div className="flex items-center justify-between">
            <h2 className="font-medium">Local servers</h2>
            <button
              type="button"
              onClick={loadModels}
              className="flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-100"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh models
            </button>
          </div>
          <Field
            label="Ollama URL"
            value={values.ollama_base_url ?? ""}
            onChange={(v) => set("ollama_base_url", v)}
            status={models ? (models.errors.ollama ?? `${models.ollama.length} model(s) installed`) : "…"}
            ok={!!models && !models.errors.ollama}
          />
          <Field
            label="OpenAI-compatible URL"
            value={values.openai_compatible_base_url ?? ""}
            onChange={(v) => set("openai_compatible_base_url", v)}
            status={models ? (models.errors.openai_compatible ?? `${models.openai_compatible.length} model(s)`) : "…"}
            ok={!!models && !models.errors.openai_compatible}
          />
          <p className="text-xs text-zinc-500">
            Claude:{" "}
            {models?.errors.anthropic ? "set ANTHROPIC_API_KEY in backend/.env to enable" : "API key configured"}
          </p>
        </section>

        <section className="space-y-4">
          {agents.map((agent) => (
            <AgentModelCard
              key={agent}
              agent={agent}
              spec={values[`model.${agent}`] ?? ""}
              models={models}
              test={tests[agent]}
              onChange={(spec) => set(`model.${agent}`, spec)}
              onUseForAll={() => applyToAll(values[`model.${agent}`])}
              onTest={() => test(agent)}
            />
          ))}
        </section>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={save}
            disabled={saving}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium hover:bg-indigo-500 disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save settings"}
          </button>
          {message && (
            <span className={`text-sm ${message.ok ? "text-emerald-400" : "text-red-400"}`}>{message.text}</span>
          )}
        </div>
      </main>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  status,
  ok,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  status: string;
  ok: boolean;
}) {
  return (
    <label className="block">
      <span className="text-sm text-zinc-300">{label}</span>
      <div className="mt-1 flex items-center gap-3">
        <input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="flex-1 rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1.5 font-mono text-sm"
        />
        <span className={`text-xs ${ok ? "text-emerald-400" : "text-amber-400"}`}>{status}</span>
      </div>
    </label>
  );
}
