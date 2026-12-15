export interface TreeNode {
  name: string;
  path: string;
  children?: TreeNode[]; // set for folders only
}

/** Turn "src/a/b.ts"-style paths into a folder tree: folders first, then files, each by name. */
export function buildTree(paths: string[]): TreeNode[] {
  const top: TreeNode[] = [];
  for (const p of paths) {
    const parts = p.split("/");
    let siblings = top;
    for (const [i, part] of parts.entries()) {
      const isFile = i === parts.length - 1;
      let child = siblings.find((c) => c.name === part);
      if (!child) {
        child = { name: part, path: parts.slice(0, i + 1).join("/"), children: isFile ? undefined : [] };
        siblings.push(child);
      }
      siblings = child.children ?? [];
    }
  }
  return sortTree(top);
}

function sortTree(nodes: TreeNode[]): TreeNode[] {
  nodes.sort((a, b) => (!!b.children === !!a.children ? a.name.localeCompare(b.name) : b.children ? 1 : -1));
  for (const n of nodes) if (n.children) sortTree(n.children);
  return nodes;
}
