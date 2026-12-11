import { highlightCode } from "../lib/codeHighlight";
import { CopyButton } from "./CopyButton";

const COLORS = { plain: undefined, keyword: "var(--accent-ink)", string: "var(--ok-ink)", comment: "var(--text-tertiary)", number: "var(--warn-ink)", property: "var(--accent-ink)" };

export function FormattedCode({ code, language }: { code: string; language: string }) {
  return <div className="my-3 overflow-hidden rounded-r3 border border-hairline">
    <div className="flex items-center justify-between bg-chip px-3 py-1 font-sans text-xs text-fg-muted">
      <span>{language || "texto"}</span><CopyButton text={code} label="Copiar código" />
    </div>
    <pre style={{ margin: 0, border: 0, borderRadius: 0 }}><code>{highlightCode(code, language).map((token, i) =>
      <span key={i} data-token={token.kind} style={{ color: COLORS[token.kind] }}>{token.text}</span>)}</code></pre>
  </div>;
}
