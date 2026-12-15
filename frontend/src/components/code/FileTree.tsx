import { ChevronDown, ChevronRight, FileCode2, Folder } from "lucide-react";
import { useMemo, useState } from "react";
import { buildTree, type TreeNode } from "./fileTree";

interface Props {
  files: string[];
  selected: string | null;
  onSelect: (path: string) => void;
}

export default function FileTree({ files, selected, onSelect }: Props) {
  const tree = useMemo(() => buildTree(files), [files]);
  return (
    <>
      {tree.map((n) => (
        <TreeItem key={n.path} node={n} depth={0} selected={selected} onSelect={onSelect} />
      ))}
    </>
  );
}

function TreeItem({ node, depth, selected, onSelect }: Omit<Props, "files"> & { node: TreeNode; depth: number }) {
  const [open, setOpen] = useState(depth === 0 && node.name === "src");
  const indent = 8 + depth * 12;
  if (node.children) {
    return (
      <div>
        <button
          type="button"
          style={{ paddingLeft: indent }}
          onClick={() => setOpen(!open)}
          className="flex w-full items-center gap-1 py-0.5 pr-2 text-zinc-300 hover:bg-zinc-900"
        >
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          <Folder className="h-3.5 w-3.5 text-zinc-500" />
          {node.name}
        </button>
        {open &&
          node.children.map((c) => (
            <TreeItem key={c.path} node={c} depth={depth + 1} selected={selected} onSelect={onSelect} />
          ))}
      </div>
    );
  }
  return (
    <button
      type="button"
      style={{ paddingLeft: indent + 18 }} // line up with the folder names, past their arrow
      onClick={() => onSelect(node.path)}
      className={`flex w-full items-center gap-1.5 truncate py-0.5 pr-2 text-left ${
        selected === node.path ? "bg-indigo-500/20 text-indigo-200" : "text-zinc-400 hover:bg-zinc-900"
      }`}
    >
      <FileCode2 className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
      <span className="truncate">{node.name}</span>
    </button>
  );
}
