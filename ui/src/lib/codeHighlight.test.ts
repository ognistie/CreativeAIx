import { describe, expect, it } from "vitest";
import { highlightCode } from "./codeHighlight";

describe("realce local", () => {
  it.each(["js", "ts", "py", "json", "sql", "bash", "ps1", "css", "yaml", "desconhecida"])("preserva todos os bytes de %s", (language) => {
    const source = 'const x = 42; // comentário\n<script>alert("x")</script>\n';
    expect(highlightCode(source, language).map((token) => token.text).join("")).toBe(source);
  });
  it("distingue linguagem, comentário, literal e número", () => {
    const tokens = highlightCode('const text = "seguro"; // comentário\nreturn 42', "js");
    expect(tokens).toContainEqual({ kind: "keyword", text: "const" });
    expect(tokens).toContainEqual({ kind: "string", text: '"seguro"' });
    expect(tokens).toContainEqual({ kind: "number", text: "42" });
    expect(tokens).toContainEqual({ kind: "comment", text: "// comentário" });
    expect(highlightCode('x // 2', "python").some((token) => token.kind === "comment")).toBe(false);
  });
  it("recusa realce de entradas grandes e linguagens desconhecidas sem cortar conteúdo", () => {
    for (const [source, lang] of [["x".repeat(100_001), "js"], ["texto", "outra"]]) {
      expect(highlightCode(source!, lang!)).toEqual([{ text: source, kind: "plain" }]);
    }
  });
});
