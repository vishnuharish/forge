import {
  AlertTriangle,
  Brain,
  Code2,
  FileCode2,
  Hammer,
  Loader2,
  MessageSquare,
  Route,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import { useState } from "react";
import type { Step } from "./steps";

const AGENT_META: Record<string, { name: string; icon: typeof Brain; color: string }> = {
  router: { name: "Router", icon: Route, color: "text-sky-400" },
  planner: { name: "Planner", icon: Brain, color: "text-violet-400" },
  architect: { name: "Architect", icon: Hammer, color: "text-amber-400" },
  coder: { name: "Coder", icon: Code2, color: "text-emerald-400" },
  reviewer: { name: "Reviewer", icon: ShieldCheck, color: "text-cyan-400" },
  fixer: { name: "Fixer", icon: Wrench, color: "text-orange-400" },
  responder: { name: "Responder", icon: MessageSquare, color: "text-pink-400" },
};

const MAX_ERRORS = 5;

/** One agent step: its name and label, what it wrote, its build errors and notes. */
export default function StepRow({ step, running }: { step: Step; running: boolean }) {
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
        <FileList files={step.files} />
        <ErrorList errors={step.errors} />
        <Notes notes={step.notes} />
      </div>
    </li>
  );
}

function FileList({ files }: { files: Step["files"] }) {
  if (!files.length) return null;
  return (
    <ul className="mt-1 space-y-0.5">
      {files.map((f) => (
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
  );
}

/** The first few build errors, one line each; the full message is in the tooltip. */
function ErrorList({ errors }: { errors: Step["errors"] }) {
  if (!errors.length) return null;
  return (
    <ul className="mt-1 space-y-0.5 font-mono text-red-300/80">
      {errors.slice(0, MAX_ERRORS).map((e, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: the list only grows at the end, so an index always names the same item
        <li key={i} className="truncate" title={e.message}>
          {e.file ? `${e.file}:${e.line} ` : ""}
          {e.message.split("\n")[0]}
        </li>
      ))}
      {errors.length > MAX_ERRORS && <li>…and {errors.length - MAX_ERRORS} more</li>}
    </ul>
  );
}

const NOTE_COLOR = { status: "text-zinc-500", warning: "text-amber-300/80", error: "text-red-300" };

function Notes({ notes }: { notes: Step["notes"] }) {
  return notes.map((n, i) => (
    // biome-ignore lint/suspicious/noArrayIndexKey: the list only grows at the end, so an index always names the same item
    <div key={i} className={`mt-1 flex items-start gap-1 ${NOTE_COLOR[n.kind]}`}>
      {n.kind !== "status" && <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />}
      <span className="break-words">{n.text}</span>
    </div>
  ));
}
