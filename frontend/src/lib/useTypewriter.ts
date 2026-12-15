import { useEffect, useRef, useState } from "react";

function commonPrefix(a: string, b: string): number {
  const n = Math.min(a.length, b.length);
  let i = 0;
  while (i < n && a.charCodeAt(i) === b.charCodeAt(i)) i++;
  return i;
}

function commonSuffix(a: string, b: string, prefix: number): number {
  const n = Math.min(a.length, b.length) - prefix;
  let i = 0;
  while (i < n && a.charCodeAt(a.length - 1 - i) === b.charCodeAt(b.length - 1 - i)) i++;
  return i;
}

// How many lines ahead to look for the end of a changed hunk.
const ANCHOR_WINDOW = 400;

/** Character offset of line `index` (clamped to the text's length). */
function lineOffset(lines: string[], index: number, total: number): number {
  let off = 0;
  for (let i = 0; i < index && i < lines.length; i++) off += lines[i].length + 1;
  return Math.min(off, total);
}

/**
 * One animation step from `shown` towards `target`, the way a person edits a file:
 * go to the FIRST changed hunk (line-based), backspace the old text there, type the new text,
 * then move on to the next hunk. Text outside the hunk stays in place.
 * Returns the next text and the caret offset.
 */
export function typeStep(shown: string, target: string, speed: number): { text: string; caret: number } {
  if (shown === target) return { text: shown, caret: shown.length };
  const shownLines = shown.split("\n");
  const targetLines = target.split("\n");
  let first = 0; // the first line that differs
  while (first < shownLines.length && first < targetLines.length && shownLines[first] === targetLines[first]) first++;

  // Find the nearest pair of equal lines after the divergence: the end of this hunk.
  let shownEnd = shownLines.length;
  let targetEnd = targetLines.length;
  search: for (let distance = 1; distance <= ANCHOR_WINDOW; distance++) {
    for (let a = 0; a <= distance; a++) {
      const s = first + a;
      const t = first + distance - a;
      if (s >= shownLines.length || t >= targetLines.length) continue;
      if (shownLines[s] === targetLines[t] && shownLines[s].trim() !== "") {
        shownEnd = s;
        targetEnd = t;
        break search;
      }
    }
  }
  const start = lineOffset(shownLines, first, shown.length);
  const shownHunkEnd = lineOffset(shownLines, shownEnd, shown.length);
  const targetHunkEnd = lineOffset(targetLines, targetEnd, target.length);
  const step = charStep(shown.slice(start, shownHunkEnd), target.slice(start, targetHunkEnd), speed);
  return { text: shown.slice(0, start) + step.text + shown.slice(shownHunkEnd), caret: start + step.caret };
}

/** Character-level step inside one hunk: backspace the differing middle, then type the new one. */
function charStep(shown: string, target: string, speed: number): { text: string; caret: number } {
  const prefix = commonPrefix(shown, target);
  const suffix = commonSuffix(shown, target, prefix);
  const oldMiddle = shown.length - suffix - prefix;
  const newMiddle = target.length - suffix - prefix;
  if (oldMiddle > 0) {
    // Backspace: delete a little faster than typing, like a held key.
    const deleted = Math.min(oldMiddle, speed * 2);
    const keep = prefix + oldMiddle - deleted;
    return { text: shown.slice(0, keep) + shown.slice(shown.length - suffix), caret: keep };
  }
  const caret = prefix + Math.min(newMiddle, speed);
  return { text: target.slice(0, caret) + target.slice(target.length - suffix), caret };
}

/**
 * Animates text towards `target`. Typing speed adapts to the backlog so the editor never falls
 * far behind the model. `resetKey` changes snap to `initial` (e.g. a new file was opened).
 */
export function useTypewriter(target: string, initial: string, resetKey: string) {
  const [state, setState] = useState({ text: initial, caret: 0 });
  const targetRef = useRef(target);
  targetRef.current = target;

  // biome-ignore lint/correctness/useExhaustiveDependencies: restart only for a new file (resetKey), not when `initial` changes under it
  useEffect(() => {
    setState({ text: initial, caret: 0 });
  }, [resetKey]);

  useEffect(() => {
    let raf = 0;
    let last = 0;
    const tick = (t: number) => {
      raf = requestAnimationFrame(tick);
      if (t - last < 33) return; // ~30 fps is plenty and keeps Monaco cheap
      last = t;
      setState((cur) => {
        const goal = targetRef.current;
        if (cur.text === goal) return cur;
        const backlog = Math.abs(goal.length - cur.text.length) + 1;
        const speed = Math.max(4, Math.ceil(backlog / 25));
        return typeStep(cur.text, goal, speed);
      });
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  return { ...state, caughtUp: state.text === target };
}
