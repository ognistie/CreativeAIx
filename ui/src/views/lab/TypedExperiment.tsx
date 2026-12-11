import { useEffect, useState } from "react";
import { Button, GlassPanel } from "../../components/ui";
import { core } from "../../lib/host";

export function mutationDraft(agent: string, baseline: string, category: string) {
  const fields: Record<string, object> = {
    skill: { name: "conferir-fontes", guidance: "Confira as fontes e os parâmetros do pedido antes de planejar." },
    procedure: { name: "conferir-resultado", guidance: "Confira o resultado observado antes de declarar sucesso." },
    context: { strategy: "focused", max_sources: 2, max_bytes: 1500 },
    planning: { strategy: "dependencies_first" },
    routing: { intent: "read_file", preferred_agent: "FILE" },
    recovery: { action: agent === "WEB" ? "browser_read" : "read_file", strategy: "reobserve_before_retry" },
    workflow: { workflow_id: "", contract: "read-file-v1" },
  };
  return JSON.stringify({ schema_version: 1, agent, baseline, category,
    hypothesis: "Descreva a melhoria esperada com base nas falhas observadas.", ...fields[category] }, null, 2);
}

export function TypedExperiment({ agent, baseline, dataset, disabled, onCreated }: {
  agent: string; baseline: string; dataset?: { name: string; hash: string }; disabled: boolean; onCreated: () => void;
}) {
  const [category, setCategory] = useState("context");
  const [draft, setDraft] = useState(() => mutationDraft(agent, baseline, "context"));
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  useEffect(() => { setDraft(mutationDraft(agent, baseline, category)); setNotice(""); setError(""); }, [agent, baseline, category]);
  const categories = [["context", "Recuperação de contexto"], ["skill", "Skill"], ["procedure", "Procedimento"],
    ["planning", "Planejamento"], ...(agent === "MAESTRO" ? [["routing", "Roteamento"]] : []),
    ...(["FILE", "WEB"].includes(agent) ? [["recovery", "Recuperação"]] : []),
    ...(agent === "FILE" ? [["workflow", "Workflow aprovado"]] : [])];
  return <GlassPanel className="space-y-3 p-4">
    <h3 className="font-medium text-fg">Candidata com contrato de evolução</h3>
    <p className="text-sm text-fg-muted">Use evidências da baseline já avaliada. Criar a candidata é local e não gasta API. Compare-a depois nos conjuntos de desenvolvimento, reservado e regressão; a publicação continua supervisionada.</p>
    <label className="block text-sm text-fg">Categoria<select aria-label="Categoria de evolução" disabled={disabled || busy}
      className="ml-3 rounded border border-hairline bg-surface p-2" value={category} onChange={(e) => setCategory(e.target.value)}>
      {categories.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select></label>
    <label className="block text-sm text-fg">Proposta declarativa<textarea aria-label="Proposta de evolução" spellCheck={false}
      disabled={disabled || busy} className="mt-2 min-h-56 w-full rounded border border-hairline bg-surface p-3 font-mono text-xs"
      maxLength={14000} value={draft} onChange={(e) => setDraft(e.target.value)} /></label>
    {error && <p role="alert" className="text-sm text-bad-ink">{error}</p>}
    {notice && <p role="status" className="text-sm text-fg">{notice}</p>}
    <Button disabled={disabled || busy || !dataset || !baseline} onClick={() => { void (async () => {
      setBusy(true); setError(""); setNotice("");
      try {
        const mutation: unknown = JSON.parse(draft);
        const result = await core().call("rsiCreateTypedCandidate", JSON.stringify({ mutation, set: dataset!.name, revision: dataset!.hash })) as { ok?: boolean; error?: string; version?: { id: string } };
        if (result.ok !== true) throw new Error(result.error || "Candidata não criada.");
        setNotice(`${result.version?.id}: candidata criada; ainda sem aprovação para publicar.`);
        onCreated();
      } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível criar a candidata."); }
      finally { setBusy(false); }
    })(); }}>Criar candidata sem executar avaliação</Button>
  </GlassPanel>;
}
