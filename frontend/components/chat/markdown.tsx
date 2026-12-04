// Turns the assistant's Markdown (**bold**, lists, | tables |) into real HTML.
//
// react-markdown reads the text and builds React elements from it.
// remark-gfm adds "GitHub-flavoured" extras that plain Markdown lacks,
// most importantly tables and ~~strikethrough~~.
//
// Safety: react-markdown ignores raw HTML inside the text, so an answer
// can never inject <script> tags or other markup into the page.

import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

// By default every tag comes out unstyled (Tailwind removes browser styles).
// This map says "draw an <h3> like this, a <table> like that", using our theme.
const components: Components = {
  p: ({ children }) => <p className="my-2 first:mt-0 last:mb-0">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,

  h1: ({ children }) => <h3 className="mt-4 mb-2 text-lg font-semibold first:mt-0">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-4 mb-2 text-base font-semibold first:mt-0">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-3 mb-1.5 font-semibold first:mt-0">{children}</h4>,
  h4: ({ children }) => <h4 className="mt-3 mb-1.5 font-semibold first:mt-0">{children}</h4>,

  ul: ({ children }) => <ul className="my-2 list-disc space-y-1 pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal space-y-1 pl-5">{children}</ol>,
  li: ({ children }) => <li className="pl-1">{children}</li>,

  // Links open in a new tab; rel="noopener noreferrer" stops that tab
  // from controlling this one.
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="font-medium underline underline-offset-4 hover:opacity-80"
    >
      {children}
    </a>
  ),

  // Wide tables scroll sideways inside the bubble instead of overflowing it.
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto rounded-lg border bg-background">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-muted/60">{children}</thead>,
  tr: ({ children }) => <tr className="border-b last:border-b-0">{children}</tr>,
  th: ({ children }) => (
    <th className="px-3 py-2 text-left font-semibold whitespace-nowrap">{children}</th>
  ),
  td: ({ children }) => <td className="px-3 py-2 align-top">{children}</td>,

  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-2 pl-3 text-muted-foreground">{children}</blockquote>
  ),
  hr: () => <hr className="my-3 border-border" />,

  // `code` is used for both `inline code` and fenced blocks; the <pre> around
  // a block gives it the box, so inline code just gets a light background.
  code: ({ children }) => (
    <code className="rounded bg-background px-1 py-0.5 font-mono text-[0.9em]">{children}</code>
  ),
  pre: ({ children }) => (
    <pre className="my-2 overflow-x-auto rounded-lg bg-background p-3 text-sm [&>code]:bg-transparent [&>code]:p-0">
      {children}
    </pre>
  ),
};

export function Markdown({ children }: { children: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {children}
    </ReactMarkdown>
  );
}
