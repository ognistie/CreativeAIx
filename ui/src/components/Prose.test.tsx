import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { Prose } from "./Prose";
import { MessageDraftActions } from "./MessageDraftActions";

const render = (markdown: string) => renderToStaticMarkup(<Prose markdown={markdown} onLink={() => {}} />);

describe("conteúdo da conversa", () => {
  it("renderiza código com realce e cópia, sem interpretar HTML do exemplo", () => {
    const html = render('```js\nconst value = 42;\n"<script>alert(1)</script>"\n```');
    expect(html).toContain('data-token="keyword"');
    expect(html).toContain("Copiar código");
    expect(html).toContain("&lt;script&gt;");
    expect(html).not.toContain("<script>");
  });
  it("renderiza fórmulas inline e em bloco como MathML nativo", () => {
    const inline = render(String.raw`Valor $x^2 + \frac{1}{2}$ e texto.`);
    expect(inline).toContain('<math xmlns="http://www.w3.org/1998/Math/MathML"');
    expect(inline).toContain("<mfrac>");
    expect(inline).toContain("<msup>");
    expect(render("$$\nx^2\n$$")).toContain('display="block"');
    expect(render(String.raw`Equação \(x^2\) no texto.`)).toContain("<msup>");
    expect(render(String.raw`\[\frac{1}{2}\]`)).toContain('display="block"');
    expect(render(String.raw`\[\frac{1}{2}\]`)).toContain("<mfrac>");
  });
  it("preserva moeda, código inline e fórmulas não suportadas como texto", () => {
    expect(render("Custa $5 ou $7.")).not.toContain("<math");
    expect(render("`$x$`")).not.toContain("<math");
    const unsupported = render(String.raw`$\input{arquivo}$`);
    expect(unsupported).toContain("Notação não suportada");
    expect(unsupported).toContain(String.raw`\input{arquivo}`);
  });
  it("editar e reutilizar apenas selecionam rascunhos e continuam bloqueados durante execução", () => {
    const onDraft = vi.fn();
    const element = MessageDraftActions({ text: "Apague a pasta", onDraft });
    element.props.children[0].props.onClick();
    element.props.children[1].props.onClick();
    expect(onDraft.mock.calls).toEqual([["Apague a pasta", "edit"], ["Apague a pasta", "repeat"]]);
    const disabled = renderToStaticMarkup(<MessageDraftActions text="Apague a pasta" disabled onDraft={onDraft} />);
    expect(disabled.match(/disabled=""/g)).toHaveLength(2);
    expect(disabled).toContain("Editar como novo pedido");
  });
});
