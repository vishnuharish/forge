# Requirements Questions: `import-contracts`

Cycle: fix cross-file mismatches between files written by the Coder and Fixer agents.
Asked and answered 2026-12-14.

## Q1. [Product owner] Which parts of the mismatch fix should this cycle cover?
A. All three: automatic import fixes in the reviewer, an exports list for the coder and fixer, and notes about missing modules
B. Automatic fixes only
C. Prevention only (exports list and prompt changes)
X. Other (please specify)

[Answer]: A

## Q2. [Product owner] What should happen with model tool calling (coder/fixer calling read_file, tsc, …)?
A. Put it in the backlog, as an option for when the fixer runs on Claude
B. Include an optional tool-using fixer for Anthropic models in this cycle
C. Drop it
X. Other (please specify)

[Answer]: A

## Q3. [Developer] Files import a module that doesn't exist (e.g. `@/utils`) and no existing file has those exports. What should happen?
A. The LLM fixer creates it, guided by a note listing the module, the names it must export, and the files that import it
B. Plan the missing file automatically and have the coder write it before the build check
X. Other (please specify)

[Answer]: A

## Q4. [Product owner] How many AI-DLC stages should this cycle run?
A. Standard: requirements → workflow plan → construction tasks → code + tests → build and test (skip user stories and application design)
B. Full: also user stories and application design
C. Minimal: requirements and one code plan
X. Other (please specify)

[Answer]: A

## Follow-up
The user asked for the construction to be split into small tasks done one at a time, with a stop after each one.
