/** Build collapsible opening trees from insights API `opening_tree` rows. */

export type OpeningStatRow = {
  games: number;
  record?: { win: number; draw: number; loss: number };
  score_pct?: number | null;
  win_pct?: number | null;
  avg_accuracy?: number | null;
  variation?: string;
  opening?: string;
  depth?: number;
  display_label?: string | null;
  variation_label?: string | null;
  is_main_line?: boolean;
  is_other_line?: boolean;
  is_other_variation?: boolean;
};

export type OpeningTreeNode = {
  id: string;
  label: string;
  shortLabel: string;
  depth: number;
  stats: OpeningStatRow | null;
  children: OpeningTreeNode[];
};

const ROOT_SUFFIXES = [" Defense", " Game", " Opening", " Gambit"];
const COMMENT_MARKERS = [
  " isn't ",
  " don't ",
  " won't ",
  " trading ",
  " winning a tempo",
  " met with",
];

function isPlausibleOpeningName(name: string): boolean {
  const text = name.trim().replace(/^=+|=+$/g, "").trim();
  if (!text || text.length < 2) return false;
  if (text.length > 120) return false;
  const lower = text.toLowerCase();
  if (COMMENT_MARKERS.some((m) => lower.includes(m))) return false;
  if ((text.match(/\./g) ?? []).length >= 2 && !text.includes(":") && !text.includes(",")) {
    return false;
  }
  return true;
}

/** Match backend `normalize_opening_name`. */
export function normalizeOpeningName(name: string): string {
  let text = name.trim();
  if (!text) return "";
  while (text.startsWith("=")) text = text.slice(1).trim();
  while (text.endsWith("=")) text = text.slice(0, -1).trim();
  if (!isPlausibleOpeningName(text)) return "";

  if (!text.includes(":") && text.includes(",")) {
    const comma = text.indexOf(",");
    const head = text.slice(0, comma).trim();
    const tail = text.slice(comma + 1).trim();
    if (head && tail) text = `${head}: ${tail}`;
  }

  if (!text.includes(":") && text.includes(" - ")) {
    const dash = text.indexOf(" - ");
    const head = text.slice(0, dash).trim();
    const tail = text.slice(dash + 3).trim();
    if (head && tail) text = `${head}: ${tail}`;
  }

  return text;
}

function pathWithoutRedundantShort(path: string[]): string[] {
  if (path.length >= 2) {
    const short = openingRootShort(path[1]);
    if (short === path[0]) return path.slice(1);
  }
  return path;
}

function openingRootShort(label: string): string | null {
  const text = label.trim();
  if (!text) return null;
  for (const suffix of ROOT_SUFFIXES) {
    if (text.endsWith(suffix)) {
      const short = text.slice(0, -suffix.length).trim();
      return short && short !== text ? short : null;
    }
  }
  return null;
}

/** Match backend `parse_opening_hierarchy`. */
export function parseOpeningHierarchy(name: string): string[] {
  const text = normalizeOpeningName(name);
  if (!text) return [];

  if (!text.includes(":")) {
    const path = [text];
    const short = openingRootShort(text);
    if (short && !path.includes(short)) path.unshift(short);
    return path;
  }

  const [rootPart, rest] = text.split(":", 2);
  const root = rootPart.trim();
  const parts = rest
    .split(",")
    .map((p) => p.trim())
    .filter(Boolean);

  const path: string[] = [];
  const short = openingRootShort(root);
  if (short) path.push(short);
  path.push(root);

  for (let i = 0; i < parts.length; i++) {
    if (i === 0) path.push(`${root}: ${parts[i]}`);
    else path.push(`${path[path.length - 1]}, ${parts[i]}`);
  }

  const seen = new Set<string>();
  return path.filter((label) => {
    if (!label || seen.has(label)) return false;
    seen.add(label);
    return true;
  });
}

function shortLabelForChild(parentLabel: string, fullLabel: string): string {
  if (fullLabel.startsWith(`${parentLabel}: `)) {
    return fullLabel.slice(parentLabel.length + 2);
  }
  if (fullLabel.startsWith(`${parentLabel}, `)) {
    return fullLabel.slice(parentLabel.length + 2);
  }
  if (parentLabel.includes(": ")) {
    const tail = fullLabel.split(", ").pop();
    return tail ?? fullLabel;
  }
  return fullLabel.replace(/^[^:]+:\s*/, "");
}

function sortNodes(nodes: OpeningTreeNode[]): OpeningTreeNode[] {
  nodes.sort((a, b) => {
    const ga = a.stats?.games ?? 0;
    const gb = b.stats?.games ?? 0;
    if (gb !== ga) return gb - ga;
    return a.label.localeCompare(b.label);
  });
  for (const n of nodes) sortNodes(n.children);
  return nodes;
}

function statsMatch(
  a: OpeningStatRow | null,
  b: OpeningStatRow | null,
): boolean {
  if (!a || !b) return false;
  return (
    a.games === b.games &&
    a.record?.win === b.record?.win &&
    a.record?.draw === b.record?.draw &&
    a.record?.loss === b.record?.loss
  );
}

