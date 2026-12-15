# Frontend (React 19, Vite, TypeScript 7, Tailwind 4, zustand)

## How a run reaches the screen

- `lib/useChat.ts` loads a project's messages over REST and keeps a WebSocket open to `/ws/projects/<id>/chat`, reconnecting when it drops. It only connects and passes events on. What each event does is in `lib/chatEvents.ts`, as pure functions:
  - `chatAfterEvent` returns the new chat state;
  - `applyToWorkspace` drives the shared zustand store in `lib/store.ts` (`useWorkspace`).
- `useWorkspace` connects components that don't share props. It holds:
  - `liveFile`: the file an agent is typing. `LiveEditor` animates it with `useTypewriter`, then calls `endLive`.
  - `fileVersion`: bumped on each write, so the file tree and the open file reload.
  - `previewVersion`, which reloads the preview iframe, and `selectedFile`.
- On `done`, the hook reloads the messages first and calls `runFinished` after, so the reply never shows twice.
- `pages/Project.tsx` is keyed by project id (`ProjectView`), so switching projects starts from a fresh state. Its logic is in hooks:
  - `useHumanImitation`: the saved toggle; only the latest save's answer counts.
  - `useFollowAgents`: moves to the Code tab while agents type, and back to the preview once the typing replay has finished. Choosing a tab by hand cancels that pending return.
  - `useInitialPrompt`: the first prompt, passed in from Home.
- During a build, `CodeView` gets `locked` and its editor is read-only. Save (`code/useOpenFile.ts`) asks before overwriting a file that changed on disk since it was loaded.

## Conventions

- Biome is the linter and formatter (`biome.json`: recommended rules plus the React domain, width 120, double quotes). There's no ESLint, because typescript-eslint doesn't support TypeScript 7. Run `npm run fix` to format and sort imports.
- The starter template every generated app begins from (`../backend/templates/react-vite`) is checked with `npm run check:template`. Its config is `../backend/templates/biome.json`, kept outside the template so generated apps don't get a copy.
- knip (`npm run unused`) fails on any unused file, export or dependency. Export only what another module imports.
- Vitest runs without a DOM, so only pure logic is unit-tested (`*.test.ts` next to the code: chat events, store, typewriter steps, timeline steps, file tree). Put logic worth testing in plain functions, not inside components.
- The dev server proxies `/api` and `/ws` to `FORGE_BACKEND`, which defaults to `http://localhost:8000` (`vite.config.ts`).
