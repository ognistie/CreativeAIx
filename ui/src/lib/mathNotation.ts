/** Subconjunto explícito de notação matemática para MathML nativo; não executa TeX. */
export interface MathNode { tag: "mrow" | "mi" | "mn" | "mo" | "mtext" | "mfrac" | "msqrt" | "msup" | "msub" | "msubsup"; text?: string; children?: MathNode[] }
const SYMBOLS: Record<string, string> = {
  alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", theta: "θ", lambda: "λ", mu: "μ", sigma: "σ", phi: "φ", omega: "ω", pi: "π",
  Gamma: "Γ", Delta: "Δ", Sigma: "Σ", Omega: "Ω", sum: "∑", prod: "∏", int: "∫", infty: "∞", times: "×", cdot: "·", div: "÷", pm: "±", mp: "∓",
  le: "≤", leq: "≤", ge: "≥", geq: "≥", ne: "≠", neq: "≠", approx: "≈", equiv: "≡", to: "→", rightarrow: "→", leftarrow: "←", in: "∈", notin: "∉", partial: "∂", nabla: "∇", ldots: "…", cdots: "⋯",
};

export function parseMath(source: string): MathNode | null {
  if (!source.trim() || source.length > 2_000) return null;
  let pos = 0, count = 0;
  const node = (tag: MathNode["tag"], children?: MathNode[], text?: string): MathNode => {
    if (++count > 512) throw new Error("limite");
    return { tag, ...(children ? { children } : {}), ...(text !== undefined ? { text } : {}) };
  };
  const space = () => { while (/\s/.test(source[pos] ?? "") && pos < source.length) pos++; };
  function group(depth: number): MathNode {
    space();
    if (source[pos] !== "{") return atom(depth + 1);
    pos++;
    const result = sequence(depth + 1, true);
    if (source[pos++] !== "}") throw new Error("grupo");
    return result;
  }
  function atom(depth: number): MathNode {
    if (depth > 24) throw new Error("profundidade");
    space();
    const ch = source[pos++];
    if (!ch || ch === "}" || ch === "^" || ch === "_") throw new Error("átomo");
    if (ch === "{") { pos--; return group(depth + 1); }
    if (ch === "\\") {
      const command = /^[A-Za-z]+/.exec(source.slice(pos))?.[0];
      if (!command) {
        const literal = source[pos++];
        if (!literal || !"{}%_$,;! ".includes(literal)) throw new Error("comando");
        return node("mo", undefined, ",;! ".includes(literal) ? " " : literal);
      }
      pos += command.length;
      if (command === "frac") return node("mfrac", [group(depth + 1), group(depth + 1)]);
      if (command === "sqrt") return node("msqrt", [group(depth + 1)]);
      if (["text", "mathrm", "operatorname"].includes(command)) {
        space();
        if (source[pos++] !== "{") throw new Error("texto");
        const end = source.indexOf("}", pos);
        if (end < 0 || /[{}\\]/.test(source.slice(pos, end))) throw new Error("texto");
        const text = source.slice(pos, end);
        pos = end + 1;
        return node(command === "text" ? "mtext" : "mi", undefined, text);
      }
      if (["left", "right"].includes(command)) {
        space();
        const delimiter = source[pos++];
        if (!delimiter || !"()[]|.".includes(delimiter)) throw new Error("delimitador");
        return node("mo", undefined, delimiter === "." ? "" : delimiter);
      }
      if (["quad", "qquad"].includes(command)) return node("mtext", undefined, " ");
      const symbol = SYMBOLS[command];
      if (!symbol) throw new Error("comando não suportado");
      return node(/^[Α-ω]$/.test(symbol) ? "mi" : "mo", undefined, symbol);
    }
    if (/\d/.test(ch)) {
      const rest = /^[\d.,]*/.exec(source.slice(pos))?.[0] ?? "";
      pos += rest.length;
      return node("mn", undefined, ch + rest);
    }
    return node(/[\p{L}]/u.test(ch) ? "mi" : "mo", undefined, ch);
  }
  function sequence(depth: number, grouped = false): MathNode {
    if (depth > 24) throw new Error("profundidade");
    const children: MathNode[] = [];
    space();
    while (pos < source.length && !(grouped && source[pos] === "}")) {
      let base = atom(depth + 1), sub: MathNode | undefined, sup: MathNode | undefined;
      space();
      while (source[pos] === "_" || source[pos] === "^") {
        const marker = source[pos++];
        const value = group(depth + 1);
        if (marker === "_") { if (sub) throw new Error("índice repetido"); sub = value; }
        else { if (sup) throw new Error("expoente repetido"); sup = value; }
        space();
      }
      if (sub && sup) base = node("msubsup", [base, sub, sup]);
      else if (sub) base = node("msub", [base, sub]);
      else if (sup) base = node("msup", [base, sup]);
      children.push(base);
      space();
    }
    return node("mrow", children);
  }
  try { return sequence(0); } catch { return null; }
}
