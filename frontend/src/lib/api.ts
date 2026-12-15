export interface Project {
  id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
}

export type AgentEvent =
  // human_imitation: the mode the run started with; it keeps it until it ends.
  // run_id: tags the run's lines in backend/logs/forge.log; opens the stored timeline too.
  | { type: "run_started"; run_id?: string; human_imitation?: boolean }
  | { type: "agent_start"; agent: string; label: string }
  | { type: "agent_end"; agent: string; detail: string; files?: { path: string; purpose: string }[]; content?: string }
  | { type: "progress"; agent: string; chars: number; path?: string }
  | { type: "token"; agent: string; text: string }
  // live: false when human imitation is off: a timeline row only, no typing in the editor
  | { type: "file_start"; agent: string; path: string; base?: string; live?: boolean }
  | { type: "file_stream"; agent: string; path: string; content: string }
  | { type: "file_written"; agent: string; path: string; lines: number; content?: string }
  | { type: "file_deleted"; path: string }
  | { type: "build"; status: "ok" | "errors"; errors?: BuildError[] }
  | { type: "status"; agent: string; message: string }
  | { type: "warning"; message: string }
  | { type: "error"; message: string }
  | {
      type: "run_state";
      running: boolean;
      events: AgentEvent[];
      partial_reply: string;
      human_imitation?: boolean;
      run_id?: string;
    }
  | { type: "done"; status: "ok" | "error" | "cancelled"; message: Message; run_id?: string };

export interface BuildError {
  file: string;
  line: number;
  message: string;
}

export interface ProjectPreferences {
  human_imitation: boolean;
}

export interface Message {
  id: number;
  project_id: string;
  role: "user" | "assistant";
  content: string;
  events: AgentEvent[];
  created_at: string;
}

interface SpecChange {
  request: string;
  files: string[];
  at: string;
}

/** What the agents know about a project: the Planner's spec and the edits asked for since. */
export interface ProjectSpecData {
  spec: string;
  changes: SpecChange[];
  updated_at: string;
}

export interface PreviewStatus {
  status: "stopped" | "installing" | "starting" | "running" | "error";
  url: string | null;
  port: number | null;
  error: string;
}

export interface Commit {
  hash: string;
  author: string;
  date: string;
  message: string;
  files: string[];
}

export interface SettingsData {
  agents: string[];
  values: Record<string, string>;
}

export interface ModelsData {
  ollama: string[];
  openai_compatible: string[];
  anthropic: string[];
  errors: Record<string, string>;
}

/** A JSON request to the backend; a failed one throws with FastAPI's `detail` as the message. */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not json */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown) => JSON.stringify(body);

export const api = {
  listProjects: () => request<Project[]>("/api/projects"),
  createProject: (prompt: string) => request<Project>("/api/projects", { method: "POST", body: json({ prompt }) }),
  getProject: (id: string) => request<{ project: Project; messages: Message[] }>(`/api/projects/${id}`),
  deleteProject: (id: string) => request(`/api/projects/${id}`, { method: "DELETE" }),

  listFiles: (id: string) => request<{ files: string[] }>(`/api/projects/${id}/files`),
  readFile: (id: string, path: string) =>
    request<{ path: string; content: string }>(`/api/projects/${id}/file?path=${encodeURIComponent(path)}`),
  writeFile: (id: string, path: string, content: string) =>
    request(`/api/projects/${id}/file`, { method: "PUT", body: json({ path, content }) }),

  history: (id: string) => request<{ commits: Commit[] }>(`/api/projects/${id}/history`),
  getSpec: (id: string) => request<ProjectSpecData>(`/api/projects/${id}/spec`),
  getPreferences: (id: string) => request<ProjectPreferences>(`/api/projects/${id}/preferences`),
  savePreferences: (id: string, prefs: ProjectPreferences) =>
    request<ProjectPreferences>(`/api/projects/${id}/preferences`, { method: "PUT", body: json(prefs) }),

  previewStatus: (id: string) => request<PreviewStatus>(`/api/projects/${id}/preview`),
  previewStart: (id: string) => request<PreviewStatus>(`/api/projects/${id}/preview/start`, { method: "POST" }),

  getSettings: () => request<SettingsData>("/api/settings"),
  saveSettings: (values: Record<string, string>) =>
    request<SettingsData>("/api/settings", { method: "PUT", body: json({ values }) }),
  listModels: () => request<ModelsData>("/api/models"),
  testModel: (model: string) =>
    request<{ ok: boolean; reply?: string; error?: string }>("/api/models/test", {
      method: "POST",
      body: json({ model }),
    }),
};
