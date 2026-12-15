import { Code2, ExternalLink, Eye, FileText, Monitor, RotateCw, Smartphone } from "lucide-react";
import { useEffect, useState } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";
import { useParams } from "react-router-dom";
import ChatPanel from "../components/ChatPanel";
import CodeView from "../components/CodeView";
import Logo from "../components/Logo";
import PreviewFrame from "../components/PreviewFrame";
import { IconButton, TabButton } from "../components/project/buttons";
import HumanImitationToggle from "../components/project/HumanImitationToggle";
import SpecView from "../components/SpecView";
import { api } from "../lib/api";
import { useWorkspace } from "../lib/store";
import { useChat } from "../lib/useChat";
import { useFollowAgents } from "../lib/useFollowAgents";
import { useHumanImitation } from "../lib/useHumanImitation";
import { useInitialPrompt } from "../lib/useInitialPrompt";
import { usePreview } from "../lib/usePreview";

/** One page per project: keyed by id so moving to another project starts with fresh state
 *  (tab, run mode, pending return to the preview) instead of the previous project's. */
export default function ProjectPage() {
  const { id = "" } = useParams();
  return <ProjectView key={id} id={id} />;
}

function ProjectView({ id }: { id: string }) {
  const initialPrompt = useInitialPrompt();
  const [name, setName] = useState("");
  const [device, setDevice] = useState<"desktop" | "mobile">("desktop");
  const chat = useChat(id, initialPrompt);
  const preview = usePreview(id);
  const reloadPreview = useWorkspace((s) => s.reloadPreview);
  const typing = useWorkspace((s) => s.liveFile !== null);
  const humanImitation = useHumanImitation(id);
  // Follow the agents in the code tab if this run imitates a human (or, before it says, if the
  // setting does). Off: the tab and the selected file stay as they are.
  const follow = chat.runMode ?? humanImitation.value ?? true;
  const { tab, pickTab } = useFollowAgents({ follow, running: chat.running, typing });

  useEffect(() => {
    api.getProject(id).then((r) => setName(r.project.name));
  }, [id]);

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-zinc-800 px-4">
        <div className="flex items-center gap-3 text-sm">
          <Logo />
          <span className="text-zinc-600">/</span>
          <span className="max-w-xs truncate text-zinc-300">{name}</span>
        </div>
        <div className="flex items-center gap-1 rounded-lg bg-zinc-900 p-0.5 text-sm">
          <TabButton active={tab === "preview"} onClick={() => pickTab("preview")} icon={<Eye className="h-4 w-4" />}>
            Preview
          </TabButton>
          <TabButton active={tab === "code"} onClick={() => pickTab("code")} icon={<Code2 className="h-4 w-4" />}>
            Code
          </TabButton>
          <TabButton active={tab === "spec"} onClick={() => pickTab("spec")} icon={<FileText className="h-4 w-4" />}>
            Spec
          </TabButton>
        </div>
        <div className="flex items-center gap-1 text-zinc-400">
          <HumanImitationToggle setting={humanImitation} running={chat.running} />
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
            <a
              href={preview.url}
              target="_blank"
              rel="noreferrer"
              title="Open in new tab"
              className="rounded p-1.5 hover:bg-zinc-800 hover:text-zinc-100"
            >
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
          {tab === "code" && <CodeView projectId={id} locked={chat.running} />}
          {tab === "spec" && <SpecView projectId={id} running={chat.running} />}
        </Panel>
      </Group>
    </div>
  );
}
