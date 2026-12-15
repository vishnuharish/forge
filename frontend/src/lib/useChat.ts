import { useCallback, useEffect, useRef, useState } from "react";
import { type AgentEvent, api, type Message } from "./api";
import { useWorkspace } from "./store";

interface ChatState {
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

/** Chat connection for one project: history over REST, live agent events over WebSocket. */
export function useChat(projectId: string, initialPrompt?: string | null) {
  const [state, setState] = useState<ChatState>({
    messages: [],
    running: false,
    liveEvents: [],
    liveReply: "",
    pendingUser: null,
    runMode: null,
    connected: false,
    error: null,
  });
  const wsRef = useRef<WebSocket | null>(null);
  const initialSent = useRef(false);
  const { bumpFiles, reloadPreview } = useWorkspace();

  const send = useCallback((content: string) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN || !content.trim()) return false;
    ws.send(JSON.stringify({ type: "message", content }));
    setState((s) => ({
      ...s,
      pendingUser: content,
      running: true,
      runMode: null,
      liveEvents: [],
      liveReply: "",
      error: null,
    }));
    return true;
  }, []);

  const stop = useCallback(() => {
    wsRef.current?.send(JSON.stringify({ type: "stop" }));
  }, []);

  useEffect(() => {
    let closed = false;
    let retry: ReturnType<typeof setTimeout> | undefined;

    api.getProject(projectId).then(({ messages }) => {
      setState((s) => ({ ...s, messages }));
    });

    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${location.host}/ws/projects/${projectId}/chat`);
      wsRef.current = ws;

      ws.onopen = () => {
        setState((s) => ({ ...s, connected: true }));
        if (initialPrompt && !initialSent.current) {
          initialSent.current = true;
          send(initialPrompt);
        }
      };
      ws.onclose = () => {
        setState((s) => ({ ...s, connected: false }));
        if (!closed) retry = setTimeout(connect, 1500);
      };
      ws.onmessage = (msg) => {
        const ev = JSON.parse(msg.data) as AgentEvent;
        switch (ev.type) {
          case "run_state":
            setState((s) => ({
              ...s,
              running: ev.running,
              liveEvents: ev.events,
              liveReply: ev.partial_reply,
              runMode: ev.human_imitation ?? null,
            }));
            break;
          case "run_started":
            setState((s) => ({ ...s, running: true, runMode: ev.human_imitation ?? null }));
            break;
          case "token":
            setState((s) => ({ ...s, liveReply: s.liveReply + ev.text }));
            break;
          // Live typing: these drive the editor, not the chat timeline.
          case "file_stream":
            useWorkspace.getState().updateLive(ev.path, ev.content);
            break;
          case "file_start":
            if (ev.live !== false) useWorkspace.getState().startLive(ev.path, ev.agent, ev.base ?? "");
            setState((s) => ({ ...s, liveEvents: [...s.liveEvents, { ...ev, base: undefined }] }));
            break;
          case "file_written":
            if (ev.content != null) useWorkspace.getState().updateLive(ev.path, ev.content, true);
            bumpFiles();
            setState((s) => ({ ...s, liveEvents: [...s.liveEvents, { ...ev, content: undefined }] }));
            break;
          case "done": {
            const live = useWorkspace.getState().liveFile;
            if (live) useWorkspace.getState().updateLive(live.path, live.target, true);
            // Reload the history so the user message (saved server-side) appears in order.
            api.getProject(projectId).then(({ messages }) => {
              setState((s) => ({
                ...s,
                messages,
                running: false,
                liveEvents: [],
                liveReply: "",
                pendingUser: null,
              }));
            });
            bumpFiles();
            reloadPreview();
            break;
          }
          case "error":
            setState((s) => ({ ...s, error: ev.message, liveEvents: [...s.liveEvents, ev] }));
            break;
          default:
            if (ev.type === "file_deleted") bumpFiles();
            setState((s) => ({ ...s, liveEvents: [...s.liveEvents, ev] }));
        }
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      wsRef.current?.close();
    };
  }, [projectId, initialPrompt, send, bumpFiles, reloadPreview]);

  return { ...state, send, stop };
}
