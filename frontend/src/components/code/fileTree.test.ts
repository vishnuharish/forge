import { describe, expect, it } from "vitest";
import { buildTree } from "./fileTree";

describe("buildTree", () => {
  it("nests files under their folders, folders first, each by name", () => {
    const tree = buildTree(["src/main.tsx", "index.html", "src/components/Nav.tsx", "src/App.tsx"]);
    expect(tree.map((n) => n.name)).toEqual(["src", "index.html"]);
    const src = tree[0].children ?? [];
    expect(src.map((n) => n.name)).toEqual(["components", "App.tsx", "main.tsx"]);
    expect(src[0].children?.[0]).toEqual({ name: "Nav.tsx", path: "src/components/Nav.tsx", children: undefined });
  });
});
