import type { AgentEvent, BuildError } from "../../lib/api";

/** One agent's part of a run, as the timeline shows it. */
export interface Step {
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

/** Fold a run's events into one step per agent_start, with the files, build errors and notes
 * that came while it ran. */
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
