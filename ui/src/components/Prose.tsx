import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { slug } from "../lib/slug";
import { remarkLocalFormatting } from "../lib/proseMarkdown";
import { FormattedCode } from "./FormattedCode";
import { MathEquation } from "./MathEquation";

// Leitura longa (artigos da Biblioteca). Tipografia em .prose (styles/index.css). Titulos ## ganham id
// para o indice lateral; links abrem fora pelo host (o app nunca navega a pagina para outro site).

const text = (children: React.ReactNode): string =>
  Array.isArray(children) ? children.map(text).join("") : typeof children === "string" || typeof children === "number" ? String(children) : "";

export function Prose({ markdown, onLink, className }: { markdown: string; onLink: (href: string) => void; className?: string }) {
  return (
    <div className={className ? `prose select-text ${className}` : "prose select-text"}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkLocalFormatting]}
        components={{
          pre: ({ children }) => <>{children}</>,
          code: ({ className, children }) => {
            const value = String(children).replace(/\n$/, "");
            const language = /language-([^\s]+)/.exec(className ?? "")?.[1] ?? "text";
            if (language.startsWith("caix-math-")) return <MathEquation formula={value} display={language.endsWith("display")} />;
            return className?.includes("caix-code") ? <FormattedCode code={value} language={language} /> : <code>{children}</code>;
          },
          h2: ({ children }) => <h2 id={slug(text(children))}>{children}</h2>,
          a: ({ href, children }) => (
            <a
              href={href}
              onClick={(e) => {
                e.preventDefault();
                if (href) onLink(href);
              }}
            >
              {children}
            </a>
          ),
          table: ({ children }) => (
            <div className="prose-table">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}
