"use client";

export type PromotionPiece = "q" | "r" | "b" | "n";

const OPTIONS: { piece: PromotionPiece; label: string; symbol: string }[] = [
  { piece: "q", label: "Queen", symbol: "♕" },
  { piece: "r", label: "Rook", symbol: "♖" },
  { piece: "b", label: "Bishop", symbol: "♗" },
  { piece: "n", label: "Knight", symbol: "♘" },
];

export type PromotionPickerProps = {
  onPick: (piece: PromotionPiece) => void;
  onCancel: () => void;
  /** `overlay` = full-screen dim; `inline` = compact strip on the board */
  variant?: "overlay" | "inline";
  className?: string;
};

export function PromotionPicker({
  onPick,
  onCancel,
  variant = "overlay",
  className = "",
}: PromotionPickerProps) {
  const buttons = (
    <div className="chess-promotion-picker__grid" role="group" aria-label="Promotion piece">
      {OPTIONS.map(({ piece, label, symbol }) => (
        <button
          key={piece}
          type="button"
          className="chess-promotion-picker__btn"
          onClick={() => onPick(piece)}
          title={label}
          aria-label={label}
        >
          <span className="chess-promotion-picker__symbol">{symbol}</span>
        </button>
      ))}
      <button type="button" className="chess-promotion-picker__cancel" onClick={onCancel}>
        Cancel
      </button>
    </div>
  );

  if (variant === "inline") {
    return (
      <div
        className={`chess-promotion-picker chess-promotion-picker--inline ${className}`.trim()}
        role="dialog"
        aria-modal
        aria-label="Choose promotion"
      >
        <p className="chess-promotion-picker__title">Promote</p>
        {buttons}
      </div>
    );
  }

  return (
    <div
      className={`chess-promotion-picker chess-promotion-picker--overlay ${className}`.trim()}
      role="dialog"
      aria-modal
      aria-label="Choose promotion"
      onClick={onCancel}
    >
      <div className="chess-promotion-picker__card" onClick={(e) => e.stopPropagation()}>
        <p className="chess-promotion-picker__title">Promote pawn</p>
        {buttons}
      </div>
    </div>
  );
}
