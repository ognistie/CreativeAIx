import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { TypedExperiment, mutationDraft } from "./TypedExperiment";

describe("candidata RSI explícita", () => {
  it("gera contratos sem orçamento ou permissões mutáveis", () => {
    const value = JSON.parse(mutationDraft("FILE", "file-v1", "context"));
    expect(value).toMatchObject({ schema_version: 1, category: "context", baseline: "file-v1", max_sources: 2 });
    expect(value).not.toHaveProperty("budget");
    expect(value).not.toHaveProperty("permissions");
  });
  it("explica criação sem publicação e não permite ação sem conjunto", () => {
    const html = renderToStaticMarkup(<TypedExperiment agent="FILE" baseline="file-v1" disabled={false} onCreated={() => undefined} />);
    expect(html).toContain("não gasta API");
    expect(html).toContain("Criar candidata sem executar avaliação");
    expect(html).toContain("disabled");
  });
});
