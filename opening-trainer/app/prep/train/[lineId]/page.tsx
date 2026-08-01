import { PrepTrainClient } from "./PrepTrainClient";

type PageProps = {
  params: Promise<{ lineId: string }>;
};

export default async function PrepTrainPage({ params }: PageProps) {
  const { lineId } = await params;
  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <PrepTrainClient lineId={lineId} />
    </div>
  );
}
