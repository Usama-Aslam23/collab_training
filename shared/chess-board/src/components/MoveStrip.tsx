"use client";

export type MoveStripItem = {
  ply: number;
  label: string;
  tag?: string | null;
};

export type MoveStripProps = {
  items: MoveStripItem[];
  selectedPly: number;
  onSelect: (ply: number) => void;
  maxVisible?: number;
  className?: string;
};

export function MoveStrip({
  items,
  selectedPly,
  onSelect,
  maxVisible = 8,
  className = "",
}: MoveStripProps) {
  if (!items.length) return null;

  const stripClass = className ? `chess-move-strip ${className}` : "chess-move-strip";

  return (
    <div className={stripClass} role="list" aria-label="Jump to move">
      {items.slice(0, maxVisible).map((item) => {
        const active = selectedPly === item.ply;
        return (
          <button
            key={item.ply}
            type="button"
            role="listitem"
            className={`chess-move-strip__chip${active ? " chess-move-strip__chip--active" : ""}`}
            onClick={() => onSelect(item.ply)}
            title={item.tag ? `${item.label} (${item.tag})` : item.label}
          >
            {item.label}
            {item.tag ? <span className="chess-move-strip__tag">{item.tag}</span> : null}
          </button>
        );
      })}
    </div>
  );
}
