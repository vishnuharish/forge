import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import type { ModelsData } from "../../lib/api";

const PROVIDERS = [
  { id: "ollama", label: "Ollama (local)" },
  { id: "openai_compatible", label: "OpenAI-compatible (LM Studio, vLLM, llama.cpp)" },
  { id: "anthropic", label: "Anthropic Claude (cloud)" },
] as const;

const AGENT_INFO: Record<string, string> = {
  router: "Classifies each message (new app / edit / question). A small, fast model is fine.",
  planner: "Writes the product spec for new apps.",
  architect: "Plans which files to create or change. Needs reliable JSON output.",
  coder: "Writes every file. Use your strongest coding model here.",
  fixer: "Repairs type-check and build errors.",
  responder: "Writes the chat reply and answers questions.",
};

/** "ollama:qwen2.5-coder:14b" → ["ollama", "qwen2.5-coder:14b"]; no provider means Ollama. */
function splitSpec(spec: string): [string, string] {
  const i = spec.indexOf(":");
  return i === -1 ? ["ollama", spec] : [spec.slice(0, i), spec.slice(i + 1)];
}

export type TestResult = { state: "loading" } | { state: "ok"; text: string } | { state: "error"; text: string };

/** One agent's model: provider, model name (with the installed ones to pick from), and a test. */
export default function AgentModelCard({
  agent,
  spec,
  models,
  test,
  onChange,
  onUseForAll,
  onTest,
}: {
  agent: string;
  spec: string;
  models: ModelsData | null;
  test: TestResult | undefined;
  onChange: (spec: string) => void;
  onUseForAll: () => void;
  onTest: () => void;
}) {
  const [provider, model] = splitSpec(spec);
  const options = models?.[provider as keyof Omit<ModelsData, "errors">] ?? [];
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-5">
      <div className="flex items-baseline justify-between">
        <h3 className="font-medium capitalize">{agent}</h3>
        <button type="button" onClick={onUseForAll} className="text-xs text-zinc-500 hover:text-zinc-200">
          Use for all agents
        </button>
      </div>
      <p className="mb-3 text-xs text-zinc-500">{AGENT_INFO[agent]}</p>
      <div className="flex flex-wrap gap-2">
        <select
          aria-label={`${agent} provider`}
          value={provider}
          onChange={(e) => onChange(`${e.target.value}:${model}`)}
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-sm"
        >
          {PROVIDERS.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </select>
        <input
          aria-label={`${agent} model`}
          list={`models-${agent}`}
          value={model}
          onChange={(e) => onChange(`${provider}:${e.target.value}`)}
          placeholder={provider === "anthropic" ? "claude-sonnet-5-5" : "qwen2.5-coder:14b"}
          className="min-w-60 flex-1 rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1.5 font-mono text-sm"
        />
        <datalist id={`models-${agent}`}>
          {options.map((m) => (
            <option key={m} value={m} />
          ))}
        </datalist>
        <button
          type="button"
          onClick={onTest}
          className="rounded-lg border border-zinc-700 px-3 py-1.5 text-sm hover:bg-zinc-800"
        >
          Test
        </button>
      </div>
      {test && <TestStatus test={test} />}
    </div>
  );
}

function TestStatus({ test }: { test: TestResult }) {
  const icon =
    test.state === "loading" ? (
      <Loader2 className="h-3.5 w-3.5 animate-spin" />
    ) : test.state === "ok" ? (
      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
    ) : (
      <XCircle className="h-3.5 w-3.5" />
    );
  return (
    <p
      className={`mt-2 flex items-center gap-1.5 text-xs ${test.state === "error" ? "text-red-400" : "text-zinc-400"}`}
    >
      {icon}
      {test.state === "loading" ? "Testing (uses saved server URLs)…" : test.text}
    </p>
  );
}
