import { LineReadPlayer } from "@/components/LineReadPlayer";
import { OpeningBoardTrainer } from "@/components/OpeningBoardTrainer";
import type { StudyMode } from "@/lib/api";

type PageProps = {
  params: Promise<{ lineId: string }>;
  searchParams: Promise<{ mode?: string; from?: string; depth?: string }>;
};

function parseMode(raw?: string): StudyMode {
  if (raw === "review") return "review";
  if (raw === "read") return "read";
  if (raw === "practice") return "practice";
  return "learn";
}

export default async function TrainPage({ params, searchParams }: PageProps) {
  const { lineId } = await params;
  const sp = await searchParams;
  const mode = parseMode(sp.mode);
  const startAtIndex =
    sp.from !== undefined && sp.from !== "" ? Number.parseInt(sp.from, 10) : undefined;
  const maxPlies =
    sp.depth !== undefined && sp.depth !== "" ? Number.parseInt(sp.depth, 10) : undefined;

  if (mode === "read") {
    return (
      <div className="mx-auto max-w-6xl px-4 py-8">
        <LineReadPlayer
          lineId={lineId}
          maxPlies={Number.isFinite(maxPlies) ? maxPlies : undefined}
          startAtIndex={Number.isFinite(startAtIndex) ? startAtIndex : undefined}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <OpeningBoardTrainer
        lineId={lineId}
        mode={mode}
        startAtIndex={Number.isFinite(startAtIndex) ? startAtIndex : undefined}
        maxPlies={Number.isFinite(maxPlies) ? maxPlies : undefined}
      />
    </div>
  );
}
