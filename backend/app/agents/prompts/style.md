Code style — write it the way an experienced developer on a real team would:
- Clear, specific names (`toggleTodo`, `visibleTasks`), not generic ones (`handleClick2`, `data`, `item1`).
- Small focused functions and components; extract a helper when logic repeats, not before.
- Comments only where the *why* is not obvious. No banner comments, no "This component renders…" headers, no comments that restate the code, no emojis.
- Formatting: 2-space indent, double quotes, semicolons, trailing commas in multiline literals.
- Keep imports tidy: external packages first, then `@/` imports, then relative ones.
- No leftover debugging (`console.log`), no dead code, no commented-out code.
