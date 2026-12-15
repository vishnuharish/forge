import { Code2, ExternalLink, Eye, FileText, Keyboard, Monitor, RotateCw, Smartphone } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";
import { useLocation, useParams } from "react-router-dom";
import ChatPanel from "../components/ChatPanel";
import CodeView from "../components/CodeView";
import Logo from "../components/Logo";
import PreviewFrame, { usePreview } from "../components/PreviewFrame";
import SpecView from "../components/SpecView";
import { api } from "../lib/api";
import { useWorkspace } from "../lib/store";
import { useChat } from "../lib/useChat";

/** One page per project: keyed by id so moving to another project starts with fresh state
 *  (tab, run mode, pending return to the preview) instead of the previous project's. */
export default function ProjectPage() {
  const { id = "" } = useParams();
  return <ProjectView key={id} id={id} />;
}

function ProjectView({ id }: { id: string }) {
  const location = useLocation();
  // The first prompt arrives via navigation state from Home. Capture once, then clear it so
  // a page reload doesn't send it again.
  const [initialPrompt] = useState<string | null>(() => (location.state as { prompt?: string } | null)?.prompt ?? null);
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
  // The saved setting, used from the next run. A run keeps the mode it started with
  // (chat.runMode), so flipping the toggle mid-build changes nothing until the next one.
  // null: not loaded yet for this project (or the load failed); the toggle is disabled.
  const [humanImitation, setHumanImitation] = useState<boolean | null>(null);
  const [prefsError, setPrefsError] = useState(false);
  const saveSeq = useRef(0); // only the latest save's outcome may change the toggle
  const follow = chat.runMode ?? humanImitation ?? true;

  useEffect(() => {
    api.getProject(id).then((r) => setName(r.project.name));
  }, [id]);

  useEffect(() => {
    let current = true; // ignore a response for a project we have left
    saveSeq.current++; // and the outcome of a save still in flight for it
    setHumanImitation(null);
    setPrefsError(false);
    api
      .getPreferences(id)
      .then((p) => current && setHumanImitation(p.human_imitation))
      .catch(() => current && setPrefsError(true));
    return () => {
      current = false;
    };
  }, [id]);

  const toggleHumanImitation = (on: boolean) => {
    const seq = ++saveSeq.current;
    setHumanImitation(on);
    api
      .savePreferences(id, { human_imitation: on })
      .then((p) => seq === saveSeq.current && setHumanImitation(p.human_imitation))
      .catch(() => {
        // Show what the server has, not a guess.
        if (seq !== saveSeq.current) return;
        api
          .getPreferences(id)
          .then((p) => seq === saveSeq.current && setHumanImitation(p.human_imitation))
          .catch(() => {
            if (seq !== saveSeq.current) return;
            setHumanImitation(null);
            setPrefsError(true);
          });
      });
  };

  // Human imitation: watch the agents type in the code tab, then jump back to the result.
  // Off: the tab and the selected file stay as they are; the open file reloads when rewritten.
  useEffect(() => {
    if (follow && typing) setTab("code");
  }, [typing, follow]);
  // When a followed run ends, go back to the preview once the editor has finished replaying
  // the typing (it runs behind the stream); switching earlier would cut the live editor off.
  const wasRunning = useRef(chat.running);
  const [returnToPreview, setReturnToPreview] = useState(false);
  useEffect(() => {
    if (wasRunning.current && !chat.running && follow) setReturnToPreview(true);
    if (chat.running) setReturnToPreview(false);
    wasRunning.current = chat.running;
  }, [chat.running, follow]);
  // Choosing a tab yourself cancels a pending return, even if the replay finishes later.
  const pickTab = (next: typeof tab) => {
    setReturnToPreview(false);
    setTab(next);
  };
  useEffect(() => {
    if (returnToPreview && !typing) {
      setTab("preview");
      setReturnToPreview(false);
    }
  }, [returnToPreview, typing]);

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
          <label
            className="mr-2 flex cursor-pointer items-center gap-1.5 text-xs"
            title={
              prefsError
                ? "Couldn't load this project's setting. Reload the page to try again."
                : "On: agents type code live, the code tab follows them, and each file gets its own commit. " +
                  "Off: files appear when written, with one commit per build and per fix round. " +
                  (chat.running ? "Applies from the next build." : "")
            }
          >
            <input
              type="checkbox"
              checked={humanImitation ?? false}
              disabled={humanImitation === null}
              onChange={(e) => toggleHumanImitation(e.target.checked)}
              className="accent-indigo-500 disabled:opacity-40"
            />
            <Keyboard className="h-4 w-4" /> Human imitation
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
