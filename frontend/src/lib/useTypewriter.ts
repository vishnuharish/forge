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

const ANCHOR_WINDOW = 400;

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
  const sL = shown.split("\n");
  const tL = target.split("\n");
  let i = 0;
  while (i < sL.length && i < tL.length && sL[i] === tL[i]) i++;

  // Find the nearest pair of equal lines after the divergence: the end of this hunk.
  let k = sL.length;
  let l = tL.length;
  search: for (let d = 1; d <= ANCHOR_WINDOW; d++) {
    for (let a = 0; a <= d; a++) {
      const ks = i + a;
      const lt = i + d - a;
      if (ks >= sL.length || lt >= tL.length) continue;
      if (sL[ks] === tL[lt] && sL[ks].trim() !== "") {
        k = ks;
        l = lt;
        break search;
      }
    }
  }
  const start = lineOffset(sL, i, shown.length);
  const sEnd = lineOffset(sL, k, shown.length);
  const tEnd = lineOffset(tL, l, target.length);
  const r = charStep(shown.slice(start, sEnd), target.slice(start, tEnd), speed);
  return { text: shown.slice(0, start) + r.text + shown.slice(sEnd), caret: start + r.caret };
}

/** Character-level step inside one hunk: backspace the differing middle, then type the new one. */
function charStep(shown: string, target: string, speed: number): { text: string; caret: number } {
  const p = commonPrefix(shown, target);
  const s = commonSuffix(shown, target, p);
  const oldMid = shown.length - s - p;
  const newMid = target.length - s - p;
  if (oldMid > 0) {
    // Backspace: delete a little faster than typing, like a held key.
    const del = Math.min(oldMid, speed * 2);
    const keep = p + oldMid - del;
    return { text: shown.slice(0, keep) + shown.slice(shown.length - s), caret: keep };
  }
  const add = Math.min(newMid, speed);
  const caret = p + add;
  return { text: target.slice(0, caret) + target.slice(target.length - s), caret };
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
