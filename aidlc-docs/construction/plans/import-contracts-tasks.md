# Construction Tasks: `import-contracts`

For each task: change the code, add tests, run `cd backend && uv run pytest`, tick it here, add an `audit.md` entry, then stop for the user's go-ahead.

- [x] **T1 Prompt fixes (U1, FR-7.4, part of FR-7.2)**: `backend/app/agents/prompts/coder.md`: use `import type` only for types and interfaces; import only planned or listed project files, otherwise define the helper locally.
- [x] **T2 Export analysis (U3)**: new `backend/app/runtime/imports.py`: `module_exports`, `resolve_module`, `exports_manifest`. Tests in `backend/tests/test_imports.py`.
- [x] **T3 Manifest for the coder (U1, FR-7.2, NFR-11)**: `coder.py` `write_one` adds the exports of the files written so far to the prompt. Graph test with a recording fake coder.
- [x] **T4 Autofix framework + TS1361 (U3 + U1, FR-7.1, FR-7.1a, NFR-10)**: `imports.autofix`; public `add_imports` in `llm/parsing.py`; `reviewer_node` runs autofix, emits events, commits "Fix imports", re-checks (at most 2 passes). Unit test + graph test (the fixer is not called).
- [x] **T5 Missing names, TS2304/TS2552 (U3, FR-7.1b)**: React APIs; a name exported by exactly one project file; ambiguous names left alone.
- [x] **T6 Default/named imports, TS2614/TS2613 (U3, FR-7.1c)**. (Planned as TS1192; real `tsc` reports TS2613 when a named export matches.)
- [x] **T7 Missing local modules, TS2307 (U3 + U1, FR-7.1d, FR-7.3)**: spec rewrite; manifest and missing-module note in the fixer prompt; one line in `prompts/fixer.md`.
- [x] **T8 Build and test + close the cycle**: full test run, build-and-test instructions, requirement statuses, state, audit.
