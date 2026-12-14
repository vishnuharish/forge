# Technology Stack

## Languages
- Python ≥ 3.11 (backend)
- TypeScript (frontend and generated apps)

## Backend
| Library | Version | Use |
|---|---|---|
| FastAPI | ≥0.115 | REST + WebSocket |
| uvicorn[standard] | ≥0.30 | ASGI server |
| SQLModel | ≥0.0.22 | ORM (SQLite default, Postgres via psycopg 3) |
| pydantic-settings | ≥2.4 | `.env` configuration |
| LangGraph | ≥0.2 | Agent state graph |
| langchain-core / -ollama / -openai / -anthropic | ≥0.2–0.3 | Model clients |
| httpx | ≥0.27 | Model listing |
| pytest, pytest-asyncio | ≥8, ≥0.24 | Tests |

## Frontend
React 19, React Router 7, Vite 8, TypeScript 7, Tailwind CSS 4 (+ typography), Zustand 5, Monaco (`@monaco-editor/react`), `react-markdown`, `react-resizable-panels`, `lucide-react`.

## Generated Apps
React 19, React Router 7, Tailwind 4, lucide-react, Vite 8, TypeScript 7. Browser-only (localStorage for persistence). Extra npm packages can be added by agents via `<dependency/>`.

## Infrastructure / Tools
- `uv` (Python deps), Node 20+ / npm / npx, git.
- Model servers: Ollama, LM Studio / vLLM / llama.cpp (OpenAI-compatible), Anthropic API.
- Current dev setup: WSL2, CPU-only Ollama with ≤7B models.
