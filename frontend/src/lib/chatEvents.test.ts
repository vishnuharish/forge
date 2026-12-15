import { describe, expect, it, vi } from "vitest";
import type { AgentEvent, Message } from "./api";
import {
  applyToWorkspace,
  chatAfterEvent,
  emptyChat,
  messageSent,
  runFinished,
  type WorkspaceActions,
} from "./chatEvents";

const message = (id: number, content: string): Message => ({
  id,
  project_id: "p1",
  role: "assistant",
  content,
  events: [],
  created_at: "2026-12-15T00:00:00Z",
});

function fakeWorkspace(liveFile: WorkspaceActions["liveFile"] = null): WorkspaceActions {
  return { liveFile, startLive: vi.fn(), updateLive: vi.fn(), bumpFiles: vi.fn(), reloadPreview: vi.fn() };
}

describe("chatAfterEvent", () => {
  it("shows a sent message at once and clears the last run", () => {
    const before = { ...emptyChat, liveEvents: [{ type: "warning", message: "old" } as AgentEvent], error: "x" };
    const after = messageSent(before, "add a footer");
    expect(after).toMatchObject({
      pendingUser: "add a footer",
      running: true,
      runMode: null,
      liveEvents: [],
      error: null,
    });
  });

  it("takes the run's mode from run_started", () => {
    const after = chatAfterEvent(emptyChat, { type: "run_started", human_imitation: false });
    expect(after.running).toBe(true);
    expect(after.runMode).toBe(false);
  });

  it("keeps run_started in the timeline once, for its run id", () => {
    const started: AgentEvent = { type: "run_started", run_id: "9f3a01c2", human_imitation: true };
    const once = chatAfterEvent(emptyChat, started);
    expect(once.liveEvents).toEqual([started]);
    // A client that connected as the run started got it in run_state already.
    expect(chatAfterEvent(once, started).liveEvents).toEqual([started]);
  });

  it("restores a run in progress from run_state", () => {
    const events: AgentEvent[] = [{ type: "agent_start", agent: "coder", label: "Coder" }];
    const after = chatAfterEvent(emptyChat, {
      type: "run_state",
      running: true,
      events,
      partial_reply: "Working",
      human_imitation: true,
    });
    expect(after).toMatchObject({ running: true, liveEvents: events, liveReply: "Working", runMode: true });
  });

  it("leaves the mode unknown when the server does not say", () => {
    const after = chatAfterEvent(emptyChat, { type: "run_state", running: false, events: [], partial_reply: "" });
    expect(after.runMode).toBeNull();
  });

  it("appends streamed reply tokens", () => {
    const one = chatAfterEvent(emptyChat, { type: "token", agent: "responder", text: "Hel" });
    expect(chatAfterEvent(one, { type: "token", agent: "responder", text: "lo" }).liveReply).toBe("Hello");
  });

  it("keeps timeline rows for files without their content", () => {
    let state = chatAfterEvent(emptyChat, { type: "file_start", agent: "coder", path: "src/App.tsx", base: "old" });
    state = chatAfterEvent(state, { type: "file_stream", agent: "coder", path: "src/App.tsx", content: "ne" });
    state = chatAfterEvent(state, {
      type: "file_written",
      agent: "coder",
      path: "src/App.tsx",
      lines: 1,
      content: "new",
    });
    expect(state.liveEvents).toEqual([
      { type: "file_start", agent: "coder", path: "src/App.tsx", base: undefined },
      { type: "file_written", agent: "coder", path: "src/App.tsx", lines: 1, content: undefined },
    ]);
  });

  it("records an error in the state and the timeline", () => {
    const after = chatAfterEvent(emptyChat, { type: "error", message: "A build is already running." });
    expect(after.error).toBe("A build is already running.");
    expect(after.liveEvents).toHaveLength(1);
  });

  it("waits for the reloaded messages before ending the run", () => {
    const running = { ...emptyChat, running: true, pendingUser: "hi", liveReply: "Hel" };
    const done: AgentEvent = { type: "done", status: "ok", message: message(2, "Hello") };
    expect(chatAfterEvent(running, done)).toBe(running);
    const finished = runFinished(running, [message(1, "hi"), message(2, "Hello")]);
    expect(finished).toMatchObject({ running: false, pendingUser: null, liveReply: "", liveEvents: [] });
    expect(finished.messages).toHaveLength(2);
  });
});

describe("applyToWorkspace", () => {
  it("starts live typing for a live file", () => {
    const ws = fakeWorkspace();
    applyToWorkspace(ws, { type: "file_start", agent: "fixer", path: "src/App.tsx", base: "old" });
    expect(ws.startLive).toHaveBeenCalledWith("src/App.tsx", "fixer", "old");
  });

  it("does not type when human imitation is off", () => {
    const ws = fakeWorkspace();
    applyToWorkspace(ws, { type: "file_start", agent: "coder", path: "src/App.tsx", live: false });
    expect(ws.startLive).not.toHaveBeenCalled();
  });

  it("streams into the editor and finishes the file when it is written", () => {
    const ws = fakeWorkspace();
    applyToWorkspace(ws, { type: "file_stream", agent: "coder", path: "a.ts", content: "ex" });
    applyToWorkspace(ws, { type: "file_written", agent: "coder", path: "a.ts", lines: 1, content: "export {}" });
    expect(ws.updateLive).toHaveBeenNthCalledWith(1, "a.ts", "ex");
    expect(ws.updateLive).toHaveBeenNthCalledWith(2, "a.ts", "export {}", true);
    expect(ws.bumpFiles).toHaveBeenCalledOnce();
  });

  it("refreshes the file list when a file is deleted", () => {
    const ws = fakeWorkspace();
    applyToWorkspace(ws, { type: "file_deleted", path: "src/old.ts" });
    expect(ws.bumpFiles).toHaveBeenCalledOnce();
  });

  it("finishes a file cut off by a stopped run and reloads the preview", () => {
    const live = { path: "a.ts", agent: "coder", base: "", target: "half", done: false, seq: 1 };
    const ws = fakeWorkspace(live);
    applyToWorkspace(ws, { type: "done", status: "cancelled", message: message(3, "Stopped") });
    expect(ws.updateLive).toHaveBeenCalledWith("a.ts", "half", true);
    expect(ws.bumpFiles).toHaveBeenCalledOnce();
    expect(ws.reloadPreview).toHaveBeenCalledOnce();
  });

  it("ignores events that only concern the chat", () => {
    const ws = fakeWorkspace();
    applyToWorkspace(ws, { type: "token", agent: "responder", text: "hi" });
    expect(
      [ws.startLive, ws.updateLive, ws.bumpFiles, ws.reloadPreview].some((f) => vi.mocked(f).mock.calls.length),
    ).toBe(false);
  });
});