function isRedundantChildLabel(parentLabel: string, childLabel: string): boolean {
  return (
    childLabel.startsWith(`${parentLabel} `) ||
    childLabel.startsWith(`${parentLabel}:`) ||
    openingRootShort(childLabel) === parentLabel
  );
}

function combineShortLabels(parent: OpeningTreeNode, child: OpeningTreeNode): string {
  if (isRedundantChildLabel(parent.label, child.label)) {
    const tail = shortLabelForChild(parent.label, child.label);
    return tail && tail !== parent.shortLabel ? tail : child.shortLabel;
  }
  const tail = child.shortLabel.trim();
  if (!tail || tail === parent.shortLabel) return parent.shortLabel;
  return `${parent.shortLabel} · ${tail}`;
}

/** Collapse single-child chains into one row — but keep top-level families expandable. */
function flattenSingleChildChains(node: OpeningTreeNode): void {
  if (node.depth > 0) {
    while (node.children.length === 1) {
      const child = node.children[0];
      const redundant =
        isRedundantChildLabel(node.label, child.label) && statsMatch(node.stats, child.stats);

      if (redundant) {
        node.shortLabel = child.shortLabel;
      } else {
        node.shortLabel = combineShortLabels(node, child);
      }

      node.label = child.label;
      if (child.stats) node.stats = child.stats;
      node.children = child.children;
    }
  }

  for (const child of node.children) flattenSingleChildChains(child);
}

function addSpecialLineRow(
  root: OpeningTreeNode,
  variation: OpeningStatRow,
  suffix: string,
  defaultLabel: string,
): void {
  const label =
    variation.variation_label?.trim() ||
    variation.display_label?.trim() ||
    defaultLabel;
  let child = root.children.find((c) => c.id === `${root.id}::${suffix}`);
  if (!child) {
    child = {
      id: `${root.id}::${suffix}`,
      label: root.label,
      shortLabel: label,
      depth: 1,
      stats: null,
      children: [],
    };
    root.children.push(child);
  }
  child.stats = { ...variation, games: variation.games };
}

function mergeVariation(root: OpeningTreeNode, variation: OpeningStatRow): void {
  if (variation.is_main_line) {
    addSpecialLineRow(root, variation, "main-line", "Main line");
    return;
  }
  if (variation.is_other_variation) {
    addSpecialLineRow(root, variation, "other-variations", "Other variations");
    return;
  }
  if (variation.is_other_line) {
    addSpecialLineRow(root, variation, "other-lines", "Other variations");
    return;
  }

  const raw = variation.variation?.trim() ?? "";
  const full = normalizeOpeningName(raw) || raw;
  if (!full) return;

  const path = pathWithoutRedundantShort(parseOpeningHierarchy(full));
  if (path.length === 0) {
    addSpecialLineRow(root, variation, `leaf::${full}`, shortLabelForChild(root.label, full));
    return;
  }

  let current = root;
  let depth = 0;
  let attached = false;

  for (let i = 0; i < path.length; i++) {
    const segment = path[i];
    if (i === 0 && segment === root.label) continue;

    let child = current.children.find((c) => c.label === segment);
    if (!child) {
      child = {
        id: `${root.id}::${segment}`,
        label: segment,
        shortLabel:
          variation.variation_label?.trim() ||
          shortLabelForChild(current.label, segment),
        depth: depth + 1,
        stats: null,
        children: [],
      };
      current.children.push(child);
    }
    depth += 1;
    current = child;

    if (i === path.length - 1) {
      current.stats = { ...variation, games: variation.games };
      attached = true;
    }
  }

  if (!attached && current !== root) {
    current.stats = { ...variation, games: variation.games };
  }
}

export function buildOpeningForest(
  rows: Array<{
    opening: string;
    games?: number;
    record?: { win: number; draw: number; loss: number };
    score_pct?: number | null;
    avg_accuracy?: number | null;
    variations?: OpeningStatRow[];
  }>,
): OpeningTreeNode[] {
  const forest: OpeningTreeNode[] = [];

  for (const row of rows) {
    const rootLabel = normalizeOpeningName(row.opening?.trim() ?? "");
    if (!rootLabel) continue;

    const root: OpeningTreeNode = {
      id: rootLabel,
      label: rootLabel,
      shortLabel: rootLabel,
      depth: 0,
      stats: {
        opening: rootLabel,
        games: row.games ?? 0,
        record: row.record,
        score_pct: row.score_pct,
        avg_accuracy: row.avg_accuracy,
      },
      children: [],
    };

    for (const v of row.variations ?? []) {
      mergeVariation(root, v);
    }

    flattenSingleChildChains(root);
    forest.push(root);
  }

  return sortNodes(forest);
}

export function formatRecord(rec?: { win: number; draw: number; loss: number }): string {
  if (!rec) return "—";
  return `${rec.win}-${rec.draw}-${rec.loss}`;
}
