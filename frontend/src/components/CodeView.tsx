import Editor, { type OnMount } from "@monaco-editor/react";
import { ChevronDown, ChevronRight, FileCode2, Folder, GitCommitHorizontal, Save } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type Commit } from "../lib/api";
import { type LiveFile, useWorkspace } from "../lib/store";
import { useTypewriter } from "../lib/useTypewriter";

type MonacoEditor = Parameters<OnMount>[0];
type DecorationsCollection = ReturnType<MonacoEditor["createDecorationsCollection"]>;

interface TreeNode {
  name: string;
  path: string;
  children?: TreeNode[];
}

function buildTree(paths: string[]): TreeNode[] {
  const top: TreeNode[] = [];
  for (const p of paths) {
    const parts = p.split("/");
    let siblings = top;
    for (const [i, part] of parts.entries()) {
      const isFile = i === parts.length - 1;
      let child = siblings.find((c) => c.name === part);
      if (!child) {
        child = { name: part, path: parts.slice(0, i + 1).join("/"), children: isFile ? undefined : [] };
        siblings.push(child);
      }
      siblings = child.children ?? [];
    }
  }
  // Folders first, then files, each by name.
  const sort = (nodes: TreeNode[]): TreeNode[] => {
    nodes.sort((a, b) => (!!b.children === !!a.children ? a.name.localeCompare(b.name) : b.children ? 1 : -1));
    for (const n of nodes) if (n.children) sort(n.children);
    return nodes;
  };
  return sort(top);
}

const LANG: Record<string, string> = {
  ts: "typescript",
  tsx: "typescript",
  js: "javascript",
  jsx: "javascript",
  json: "json",
  css: "css",
  html: "html",
  md: "markdown",
};

/** `locked`: a build is running. The agents may rewrite any file, so the editor is read-only
 *  until it ends; saving a stale buffer would overwrite their work. */
