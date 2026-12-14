import { useEffect, useState } from "react";
import { useLocation, useParams } from "react-router-dom";
import { Group, Panel, Separator } from "react-resizable-panels";
import { Code2, ExternalLink, Eye, FileText, Keyboard, Monitor, RotateCw, Smartphone } from "lucide-react";
import ChatPanel from "../components/ChatPanel";
import CodeView from "../components/CodeView";
import Logo from "../components/Logo";
import PreviewFrame, { usePreview } from "../components/PreviewFrame";
import SpecView from "../components/SpecView";
import { api } from "../lib/api";
import { useChat } from "../lib/useChat";
import { useWorkspace } from "../lib/store";

export default function ProjectPage() {
  const { id = "" } = useParams();
  const location = useLocation();
  // The first prompt arrives via navigation state from Home. Capture once, then clear it so
  // a page reload doesn't send it again.
  const [initialPrompt] = useState<string | null>(
    () => (location.state as { prompt?: string } | null)?.prompt ?? null,
  );
  useEffect(() => {
    if (initialPrompt) window.history.replaceState({}, "");
  }, [initialPrompt]);

  const [name, setName] = useState("");
  const [tab, setTab] = useState<"preview" | "code" | "spec">("preview");
  const [device, setDevice] = useState<"desktop" | "mobile">("desktop");
  const chat = useChat(id, initialPrompt);
  const preview = usePreview(id);
  const reloadPreview = useWorkspace((s) => s.reloadPreview);
  const typing = useWorkspace((s) => s.liveFile !== null);
  const follow = useWorkspace((s) => s.followAgents);
  const setFollow = useWorkspace((s) => s.setFollow);

  useEffect(() => {
    api.getProject(id).then((r) => setName(r.project.name));
  }, [id]);

  // Follow mode: watch the agents type, then jump back to the result.
  useEffect(() => {
    if (!follow) return;
    if (typing) setTab("code");
    else if (!chat.running) setTab("preview");
  }, [typing, follow, chat.running]);

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-zinc-800 px-4">
        <div className="flex items-center gap-3 text-sm">
          <Logo />
          <span className="text-zinc-600">/</span>
          <span className="max-w-xs truncate text-zinc-300">{name}</span>
        </div>
        <div className="flex items-center gap-1 rounded-lg bg-zinc-900 p-0.5 text-sm">
          <TabButton active={tab === "preview"} onClick={() => setTab("preview")} icon={<Eye className="h-4 w-4" />}>
            Preview
          </TabButton>
          <TabButton active={tab === "code"} onClick={() => setTab("code")} icon={<Code2 className="h-4 w-4" />}>
            Code
          </TabButton>
          <TabButton active={tab === "spec"} onClick={() => setTab("spec")} icon={<FileText className="h-4 w-4" />}>
            Spec
          </TabButton>
        </div>
        <div className="flex items-center gap-1 text-zinc-400">
          <label className="mr-2 flex cursor-pointer items-center gap-1.5 text-xs" title="Switch to the code view while agents type">
            <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} className="accent-indigo-500" />
            <Keyboard className="h-4 w-4" /> Watch agents code
          </label>
          <IconButton title="Desktop" active={device === "desktop"} onClick={() => setDevice("desktop")}>
            <Monitor className="h-4 w-4" />
          </IconButton>
          <IconButton title="Mobile" active={device === "mobile"} onClick={() => setDevice("mobile")}>
            <Smartphone className="h-4 w-4" />
          </IconButton>
          <IconButton title="Reload preview" onClick={reloadPreview}>
            <RotateCw className="h-4 w-4" />
          </IconButton>
          {preview?.url && (
            <a href={preview.url} target="_blank" rel="noreferrer" title="Open in new tab" className="rounded p-1.5 hover:bg-zinc-800 hover:text-zinc-100">
              <ExternalLink className="h-4 w-4" />
            </a>
          )}
        </div>
      </header>

      <Group orientation="horizontal" className="min-h-0 flex-1">
        <Panel defaultSize="34%" minSize="22%" maxSize="60%">
          <ChatPanel chat={chat} />
        </Panel>
        <Separator className="w-1 bg-zinc-800 transition-colors hover:bg-indigo-500 data-[resize-handle-active]:bg-indigo-500" />
        <Panel minSize="30%">
          <div className={tab === "preview" ? "h-full" : "hidden"}>
            <PreviewFrame projectId={id} status={preview} device={device} />
          </div>
          {tab === "code" && <CodeView projectId={id} />}
          {tab === "spec" && <SpecView projectId={id} running={chat.running} />}
        </Panel>
      </Group>
    </div>
  );
}

function TabButton({
  active,
  onClick,
  icon,
  children,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex items-center gap-1.5 rounded-md px-3 py-1 ${
        active ? "bg-zinc-700 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
      }`}
    >
      {icon}
      {children}
    </button>
  );
}

function IconButton({
  title,
  active,
  onClick,
  children,
}: {
  title: string;
  active?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      onClick={onClick}
      className={`rounded p-1.5 hover:bg-zinc-800 hover:text-zinc-100 ${active ? "text-zinc-100" : ""}`}
    >
      {children}
    </button>
  );
}
