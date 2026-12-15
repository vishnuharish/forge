import { describe, expect, it } from "vitest";
import { typeStep } from "./useTypewriter";

/** Every frame from `shown` to `target`, as the editor would draw them. */
function frames(shown: string, target: string, speed = 3): string[] {
  const out = [shown];
  for (let i = 0; i < 10_000 && out[out.length - 1] !== target; i++)
    out.push(typeStep(out[out.length - 1], target, speed).text);
  return out;
}

describe("typeStep", () => {
  it("does nothing once the text matches", () => {
    expect(typeStep("done", "done", 5)).toEqual({ text: "done", caret: 4 });
  });

  it("types a new file from the start, a few characters a frame", () => {
    const steps = frames("", "const a = 1;", 4);
    expect(steps.slice(1, 3)).toEqual(["cons", "const a "]);
    expect(steps[steps.length - 1]).toBe("const a = 1;");
  });

  it("backspaces the old text before typing the new text", () => {
    const steps = frames("let total = 15;", "let total = 2000;", 1);
    expect(steps).toContain("let total = ;");
    expect(steps[steps.length - 1]).toBe("let total = 2000;");
  });

  it("leaves the lines around a change alone", () => {
    const before = "import a\n\nold line\n\nexport b";
    const after = "import a\n\nnew line here\n\nexport b";
    for (const text of frames(before, after)) {
      expect(text.startsWith("import a\n\n")).toBe(true);
      expect(text.endsWith("\n\nexport b")).toBe(true);
    }
  });

  it("edits changes in order from the top of the file", () => {
    const before = "a1\nkeep\nb1";
    const after = "a2\nkeep\nb2";
    const steps = frames(before, after, 1);
    const firstDone = steps.findIndex((t) => t.startsWith("a2\n"));
    const secondStarted = steps.findIndex((t) => !t.endsWith("b1"));
    expect(firstDone).toBeGreaterThan(0);
    expect(secondStarted).toBeGreaterThan(firstDone);
  });

  it("puts the caret where the text changes", () => {
    const { text, caret } = typeStep("ab\ncd", "ab\nxyz", 1);
    expect(text.slice(0, caret)).toBe("ab\n");
  });
});