export default function CodeView({ projectId, locked = false }: { projectId: string; locked?: boolean }) {
  const { fileVersion, selectedFile, selectFile, liveFile } = useWorkspace();
  const [files, setFiles] = useState<string[]>([]);
  const [content, setContent] = useState("");
  const [saved, setSaved] = useState("");
  const [saveError, setSaveError] = useState<string | null>(null);
  const dirty = content !== saved;

  // biome-ignore lint/correctness/useExhaustiveDependencies: fileVersion changes when the agents write files; list them again
  useEffect(() => {
    api.listFiles(projectId).then((r) => setFiles(r.files));
  }, [projectId, fileVersion]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: reload when the file is rewritten (fileVersion), but not on every keystroke (dirty)
  useEffect(() => {
    if (!selectedFile) return;
    if (dirty) return; // don't clobber unsaved manual edits
    api
      .readFile(projectId, selectedFile)
      .then((r) => {
        setContent(r.content);
        setSaved(r.content);
      })
      .catch(() => selectFile(null));
  }, [projectId, selectedFile, fileVersion]);

  const save = useCallback(async () => {
    if (!selectedFile || locked) return;
    try {
      // The agents may have rewritten the file while it had unsaved edits (the reload is
      // skipped then). Don't overwrite their version without asking.
      const onDisk = await api
        .readFile(projectId, selectedFile)
        .then((r) => r.content)
        .catch(() => null);
      if (onDisk !== saved && !confirm(`${selectedFile} has changed since you opened it. Save your version over it?`)) {
        setSaveError("Not saved: the file changed since you opened it");
        return;
      }
      await api.writeFile(projectId, selectedFile, content);
      setSaved(content);
      setSaveError(null);
    } catch (e) {
      setSaveError((e as Error).message);
    }
  }, [projectId, selectedFile, content, saved, locked]);

  const tree = useMemo(() => buildTree(files), [files]);
  const ext = selectedFile?.split(".").pop() ?? "";

  return (
    <div className="flex h-full bg-zinc-950">
      <div className="flex w-56 shrink-0 flex-col border-r border-zinc-800 text-sm">
        <div className="flex-1 overflow-y-auto py-2">
          {tree.map((n) => (
            <TreeItem
              key={n.path}
              node={n}
              depth={0}
              selected={liveFile?.path ?? selectedFile}
              onSelect={(p) => {
                if (liveFile) return; // agents are typing; the tree follows them
                if (dirty && !confirm("Discard unsaved changes?")) return;
                setSaved(content); // allow load
                selectFile(p);
              }}
            />
          ))}
        </div>
        <HistoryPanel projectId={projectId} version={fileVersion} />
      </div>
      {liveFile ? (
        <LiveEditor live={liveFile} />
      ) : (
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex h-9 items-center justify-between border-b border-zinc-800 px-3 text-xs text-zinc-400">
            <span className="font-mono">
              {selectedFile ?? "Select a file"}
              {dirty && <span className="ml-1 text-amber-400">●</span>}
            </span>
            <div className="flex items-center gap-2">
              {locked && <span className="text-zinc-500">Read-only while the agents work</span>}
              {saveError && <span className="text-red-400">{saveError}</span>}
              <button
                type="button"
                onClick={save}
                disabled={!dirty || locked}
                className="inline-flex items-center gap-1 rounded px-2 py-1 hover:bg-zinc-800 disabled:opacity-40"
              >
                <Save className="h-3.5 w-3.5" /> Save
              </button>
            </div>
          </div>
          {/* biome-ignore lint/a11y/noStaticElementInteractions: catches Ctrl+S from the editor inside; not a control itself */}
          <div
            className="flex-1"
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === "s") {
                e.preventDefault();
                save();
              }
            }}
          >
            {selectedFile && (
              <Editor
                theme="vs-dark"
                path={selectedFile}
                language={LANG[ext] ?? "plaintext"}
                value={content}
                onChange={(v) => setContent(v ?? "")}
                options={{
                  minimap: { enabled: false },
                  fontSize: 13,
                  scrollBeyondLastLine: false,
                  tabSize: 2,
                  readOnly: locked,
                }}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

const AGENT_VERB: Record<string, string> = { coder: "Coder is writing", fixer: "Fixer is editing" };

/** Read-only editor that replays the agent's output as human-like typing. */
function LiveEditor({ live }: { live: LiveFile }) {
  const endLive = useWorkspace((s) => s.endLive);
  const { text, caret, caughtUp } = useTypewriter(live.target, live.base, `${live.seq}`);
  const editorRef = useRef<MonacoEditor | null>(null);
  const decorations = useRef<DecorationsCollection | null>(null);
  const ext = live.path.split(".").pop() ?? "";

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
          language={LANG[ext] ?? "plaintext"}
          value={text}
          onMount={(editor) => {
            editorRef.current = editor;
            decorations.current = editor.createDecorationsCollection();
          }}
          options={{
            readOnly: true,
            domReadOnly: true,
            minimap: { enabled: false },
            fontSize: 13,
            scrollBeyondLastLine: false,
            renderValidationDecorations: "off",
            tabSize: 2,
          }}
        />
      </div>
    </div>
  );
}

function HistoryPanel({ projectId, version }: { projectId: string; version: number }) {
  const [open, setOpen] = useState(false);
  const [commits, setCommits] = useState<Commit[]>([]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: version changes when files are written (new commits)
  useEffect(() => {
    if (open)
      api
        .history(projectId)
        .then((r) => setCommits(r.commits))
        .catch(() => setCommits([]));
  }, [open, projectId, version]);

  return (
    <div className="border-t border-zinc-800">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-1.5 px-2 py-1.5 text-xs text-zinc-400 hover:text-zinc-200"
      >
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        <GitCommitHorizontal className="h-3.5 w-3.5" /> History
      </button>
      {open && (
        <ol className="max-h-64 space-y-1.5 overflow-y-auto px-2 pb-2 text-xs">
          {commits.length === 0 && <li className="text-zinc-600">No commits yet</li>}
          {commits.map((c) => (
            <li key={c.hash} title={c.files.join("\n")}>
              <div className="truncate text-zinc-300">{c.message}</div>
              <div className="text-zinc-600">
                <span className="font-mono">{c.hash}</span> · {new Date(c.date).toLocaleTimeString()}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function TreeItem({
  node,
  depth,
  selected,
  onSelect,
}: {
  node: TreeNode;
  depth: number;
  selected: string | null;
  onSelect: (path: string) => void;
}) {
  const [open, setOpen] = useState(depth === 0 && node.name === "src");
  const pad = { paddingLeft: 8 + depth * 12 };
  if (node.children) {
    return (
      <div>
        <button
          type="button"
          style={pad}
          onClick={() => setOpen(!open)}
          className="flex w-full items-center gap-1 py-0.5 pr-2 text-zinc-300 hover:bg-zinc-900"
        >
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          <Folder className="h-3.5 w-3.5 text-zinc-500" />
          {node.name}
        </button>
        {open &&
          node.children.map((c) => (
            <TreeItem key={c.path} node={c} depth={depth + 1} selected={selected} onSelect={onSelect} />
          ))}
      </div>
    );
  }
  return (
    <button
      type="button"
      style={{ paddingLeft: pad.paddingLeft + 18 }}
      onClick={() => onSelect(node.path)}
      className={`flex w-full items-center gap-1.5 truncate py-0.5 pr-2 text-left ${
        selected === node.path ? "bg-indigo-500/20 text-indigo-200" : "text-zinc-400 hover:bg-zinc-900"
      }`}
    >
      <FileCode2 className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
      <span className="truncate">{node.name}</span>
    </button>
  );
}
