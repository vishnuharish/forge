import Editor from "@monaco-editor/react";
import { Save } from "lucide-react";
import { EDITOR_OPTIONS, languageOf } from "./languages";
import type { useOpenFile } from "./useOpenFile";

interface Props {
  file: ReturnType<typeof useOpenFile>;
  locked: boolean;
}

/** The selected file, editable unless a build is running; Save or Ctrl+S writes it. */
export default function FileEditor({ file, locked }: Props) {
  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <div className="flex h-9 items-center justify-between border-b border-zinc-800 px-3 text-xs text-zinc-400">
        <span className="font-mono">
          {file.path ?? "Select a file"}
          {file.dirty && <span className="ml-1 text-amber-400">●</span>}
        </span>
        <div className="flex items-center gap-2">
          {locked && <span className="text-zinc-500">Read-only while the agents work</span>}
          {file.saveError && <span className="text-red-400">{file.saveError}</span>}
          <button
            type="button"
            onClick={file.save}
            disabled={!file.dirty || locked}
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
            file.save();
          }
        }}
      >
        {file.path && (
          <Editor
            theme="vs-dark"
            path={file.path}
            language={languageOf(file.path)}
            value={file.content}
            onChange={(v) => file.setContent(v ?? "")}
            options={{ ...EDITOR_OPTIONS, readOnly: locked }}
          />
        )}
      </div>
    </div>
  );
}
