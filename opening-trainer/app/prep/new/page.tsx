import { PrepLineEditor } from "@/components/PrepLineEditor";

export default function PrepNewPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <h1 className="text-2xl font-bold tracking-tight">New prep line</h1>
      <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
        Play the line on the board, add comments per move, then save.
      </p>
      <div className="mt-6">
        <PrepLineEditor />
      </div>
    </div>
  );
}
