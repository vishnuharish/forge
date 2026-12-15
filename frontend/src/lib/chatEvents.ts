import type { AgentEvent, Message } from "./api";
import type { LiveFile } from "./store";

/** What the chat panel shows for one project. */
export interface ChatState {
  messages: Message[];
  running: boolean;
  liveEvents: AgentEvent[];
  liveReply: string;
  pendingUser: string | null;
  // Human imitation mode of the current run, as the server announced it; null until it has.
  runMode: boolean | null;
  connected: boolean;
  error: string | null;
}

export const emptyChat: ChatState = {
  messages: [],
  running: false,
  liveEvents: [],
  liveReply: "",
  pendingUser: null,
  runMode: null,
  connected: false,
  error: null,
};

/** The user sent a message: show it at once and clear the previous run's timeline. */
export function messageSent(state: ChatState, content: string): ChatState {
  return {
    ...state,
    pendingUser: content,
    running: true,
    runMode: null,
    liveEvents: [],
    liveReply: "",
    error: null,
  };
}

/** The run is over and `messages` (reloaded from the server) now holds its request and reply. */
export function runFinished(state: ChatState, messages: Message[]): ChatState {
  return { ...state, messages, running: false, liveEvents: [], liveReply: "", pendingUser: null };
}

/**
 * The chat state after one server event. `done` changes nothing here: the hook reloads the
 * messages first and then calls `runFinished`, so the reply never shows twice.
 */
export function chatAfterEvent(state: ChatState, ev: AgentEvent): ChatState {
  switch (ev.type) {
    case "run_state":
      return {
        ...state,
        running: ev.running,
        liveEvents: ev.events,
        liveReply: ev.partial_reply,
        runMode: ev.human_imitation ?? null,
      };
    case "run_started": {
      // Kept in the timeline for its run id; a client that connected as the run started may
      // already have it from run_state.
      const seen = state.liveEvents.some((e) => e.type === "run_started" && e.run_id === ev.run_id);
      const liveEvents = seen ? state.liveEvents : [...state.liveEvents, ev];
      return { ...state, running: true, runMode: ev.human_imitation ?? null, liveEvents };
    }
    case "token":
      return { ...state, liveReply: state.liveReply + ev.text };
    case "file_stream": // drives the editor only
    case "done":
      return state;
    // The timeline keeps a row per file, without the file's content (it can be large).
    case "file_start":
      return { ...state, liveEvents: [...state.liveEvents, { ...ev, base: undefined }] };
    case "file_written":
      return { ...state, liveEvents: [...state.liveEvents, { ...ev, content: undefined }] };
    case "error":
      return { ...state, error: ev.message, liveEvents: [...state.liveEvents, ev] };
    default:
      return { ...state, liveEvents: [...state.liveEvents, ev] };
  }
}

/** The parts of the workspace store that server events drive. */
export interface WorkspaceActions {
  liveFile: LiveFile | null;
  startLive: (path: string, agent: string, base: string) => void;
  updateLive: (path: string, target: string, done?: boolean) => void;
  bumpFiles: () => void;
  reloadPreview: () => void;
}

/** What one server event does to the editor, the file list and the preview. */
export function applyToWorkspace(workspace: WorkspaceActions, ev: AgentEvent): void {
  switch (ev.type) {
    case "file_start":
      // live: false (human imitation off): a timeline row only, no typing in the editor.
      if (ev.live !== false) workspace.startLive(ev.path, ev.agent, ev.base ?? "");
      break;
    case "file_stream":
      workspace.updateLive(ev.path, ev.content);
      break;
    case "file_written":
      if (ev.content != null) workspace.updateLive(ev.path, ev.content, true);
      workspace.bumpFiles();
      break;
    case "file_deleted":
      workspace.bumpFiles();
      break;
    case "done": {
      // A stopped run may end mid-file: let the editor finish what it has and hand back.
      const live = workspace.liveFile;
      if (live) workspace.updateLive(live.path, live.target, true);
      workspace.bumpFiles();
      workspace.reloadPreview();
      break;
    }
  }
}
