import {
  AlertTriangle,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  Code2,
  FileCode2,
  Hammer,
  Loader2,
  MessageSquare,
  Route,
  ShieldCheck,
  Wrench,
  XCircle,
} from "lucide-react";
import { useState } from "react";
import type { AgentEvent, BuildError } from "../lib/api";

const AGENT_META: Record<string, { name: string; icon: typeof Brain; color: string }> = {
  router: { name: "Router", icon: Route, color: "text-sky-400" },
  planner: { name: "Planner", icon: Brain, color: "text-violet-400" },
  architect: { name: "Architect", icon: Hammer, color: "text-amber-400" },
  coder: { name: "Coder", icon: Code2, color: "text-emerald-400" },
  reviewer: { name: "Reviewer", icon: ShieldCheck, color: "text-cyan-400" },
  fixer: { name: "Fixer", icon: Wrench, color: "text-orange-400" },
  responder: { name: "Responder", icon: MessageSquare, color: "text-pink-400" },
};

interface Step {
  agent: string;
  label: string;
  detail?: string;
  done: boolean;
  files: { path: string; lines?: number; done: boolean }[];
  errors: BuildError[];
  notes: { kind: "warning" | "error" | "status"; text: string }[];
  chars?: number;
  content?: string;
}

export function buildSteps(events: AgentEvent[]): Step[] {
  const steps: Step[] = [];
  const cur = () => steps[steps.length - 1];
  for (const ev of events) {
    switch (ev.type) {
      case "agent_start":
        steps.push({ agent: ev.agent, label: ev.label, done: false, files: [], errors: [], notes: [] });
        break;
      case "agent_end":
        if (cur()) {
          Object.assign(cur(), { done: true, detail: ev.detail, content: ev.content });
          // Drop files that were opened while streaming but never written.
          cur().files = cur().files.filter((f) => f.done);
        }
        break;
      case "progress":
        if (cur()) cur().chars = ev.chars;
        break;
      case "file_start":
        // A diff that falls back to a rewrite re-announces the same file; keep one row.
        if (!cur()?.files.some((f) => f.path === ev.path && !f.done)) {
          cur()?.files.push({ path: ev.path, done: false });
        }
        break;
      case "file_written": {
        const f = cur()?.files.find((x) => x.path === ev.path && !x.done);
        if (f) Object.assign(f, { done: true, lines: ev.lines });
        else cur()?.files.push({ path: ev.path, lines: ev.lines, done: true });
        break;
      }
      case "build":
        if (cur() && ev.errors) cur().errors = ev.errors;
        break;
      case "warning":
      case "error":
        cur()?.notes.push({ kind: ev.type, text: ev.message });
        break;
      case "status":
        cur()?.notes.push({ kind: "status", text: ev.message });
        break;
    }
  }
  return steps;
}

/** The run's id, from the event that opened its timeline; none for runs older than run ids. */
export function runIdOf(events: AgentEvent[]): string | undefined {
  for (const ev of events) if (ev.type === "run_started") return ev.run_id;
  return undefined;
}

function RunId({ id }: { id: string }) {
  return (
    <span className="font-mono text-zinc-500" title="Find this run's lines in backend/logs/forge.log">
      run {id}
    </span>
  );
}

