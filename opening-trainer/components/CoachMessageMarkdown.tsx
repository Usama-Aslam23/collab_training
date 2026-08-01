"use client";

import type { Components } from "react-markdown";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const components: Components = {
  h1: ({ children }) => (
    <h3 className="mb-2 mt-3 text-base font-bold first:mt-0">{children}</h3>
  ),
  h2: ({ children }) => (
    <h4 className="mb-2 mt-3 text-sm font-bold first:mt-0">{children}</h4>
  ),
  h3: ({ children }) => (
    <h5 className="mb-1.5 mt-2 text-sm font-semibold first:mt-0">{children}</h5>
  ),
  p: ({ children }) => <p className="mb-2 last:mb-0 leading-relaxed">{children}</p>,
  ul: ({ children }) => (
    <ul className="mb-2 list-disc space-y-1 pl-5 last:mb-0">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="mb-2 list-decimal space-y-1 pl-5 last:mb-0">{children}</ol>
  ),
  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="font-medium underline underline-offset-2"
      style={{ color: "var(--accent)" }}
    >
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote
      className="my-2 border-l-2 py-0.5 pl-3 text-[0.8125rem] italic"
      style={{
        borderColor: "var(--accent)",
        color: "var(--text-muted)",
      }}
    >
      {children}
    </blockquote>
  ),
  hr: () => (
    <hr className="my-3 border-0 border-t" style={{ borderColor: "var(--border)" }} />
  ),
  code: ({ className, children }) => {
    const inline = !className;
    if (inline) {
      return <code className="coach-inline-code">{children}</code>;
    }
    return <code className={`coach-code-block ${className ?? ""}`}>{children}</code>;
  },
  pre: ({ children }) => <pre className="coach-pre">{children}</pre>,
  table: ({ children }) => (
    <div className="coach-table-wrap">
      <table className="coach-table">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead>{children}</thead>,
  tbody: ({ children }) => <tbody>{children}</tbody>,
  tr: ({ children }) => <tr>{children}</tr>,
  th: ({ children }) => <th>{children}</th>,
  td: ({ children }) => <td>{children}</td>,
};

type Props = {
  content: string;
};

export function CoachMessageMarkdown({ content }: Props) {
  return (
    <div className="coach-markdown text-sm">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
