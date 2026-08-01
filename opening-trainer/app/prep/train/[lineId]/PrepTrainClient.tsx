"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { PrepBoardTrainer } from "@/components/PrepBoardTrainer";
import { decodePath } from "@/lib/prep-tree";

function Inner({ lineId }: { lineId: string }) {
  const searchParams = useSearchParams();
  const trainAll = searchParams.get("all") === "1";
  const vRaw = searchParams.get("v");
  const variationIndex =
    vRaw !== null && vRaw !== "" && Number.isFinite(Number.parseInt(vRaw, 10))
      ? Number.parseInt(vRaw, 10)
      : null;
  const singleTarget = trainAll ? null : decodePath(searchParams.get("target"));

  return (
    <PrepBoardTrainer
      lineId={lineId}
      trainAll={trainAll}
      variationIndex={variationIndex}
      targetPath={singleTarget}
    />
  );
}

export function PrepTrainClient({ lineId }: { lineId: string }) {
  return (
    <Suspense fallback={<div className="px-4 py-10 text-sm">Loading trainer…</div>}>
      <Inner lineId={lineId} />
    </Suspense>
  );
}
