# Requirements (As-Built Baseline)

## Intent Analysis
- **Request**: Establish AI-DLC documentation for the existing Forge MVP.
- **Type**: Brownfield baseline (documents what exists, to anchor future feature cycles).
- **Scope**: Whole system (backend, frontend, generated-app template).
- **Status legend**: ✅ implemented · 🟡 partial · ⬜ not implemented

## Functional Requirements

### FR-1 Projects
| ID | Requirement | Status |
|---|---|---|
| FR-1.1 | Create a project from a prompt; name derived from the prompt | ✅ |
| FR-1.2 | Each project gets a workspace copied from the React+Vite template and its own git repo | ✅ |
| FR-1.3 | List, open and delete projects (delete stops preview, removes files, messages and spec) | ✅ |

### FR-2 Chat-driven building
| ID | Requirement | Status |
|---|---|---|
| FR-2.1 | Classify each message as new app, edit or question; skip classification on a fresh template | ✅ |
| FR-2.2 | New app: write a product spec (≤300 words: App, Features, Screens, Data, Visual style) | ✅ |
| FR-2.3 | Plan files as JSON with purpose and `depends_on`; only `src/*.ts/.tsx/.css`; `src/main.tsx` forbidden | ✅ |
| FR-2.4 | Write files in dependency order; independent files in parallel (1 local, up to 4 on Claude) | ✅ |
| FR-2.5 | Edit existing files with SEARCH/REPLACE diffs; fall back to whole-file rewrite if a diff fails | ✅ |
| FR-2.6 | Agents may request npm packages (validated names) and file deletions | ✅ |
| FR-2.7 | Type-check (`tsc --noEmit`) and build (`vite build`); parse errors to file/line/column | ✅ |
| FR-2.8 | Fix build errors in up to `MAX_FIX_ROUNDS` rounds; judge each round and undo rounds that make it worse | ✅ |
| FR-2.9 | Reply in chat summarising the work, or answer questions | ✅ |
| FR-2.10 | Stop a running build | ✅ |
| FR-2.11 | Only one run per project at a time | ✅ |
| FR-2.12 | Keep project memory: spec + last 12 change requests given to agents on edits | ✅ |

### FR-3 Transparency
| ID | Requirement | Status |
|---|---|---|
| FR-3.1 | Show a timeline of agent steps, files, build results and warnings | ✅ |
| FR-3.2 | Live typing of code in the editor (toggle "Watch agents code") | ✅ |
| FR-3.3 | One commit per file with human-style messages; view history in the UI | ✅ |
| FR-3.4 | Reloading the page re-attaches to a running build | ✅ |
| FR-3.5 | View the stored spec and change list | ✅ |

### FR-4 Preview and code
| ID | Requirement | Status |
|---|---|---|
| FR-4.1 | Run a Vite dev server per project on ports 5200–5299; show in iframe with desktop/mobile modes | ✅ |
| FR-4.2 | Stop idle previews after 15 minutes | ✅ |
| FR-4.3 | Browse and hand-edit project files (protected files refused) | ✅ |
| FR-4.4 | One-click rollback to a previous commit | ⬜ |

### FR-5 Models and settings
| ID | Requirement | Status |
|---|---|---|
| FR-5.1 | Providers: Ollama, OpenAI-compatible, Anthropic | ✅ |
| FR-5.2 | Model per agent (`router, planner, architect, coder, fixer, responder`), `.env` defaults, UI overrides | ✅ |
| FR-5.3 | List available models per provider and test a model | ✅ |

### FR-6 Generated app capabilities
| ID | Requirement | Status |
|---|---|---|
| FR-6.1 | Single-page React app, Tailwind styling, localStorage persistence | ✅ |
| FR-6.2 | Backend generation (API/DB/auth) for generated apps | ⬜ planned; option not chosen |

### FR-7 Cross-file consistency (cycle `import-contracts`, see `import-contracts-requirements.md`)
| ID | Requirement | Status |
|---|---|---|
| FR-7.1 | Reviewer fixes import errors automatically (TS1361, TS2304/2552, TS2614/2613, TS2307) before the LLM fixer | ✅ |
| FR-7.2 | Coder gets an exports manifest of the files written so far | ✅ |
| FR-7.3 | Fixer gets the manifest and missing-module notes | ✅ |
| FR-7.4 | Coder prompt: `import type` only for types and interfaces | ✅ |

### FR-8 Human imitation toggle (US-6.1, see `user-stories-6-7-requirements.md`)
| ID | Requirement | Status |
|---|---|---|
| FR-8.1 | Per-project `human_imitation` setting (default on), `GET/PUT /api/projects/{id}/preferences` | ✅ |
| FR-8.2 | A run reads the setting at start and keeps it; mode sent in `run_started` / `run_state` | ✅ |
| FR-8.3 | Off: no live typing (`file_start` only as a timeline row) | ✅ |
| FR-8.4 | Off: one commit per build and per fix round | ✅ |
| FR-8.5 | Off keeps the style rules, diffs, build check and fix loop | ✅ |
| FR-8.6 | "Human imitation" toggle replaces "Watch agents code"; the UI follows the run's mode | ✅ |

## Non-Functional Requirements
| ID | Category | Requirement | Status |
|---|---|---|---|
| NFR-1 | Model tolerance | Work with small local models: plain-text formats, lenient parsing (fences, missing tags, trailing commas) | ✅ |
| NFR-2 | Security | Workspace path sandboxing; no `..`/absolute paths; protected files; npm name validation | ✅ |
| NFR-3 | Security | Generated apps run unsandboxed on the host | 🟡 documented limitation |
| NFR-4 | Resource use | Configurable Ollama context (`OLLAMA_NUM_CTX`); serial coding on local models | ✅ |
| NFR-5 | Reliability | Build timeout (120 s); undo harmful fix rounds; clear error when model server unreachable | ✅ |
| NFR-6 | Observability | Rotating logs tagged with project id; optional full LLM I/O log | ✅ |
| NFR-7 | Portability | SQLite default, Postgres optional | ✅ |
| NFR-8 | Deployment | Local single-user only, single backend process | ✅ by design |
| NFR-9 | Quality | Backend unit/graph tests with fake LLMs | ✅ (frontend ⬜) |
| NFR-10 | Safety | Automatic import fixes never guess; each pass is committed and shown in the timeline | ✅ |
| NFR-11 | Performance | Manifest adds at most ~300 prompt tokens per coder or fixer call | ✅ |
