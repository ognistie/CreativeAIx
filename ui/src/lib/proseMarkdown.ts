/** Transforma só texto Markdown em matemática; código e HTML permanecem dados. */
interface MarkdownNode {
  type: string; value?: string; lang?: string; children?: MarkdownNode[];
  data?: { hProperties: Record<string, string> };
  position?: { start: { offset?: number }; end: { offset?: number } };
}

export function remarkLocalFormatting() {
  return (tree: unknown, file: unknown) => {
    const source = String((file as { value?: unknown })?.value ?? "");
    const rawOf = (node: MarkdownNode) => node.position?.start.offset !== undefined && node.position.end.offset !== undefined
      ? source.slice(node.position.start.offset, node.position.end.offset) : "";
    const inlineMath = (formula: string): MarkdownNode => ({ type: "inlineCode", value: formula,
      data: { hProperties: { className: "language-caix-math-inline" } } });
    function walk(parent: MarkdownNode) {
      if (parent.type === "code") {
        parent.data = { hProperties: { className: `caix-code language-${parent.lang ?? "text"}` } };
        return;
      }
      if (!parent.children || parent.type === "inlineCode") return;
      if (parent.type === "paragraph") {
        const block = /^\$\$\s*([\s\S]+?)\s*\$\$$/.exec(parent.children.length === 1 ? parent.children[0]?.value ?? "" : "")
          ?? /^\\\[\s*([\s\S]+?)\s*\\\]$/.exec(rawOf(parent));
        if (block) {
          parent.type = "code"; parent.lang = "caix-math-display"; parent.value = block[1];
          delete parent.children;
          parent.data = { hProperties: { className: "caix-code language-caix-math-display" } };
          return;
        }
      }
      const children: MarkdownNode[] = [];
      for (const child of parent.children) {
        if (child.type !== "text") { walk(child); children.push(child); continue; }
        const value = child.value ?? "";
        const fragments: Array<{ value: string; formula?: boolean }> = [];
        let consumed = 0;
        for (const match of rawOf(child).matchAll(/\\\(([^\n]+?)\\\)/g)) {
          // O parser Markdown remove os escapes dos delimitadores. Localiza a versão textual,
          // mas mantém a fórmula original para não perder comandos matemáticos escapados.
          const cooked = "(" + match[1]!.replace(/\\([\\`*{}\[\]()#+\-.!_>])/g, "$1") + ")";
          const start = value.indexOf(cooked, consumed);
          if (start < 0) continue;
          if (start > consumed) fragments.push({ value: value.slice(consumed, start) });
          fragments.push({ value: match[1]!, formula: true });
          consumed = start + cooked.length;
        }
        if (consumed < value.length) fragments.push({ value: value.slice(consumed) });
        for (const fragment of fragments) {
          if (fragment.formula) { children.push(inlineMath(fragment.value)); continue; }
          const value = fragment.value;
          const math = /(?<![\\$])\$(?![$\s])([^\n$]+?)(?<!\s)\$(?![\d$])/g;
          let position = 0;
          for (const match of value.matchAll(math)) {
            if (match.index > position) children.push({ type: "text", value: value.slice(position, match.index) });
            children.push(inlineMath(match[1]!));
            position = match.index + match[0].length;
          }
          if (position < value.length) children.push({ type: "text", value: value.slice(position) });
        }
      }
      parent.children = children;
    }
    walk(tree as MarkdownNode);
  };
}
