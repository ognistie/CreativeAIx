export type DraftMode = "edit" | "repeat";

/** Seleciona um rascunho. Este componente não despacha tarefas nem altera o histórico. */
export function MessageDraftActions({ text, disabled = false, onDraft }: {
  text: string; disabled?: boolean; onDraft: (text: string, mode: DraftMode) => void;
}) {
  return <div className="flex flex-wrap justify-end gap-1 text-xs text-fg-muted">
    <button type="button" disabled={disabled} className="rounded px-2 py-1 hover:bg-hover disabled:opacity-40"
      onClick={() => onDraft(text, "edit")}>Editar como novo pedido</button>
    <button type="button" disabled={disabled} className="rounded px-2 py-1 hover:bg-hover disabled:opacity-40"
      onClick={() => onDraft(text, "repeat")}>Reutilizar pedido</button>
  </div>;
}
