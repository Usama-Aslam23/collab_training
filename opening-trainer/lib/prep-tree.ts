import { Chess } from "chess.js";

export type PrepTreeEdge = {
  san: string;
  comment: string;
  arrows: { from: string; to: string; color: string }[];
  /** FEN after this move from the parent position. */
  fen?: string | null;
  children: PrepTreeEdge[];
};

export type PrepTreeRoot = {
  comment: string;
  arrows: { from: string; to: string; color: string }[];
  /** FEN at the root before any booked move. */
  fen?: string | null;
  children: PrepTreeEdge[];
};

export function emptyRoot(): PrepTreeRoot {
  return { comment: "", arrows: [], children: [] };
}

export function fenAtPath(startingFen: string | null, pathSan: string[]): string {
  const g = startingFen ? new Chess(startingFen) : new Chess();
  for (const san of pathSan) {
    g.move(san);
  }
  return g.fen();
}

export function findChild(node: PrepTreeRoot | PrepTreeEdge, san: string): PrepTreeEdge | undefined {
  return node.children.find((c) => c.san === san);
}

export function nodeAfterPath(root: PrepTreeRoot, pathSan: string[]): PrepTreeRoot | PrepTreeEdge | null {
  let node: PrepTreeRoot | PrepTreeEdge = root;
  for (const san of pathSan) {
    const edge = findChild(node, san);
    if (!edge) return null;
    node = edge;
  }
  return node;
}

export function addMoveToTree(
  root: PrepTreeRoot,
  pathSan: string[],
  san: string,
): PrepTreeRoot {
  const next = structuredClone(root);
  let node: PrepTreeRoot | PrepTreeEdge = next;
  for (const p of pathSan) {
    let edge = findChild(node, p);
    if (!edge) {
      edge = { san: p, comment: "", arrows: [], children: [] };
      node.children.push(edge);
    }
    node = edge;
  }
  if (!findChild(node, san)) {
    node.children.push({ san, comment: "", arrows: [], children: [] });
  }
  return next;
}

export function deleteBranchAtPath(root: PrepTreeRoot, pathSan: string[]): PrepTreeRoot {
  if (!pathSan.length) return root;
  const next = structuredClone(root);
  const parentPath = pathSan.slice(0, -1);
  const lastSan = pathSan[pathSan.length - 1];
  const parent = parentPath.length ? nodeAfterPath(next, parentPath) : next;
  if (!parent) return next;
  parent.children = parent.children.filter((c) => c.san !== lastSan);
  return next;
}

export function updateEdgeComment(
  root: PrepTreeRoot,
  pathSan: string[],
  comment: string,
): PrepTreeRoot {
  const next = structuredClone(root);
  const node = nodeAfterPath(next, pathSan);
  if (node && "san" in node) {
    node.comment = comment;
  }
  return next;
}

export type TreePathLabel = { path: string[]; label: string };

export function listVariationPaths(root: PrepTreeRoot, prefix: string[] = []): TreePathLabel[] {
  const out: TreePathLabel[] = [];
  const node = prefix.length ? nodeAfterPath(root, prefix) : root;
  if (!node) return out;
  for (const child of node.children) {
    const path = [...prefix, child.san];
    out.push({ path, label: path.join(" ") });
    out.push(...listVariationPaths(root, path));
  }
  return out;
}

/** Complete lines from root to leaf (training units). */
export function listLeafPaths(root: PrepTreeRoot): TreePathLabel[] {
  const out: TreePathLabel[] = [];
  const walk = (prefix: string[]) => {
    const node = prefix.length ? nodeAfterPath(root, prefix) : root;
    if (!node) return;
    const kids = node.children.filter((c) => c.san);
    if (kids.length === 0) {
      if (prefix.length) out.push({ path: prefix, label: prefix.join(" ") });
      return;
    }
    for (const c of kids) walk([...prefix, c.san]);
  };
  walk([]);
  return out;
}

/**
 * Tree-order training: DFS leaves; each unit resumes at the LCP with the previous leaf.
 */
export function listTrainingUnitsDfs(root: PrepTreeRoot): { start_path: string[]; path: string[] }[] {
  const leaves = listLeafPaths(root).map((l) => l.path);
  if (!leaves.length) return [];
  const units: { start_path: string[]; path: string[] }[] = [{ start_path: [], path: leaves[0] }];
  for (let i = 1; i < leaves.length; i++) {
    units.push({ start_path: commonPrefix(leaves[i - 1], leaves[i]), path: leaves[i] });
  }
  return units;
}

export function trainingUnitLabel(startPath: string[], targetPath: string[]): string {
  if (!startPath.length) return targetPath.join(" ");
  const suffix = targetPath.slice(startPath.length);
  const fork = startPath.join(" ");
  return suffix.length ? `${fork} → ${suffix.join(" ")}` : targetPath.join(" ");
}

export function commonPrefix(a: string[], b: string[]): string[] {
  const out: string[] = [];
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    if (a[i] !== b[i]) break;
    out.push(a[i]);
  }
  return out;
}

export function pathsEqual(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((m, i) => m === b[i]);
}

/** URL-safe encoding for ?target= */
export function encodePath(path: string[]): string {
  return path.map((m) => encodeURIComponent(m)).join(",");
}

export function decodePath(raw: string | null | undefined): string[] | null {
  if (!raw?.trim()) return null;
  return raw.split(",").map((m) => decodeURIComponent(m.trim())).filter(Boolean);
}

/** Moves booked in the tree at the current path (not main-line fallback). */
export function acceptableMovesAtPath(root: PrepTreeRoot, pathSan: string[]): string[] {
  const node = pathSan.length ? nodeAfterPath(root, pathSan) : root;
  if (!node) return [];
  return node.children.map((c) => c.san).filter(Boolean);
}

export function countBranches(root: PrepTreeRoot): number {
  let n = 0;
  const walk = (node: PrepTreeRoot | PrepTreeEdge) => {
    for (const c of node.children) {
      if (c.san) n += 1;
      walk(c);
    }
  };
  walk(root);
  return n;
}
