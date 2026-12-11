/** Realce lexical local: tokens viram nós React, nunca HTML executável. */
export interface CodeToken { text: string; kind: "plain" | "keyword" | "string" | "comment" | "number" | "property" }

const ALIASES: Record<string, string> = { js: "javascript", jsx: "javascript", ts: "typescript", tsx: "typescript", py: "python", sh: "shell", bash: "shell", ps1: "powershell", yml: "yaml" };
const LANGUAGES = new Set(["javascript", "typescript", "python", "json", "shell", "powershell", "css", "sql", "yaml"]);
const WORDS = new Set(("async await break case catch class const continue debugger default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while with yield interface type enum implements private public protected readonly as def elif except False None True and or not is lambda pass raise self print yield global nonlocal assert del finally match select insert update delete where order by group having join left right inner outer on into values create table alter drop distinct limit union set begin end null true false").split(/\s+/));

export function highlightCode(source: string, language: string): CodeToken[] {
  const lang = ALIASES[language.toLowerCase()] ?? language.toLowerCase();
  if (!LANGUAGES.has(lang) || source.length > 100_000) return [{ text: source, kind: "plain" }];
  const hashComments = ["python", "shell", "powershell", "yaml"].includes(lang);
  const comments = hashComments ? "#[^\\n]*" : lang === "json" ? "(?!)" : lang === "sql" ? "--[^\\n]*|/\\*[\\s\\S]*?\\*/" : "/\\*[\\s\\S]*?\\*/|//[^\\n]*";
  const pattern = new RegExp(`${comments}|"(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*'|\x60(?:\\\\.|[^\x60\\\\])*\x60|\\b(?:0x[\\da-fA-F]+|\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?)\\b|\\b[A-Za-z_$][\\w$]*\\b`, "g");
  const tokens: CodeToken[] = [];
  const push = (text: string, kind: CodeToken["kind"]) => {
    if (!text) return;
    const last = tokens.at(-1);
    if (last?.kind === kind) last.text += text;
    else tokens.push({ text, kind });
  };
  let position = 0, scanned = 0;
  for (const match of source.matchAll(pattern)) {
    if (++scanned > 10_000) break;
    push(source.slice(position, match.index), "plain");
    const token = match[0];
    const kind: CodeToken["kind"] = (/^(?:#|\/\/|\/\*|--)/.test(token) ? "comment"
      : /^["'`]/.test(token) ? (lang === "json" && /^\s*:/.test(source.slice(match.index + token.length)) ? "property" : "string")
        : /^\d/.test(token) ? "number" : WORDS.has(token) || (lang === "sql" && WORDS.has(token.toLowerCase())) ? "keyword" : "plain");
    push(token, kind);
    position = match.index + token.length;
  }
  push(source.slice(position), "plain");
  return tokens;
}