export default function AgentTimeline({ events, live = false }: { events: AgentEvent[]; live?: boolean }) {
  const steps = buildSteps(events);
  const [open, setOpen] = useState(live);
  const runId = runIdOf(events);
  if (!steps.length) {
    // A run that failed or was stopped before its first agent step: its reply says what went
    // wrong, and the id is what finds the details in the log. (Live, the chat shows its own
    // "Starting agents…" line until the first step.)
    return runId && !live ? (
      <div className="text-xs">
        <RunId id={runId} />
      </div>
    ) : null;
  }
  const showAll = open || live;
  const failed = !live && steps.some((s) => !s.done);

  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 text-xs">
      {!live && (
        <button
          type="button"
          onClick={() => setOpen(!open)}
          className="flex w-full items-center gap-2 px-3 py-2 text-zinc-400 hover:text-zinc-200"
        >
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          {failed ? (
            <XCircle className="h-3.5 w-3.5 text-red-400" />
          ) : (
            <Check className="h-3.5 w-3.5 text-emerald-400" />
          )}
          {steps.length} agent steps · {steps.reduce((n, s) => n + s.files.filter((f) => f.done).length, 0)} files
          changed
          {runId && (
            <span className="ml-auto">
              <RunId id={runId} />
            </span>
          )}
        </button>
      )}
      {live && runId && (
        <div className="px-3 pt-2">
          <RunId id={runId} />
        </div>
      )}
      {showAll && (
        <ol className={`space-y-2 px-3 pb-3 ${live ? "pt-3" : ""}`}>
          {steps.map((s, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: the list only grows at the end, so an index always names the same item
            <StepRow key={i} step={s} running={live && !s.done} />
          ))}
        </ol>
      )}
    </div>
  );
}

function StepRow({ step, running }: { step: Step; running: boolean }) {
  const meta = AGENT_META[step.agent] ?? { name: step.agent, icon: Brain, color: "text-zinc-400" };
  const Icon = meta.icon;
  const [showContent, setShowContent] = useState(false);
  return (
    <li className="flex gap-2">
      <div className="mt-0.5">
        {running ? (
          <Loader2 className={`h-4 w-4 animate-spin ${meta.color}`} />
        ) : (
          <Icon className={`h-4 w-4 ${meta.color}`} />
        )}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className={`font-medium ${meta.color}`}>{meta.name}</span>
          <span className="text-zinc-400">{step.label}</span>
          {step.detail && <span className="text-zinc-500">— {step.detail}</span>}
          {running && step.chars ? <span className="text-zinc-600">{step.chars} chars</span> : null}
          {step.content && (
            <button
              type="button"
              className="text-zinc-500 underline hover:text-zinc-300"
              onClick={() => setShowContent(!showContent)}
            >
              {showContent ? "hide" : "view"}
            </button>
          )}
        </div>
        {showContent && step.content && (
          <pre className="mt-1 max-h-60 overflow-auto whitespace-pre-wrap rounded bg-zinc-950 p-2 text-zinc-400">
            {step.content}
          </pre>
        )}
        {step.files.length > 0 && (
          <ul className="mt-1 space-y-0.5">
            {step.files.map((f) => (
              <li key={f.path} className="flex items-center gap-1.5 text-zinc-400">
                {f.done ? (
                  <FileCode2 className="h-3 w-3 text-zinc-500" />
                ) : (
                  <Loader2 className="h-3 w-3 animate-spin text-zinc-500" />
                )}
                <span className="truncate font-mono">{f.path}</span>
                {f.lines != null && <span className="text-zinc-600">{f.lines} lines</span>}
              </li>
            ))}
          </ul>
        )}
        {step.errors.length > 0 && (
          <ul className="mt-1 space-y-0.5 font-mono text-red-300/80">
            {step.errors.slice(0, 5).map((e, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: the list only grows at the end, so an index always names the same item
              <li key={i} className="truncate" title={e.message}>
                {e.file ? `${e.file}:${e.line} ` : ""}
                {e.message.split("\n")[0]}
              </li>
            ))}
            {step.errors.length > 5 && <li>…and {step.errors.length - 5} more</li>}
          </ul>
        )}
        {step.notes.map((n, i) => (
          <div
            // biome-ignore lint/suspicious/noArrayIndexKey: the list only grows at the end, so an index always names the same item
            key={i}
            className={`mt-1 flex items-start gap-1 ${
              n.kind === "status" ? "text-zinc-500" : n.kind === "warning" ? "text-amber-300/80" : "text-red-300"
            }`}
          >
            {n.kind !== "status" && <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />}
            <span className="break-words">{n.text}</span>
          </div>
        ))}
      </div>
    </li>
  );
}
