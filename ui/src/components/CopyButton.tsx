import { useEffect, useState } from "react";

export function CopyButton({ text, label = "Copiar" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => setState("idle"), [text]);
  async function copy() {
    try {
      let copied = false;
      if (navigator.clipboard?.writeText) {
        try { await navigator.clipboard.writeText(text); copied = true; }
        catch { /* Qt pode restringir esta API; a ação explícita ainda pode usar cópia nativa. */ }
      }
      if (!copied) {
        const active = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        const field = document.createElement("textarea");
        field.value = text; field.readOnly = true;
        field.style.position = "fixed"; field.style.opacity = "0";
        document.body.append(field);
        try { field.select(); if (!document.execCommand("copy")) throw new Error("clipboard"); }
        finally { field.remove(); active?.focus(); }
      }
      setState("copied");
    } catch { setState("failed"); }
  }
  return <button type="button" className="rounded px-2 py-1 text-xs text-fg-muted hover:bg-hover hover:text-fg"
    aria-label={label} onClick={() => void copy()}>
    <span aria-live="polite">{state === "copied" ? "Copiado" : state === "failed" ? "Não foi possível copiar" : label}</span>
  </button>;
}
