import { ArrowUp, Loader2, Square, WifiOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import type { useChat } from "../lib/useChat";
import AgentTimeline from "./AgentTimeline";
import { buildSteps } from "./timeline/steps";

type Chat = ReturnType<typeof useChat>;

/** The conversation: past replies with their timelines, the run in progress, and the input. */
export default function ChatPanel({ chat }: { chat: Chat }) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll to the bottom whenever the conversation grows
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chat.messages.length, chat.liveEvents.length, chat.liveReply, chat.pendingUser]);

  return (
    <div className="flex h-full flex-col bg-zinc-950">
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {chat.messages.length === 0 && !chat.pendingUser && (
          <p className="mt-10 text-center text-sm text-zinc-500">
            Describe the app you want, and the agents will plan, code, and test it.
          </p>
        )}
        {chat.messages.map((m) =>
          m.role === "user" ? (
            <UserBubble key={m.id} text={m.content} />
          ) : (
            <div key={m.id} className="space-y-2">
              <AgentTimeline events={m.events} />
              <AssistantText text={m.content} />
            </div>
          ),
        )}
        {chat.pendingUser && <UserBubble text={chat.pendingUser} />}
        {chat.running && (
          <div className="space-y-2">
            {buildSteps(chat.liveEvents).length > 0 ? (
              <AgentTimeline events={chat.liveEvents} live />
            ) : (
              <div className="flex items-center gap-2 text-xs text-zinc-500">
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> Starting agents…
              </div>
            )}
            {chat.liveReply && <AssistantText text={chat.liveReply} />}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="border-t border-zinc-800 p-3">
        {!chat.connected && (
          <div className="mb-2 flex items-center gap-1.5 text-xs text-amber-400">
            <WifiOff className="h-3.5 w-3.5" /> Reconnecting to backend…
          </div>
        )}
        <MessageBox chat={chat} />
      </div>
    </div>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-indigo-600/90 px-3.5 py-2 text-sm">
        {text}
      </div>
    </div>
  );
}

function AssistantText({ text }: { text: string }) {
  return (
    <div className="prose prose-sm prose-invert max-w-none prose-p:my-1.5 prose-ul:my-1.5 prose-code:text-pink-300">
      <Markdown>{text}</Markdown>
    </div>
  );
}

/** Enter sends, Shift+Enter adds a line; during a run the send button becomes Stop. */
function MessageBox({ chat }: { chat: Chat }) {
  const [input, setInput] = useState("");
  const submit = () => {
    if (chat.running) return;
    if (chat.send(input)) setInput("");
  };
  return (
    <div className="flex items-end gap-2 rounded-xl border border-zinc-800 bg-zinc-900 p-2 focus-within:border-zinc-600">
      <textarea
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
        rows={2}
        placeholder={chat.running ? "Agents are working…" : "Ask for a change…"}
        aria-label="Message"
        className="max-h-40 flex-1 resize-none bg-transparent px-1 text-sm outline-none placeholder:text-zinc-500"
      />
      {chat.running ? (
        <button type="button" onClick={chat.stop} title="Stop" className="rounded-lg bg-zinc-700 p-2 hover:bg-zinc-600">
          <Square className="h-4 w-4" />
        </button>
      ) : (
        <button
          type="button"
          onClick={submit}
          disabled={!input.trim() || !chat.connected}
          title="Send"
          className="rounded-lg bg-indigo-600 p-2 hover:bg-indigo-500 disabled:opacity-40"
        >
          <ArrowUp className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}
