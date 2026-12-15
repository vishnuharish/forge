import { describe, expect, it } from "vitest";
import type { AgentEvent } from "../lib/api";
import { buildSteps, runIdOf } from "./AgentTimeline";

describe("runIdOf", () => {
  it("reads the id from the event that opened the timeline", () => {
    const events: AgentEvent[] = [
      { type: "run_started", run_id: "9f3a01c2", human_imitation: true },
      { type: "agent_start", agent: "router", label: "Understanding your request" },
    ];
    expect(runIdOf(events)).toBe("9f3a01c2");
    expect(buildSteps(events)).toHaveLength(1); // run_started is not a step
  });

  it("has no id for timelines saved before runs had one", () => {
    expect(runIdOf([{ type: "agent_start", agent: "router", label: "x" }])).toBeUndefined();
  });
});
