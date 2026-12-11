import { createElement } from "react";
import { parseMath, type MathNode } from "../lib/mathNotation";

function render(node: MathNode, key = 0): React.ReactNode {
  return createElement(node.tag, { key }, node.text ?? node.children?.map((child, i) => render(child, i)));
}

export function MathEquation({ formula, display = false }: { formula: string; display?: boolean }) {
  const parsed = parseMath(formula);
  if (!parsed) return <code title="Notação não suportada pelo leitor local; fórmula preservada como texto.">{display ? "$$" : "$"}{formula}{display ? "$$" : "$"}</code>;
  return createElement("math", {
    xmlns: "http://www.w3.org/1998/Math/MathML", display: display ? "block" : "inline", "aria-label": formula,
    style: display ? { display: "block", overflowX: "auto", padding: "0.75em 0" } : undefined,
  }, render(parsed));
}
