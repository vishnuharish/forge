import { Check, ChevronDown, ChevronRight, XCircle } from "lucide-react";
import { useState } from "react";
import type { AgentEvent } from "../lib/api";
import StepRow from "./timeline/StepRow";
import { buildSteps, runIdOf } from "./timeline/steps";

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
