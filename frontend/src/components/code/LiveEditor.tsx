import Editor, { type OnMount } from "@monaco-editor/react";
import { useEffect, useRef } from "react";
import { type LiveFile, useWorkspace } from "../../lib/store";
import { useTypewriter } from "../../lib/useTypewriter";
import { EDITOR_OPTIONS, languageOf } from "./languages";

type MonacoEditor = Parameters<OnMount>[0];
type DecorationsCollection = ReturnType<MonacoEditor["createDecorationsCollection"]>;

const AGENT_VERB: Record<string, string> = { coder: "Coder is writing", fixer: "Fixer is editing" };

/** Read-only editor that replays the agent's output as human-like typing. */
export default function LiveEditor({ live }: { live: LiveFile }) {
  const endLive = useWorkspace((s) => s.endLive);
  const { text, caret, caughtUp } = useTypewriter(live.target, live.base, `${live.seq}`);
  const editorRef = useRef<MonacoEditor | null>(null);
  const decorations = useRef<DecorationsCollection | null>(null);

  // Follow the caret: keep the edited line in view, highlight it, draw a blinking caret.
  // biome-ignore lint/correctness/useExhaustiveDependencies: text changes the editor's model, so the decorations are placed again
  useEffect(() => {
    const editor = editorRef.current;
    const model = editor?.getModel();
    if (!editor || !model) return;
    const pos = model.getPositionAt(caret);
    editor.revealLineInCenterIfOutsideViewport(pos.lineNumber);
    const before = model.getPositionAt(Math.max(0, caret - 1));
    decorations.current?.set([
      {
        range: { startLineNumber: pos.lineNumber, startColumn: 1, endLineNumber: pos.lineNumber, endColumn: 1 },
        options: { isWholeLine: true, className: "typing-line" },
      },
      ...(caret > 0
        ? [
            {
              range: {
                startLineNumber: before.lineNumber,
                startColumn: before.column,
                endLineNumber: pos.lineNumber,
                endColumn: pos.column,
              },
              options: { inlineClassName: "typing-caret" },
            },
          ]
        : []),
    ]);
  }, [caret, text]);

  // When the agent has finished this file and the animation caught up, hand back the editor.
  useEffect(() => {
    if (!live.done || !caughtUp) return;
    const t = setTimeout(endLive, 1200);
    return () => clearTimeout(t);
  }, [live.done, caughtUp, endLive]);

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <div className="flex h-9 items-center gap-2 border-b border-zinc-800 px-3 text-xs text-zinc-400">
        <span
          className={`h-2 w-2 rounded-full ${caughtUp && live.done ? "bg-emerald-400" : "animate-pulse bg-indigo-400"}`}
        />
        <span>{AGENT_VERB[live.agent] ?? "Agent is editing"}</span>
        <span className="font-mono text-zinc-300">{live.path}</span>
        {live.base && <span className="text-zinc-600">(diff edit)</span>}
      </div>
      <div className="flex-1">
        <Editor
          theme="vs-dark"
          path={`__live__/${live.path}`}
          language={languageOf(live.path)}
          value={text}
          onMount={(editor) => {
            editorRef.current = editor;
            decorations.current = editor.createDecorationsCollection();
          }}
          options={{ ...EDITOR_OPTIONS, readOnly: true, domReadOnly: true, renderValidationDecorations: "off" }}
        />
      </div>
    </div>
  );
}
