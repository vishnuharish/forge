# Business Overview

## Business Context
Forge turns a chat description of an app into a working React web app. A team of AI agents plans the product, writes the code, type-checks and builds it, repairs its own build errors, and shows the result in a live preview. Follow-up messages edit the app with small diffs; every change is committed to git.

It is designed to run **locally on the user's machine**, with local models (Ollama, any OpenAI-compatible server) or Anthropic Claude, and a different model per agent.

## Business Transactions
| Transaction | Description |
|---|---|
| Create project | User enters a prompt on Home; a project and a workspace (copied from the React+Vite template, git-initialised) are created |
| Build new app | Router → Planner (spec) → Architect (file plan) → Coder → Reviewer ⇄ Fixer → Responder |
| Edit app | Router → Architect → Coder (SEARCH/REPLACE diffs) → Reviewer ⇄ Fixer → Responder |
| Ask a question | Router → Responder (no files changed) |
| Preview app | Install deps, start a Vite dev server on a port in 5200–5299, show it in an iframe |
| Inspect code / history / spec | Browse files (Monaco), edit a file by hand, view git commits, view the stored product spec and change list |
| Configure models | Choose `provider:model` per agent, set local server URLs, list and test models |
| Stop a run | Cancel the running build from the chat |

## Business Dictionary
| Term | Meaning |
|---|---|
| Project | One generated app: DB row + `backend/workspace/<id>/` folder with its own git repo |
| Run | One user message processed by the agent graph |
| Spec | Planner's Markdown product spec, stored in `ProjectSpec` and fed to later edits |
| Change | A later edit request recorded against the spec (last 12 given to agents) |
| Fix round | One Fixer pass followed by a Reviewer check (max `MAX_FIX_ROUNDS`, default 3) |
| Live typing | Streaming model output into the editor so users watch code being written |
| Model spec | `provider:model`, e.g. `ollama:qwen2.5-coder:14b` |

## Component-Level Business Descriptions
- **Agents** (`backend/app/agents/`): the "team" that builds the app.
- **LLM layer** (`backend/app/llm/`): talks to model servers and tolerates sloppy output from small models.
- **Runtime** (`backend/app/runtime/`): sandboxed file storage, build checks, previews and git history.
- **API** (`backend/app/api/`): REST for projects/files/settings, WebSocket for chat runs.
- **Web UI** (`frontend/`): Home, Project (chat | preview / code / spec), Settings.
