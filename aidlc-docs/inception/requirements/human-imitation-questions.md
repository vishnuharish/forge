# Clarifying Questions: US-6.1 Human imitation toggle

Asked and answered 2026-12-15.

## Q1. [Product owner] With human imitation OFF, do the coder/fixer prompts keep the human code-style rules (`style.md`)?
A. Keep them: generated code stays human-readable either way
B. Drop them: shorter prompts, slightly faster on CPU
X. Other (please specify)

[Answer]: A

## Q2. [Developer] With human imitation OFF, how do agents change existing files?
A. Keep small SEARCH/REPLACE diffs (less model output), just not animated
B. Whole-file rewrites
X. Other (please specify)

[Answer]: A

## Q3. [Product owner] Where is the setting stored, and when does a change take effect?
A. Per project (toggle on the project page); a change during a build applies from the next run
B. Global default in Settings plus a per-project override; next run
C. Per project; a change mid-build applies from the next file
D. Global only; next run
X. Other (please specify)

[Answer]: A

## Q4. [Product owner] What happens to the existing "Watch agents code" checkbox?
A. Merge into one "Human imitation" toggle: on = code typed live and the Code tab follows the agents; off = neither
B. Keep both; the old checkbox is disabled while imitation is off
X. Other (please specify)

[Answer]: A
