import { describe, expect, it } from "vitest";
import { parseMath } from "./mathNotation";

describe("notação matemática local", () => {
  it("estrutura frações, raízes, somas, índices e expoentes", () => {
    const tree = parseMath(String.raw`x = \frac{-b \pm \sqrt{b^2-4ac}}{2a} + \sum_{i=1}^{n} i`);
    expect(tree).not.toBeNull();
    const encoded = JSON.stringify(tree);
    for (const tag of ["mfrac", "msqrt", "msup", "msubsup"]) expect(encoded).toContain(tag);
    expect(encoded).toContain("∑");
  });
  it.each([String.raw`\input{segredo}`, String.raw`\href{javascript:alert(1)}{x}`, String.raw`\begin{matrix}x\end{matrix}`, "x^", "{x", "x}", "x__2", ""])('recusa sintaxe não suportada: %s', (source) => {
    expect(parseMath(source)).toBeNull();
  });
  it("limita tamanho, profundidade e quantidade de nós", () => {
    expect(parseMath("x".repeat(2001))).toBeNull();
    expect(parseMath("{".repeat(30) + "x" + "}".repeat(30))).toBeNull();
    expect(parseMath("x+".repeat(300))).toBeNull();
  });
});
