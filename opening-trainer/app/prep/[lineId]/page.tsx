import { PrepLineEditor } from "@/components/PrepLineEditor";

type PageProps = {
  params: Promise<{ lineId: string }>;
};

export default async function PrepLinePage({ params }: PageProps) {
  const { lineId } = await params;
  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <PrepLineEditor lineId={lineId} />
    </div>
  );
}
