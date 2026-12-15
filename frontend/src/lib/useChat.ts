import { useCallback, useEffect, useRef, useState } from "react";
import { type AgentEvent, api } from "./api";
import { applyToWorkspace, type ChatState, chatAfterEvent, emptyChat, messageSent, runFinished } from "./chatEvents";
import { useWorkspace } from "./store";

/** Chat connection for one project: history over REST, live agent events over WebSocket. */
export function useChat(projectId: string, initialPrompt?: string | null) {
  const [state, setState] = useState<ChatState>(emptyChat);
  const wsRef = useRef<WebSocket | null>(null);
  const initialSent = useRef(false);

  const send = useCallback((content: string) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN || !content.trim()) return false;
    ws.send(JSON.stringify({ type: "message", content }));
    setState((s) => messageSent(s, content));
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
        applyToWorkspace(useWorkspace.getState(), ev);
        setState((s) => chatAfterEvent(s, ev));
        if (ev.type === "done") {
          // Reload the history so the user message (saved server-side) appears in order.
          api
            .getProject(projectId)
            .then(({ messages }) => setState((s) => runFinished(s, messages)))
            .catch(() =>
              // End the run anyway, or the page would stay "running" (and the editor locked).
              setState((s) => ({
                ...runFinished(s, s.messages),
                error: "The build ended, but the chat could not be reloaded. Refresh the page to see it.",
              })),
            );
        }
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      wsRef.current?.close();
    };
  }, [projectId, initialPrompt, send]);

  return { ...state, send, stop };
}
