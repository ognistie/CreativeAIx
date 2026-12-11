// Estado da tela de tarefa: o mesmo que a TaskView mantem, como reducer puro (testavel).
// Os eventos do nucleo (Signals do Bridge) e as acoes da tela entram aqui; a tela so desenha.

export type TaskStatus = "idle" | "running" | "done" | "failed" | "cancelled" | "clarify" | "limited";
import { cognitiveEvent, type CognitiveEvent } from "./cognitive";

export interface Turn {
  said: string;
  resolved: string;
  status: TaskStatus;
  summary: string;
  artifacts?: Artifacts;
}

export interface Step {
  kind: "step" | "note";
  n: number;
  agent: string;
  desc: string;
  state: "running" | "ok" | "fail" | "warn";
  result: string;
}

export interface Usage {
  calls: number;
  tokens_est: number;
  cost_usd: number;
  unknown_cost_calls?: number;
}

export interface Artifacts {
  folder: string;
  files: string[];
  url: string;
  documents?: Array<{ artifact_id: string; name: string; mime: string; size: number }>;
}

export interface Review {
  token: string;
  effect: boolean;
  summary: string;
  steps: string[];
}

export interface TaskState {
  status: TaskStatus;
  busy: boolean;
  task: string;
  phaseMsg: string;
  errorMsg: string;
  question: string;
  resolvedText: string;
  heardText: string;
  assistantText: string;
  reportSummary: string;
  progress: number;
  startedAt: number;
  finishedMs: number | null;
  dryRun: boolean;
  usageNow: Usage;
  usageBase: Usage;
  finalMetrics: { api_calls: number; tokens_est: number; cost_usd: number; cost_known?: boolean } | null;
  artifacts: Artifacts;
  plan: Array<{ agent: string; text: string }>;
  /** Por onde o pedido passou (atalho, aprendido, conversa, maestro, "conversa→maestro"): panorama do harness */
  planRoute: string;
  steps: Step[];
  replies: string[];
  turns: Turn[];
  review: Review | null;
  /** Execucao do nucleo dona desta tela (chega no 1o phaseChanged). Eventos de outra execucao sao ignorados. */
  runId: number | null;
  /** Maior execução já vinculada nesta janela; impede que uma fase antiga capture o próximo pedido. */
  lastRunId: number;
  /** Resposta da conversa enquanto o modelo escreve (answerDelta); a final chega em answerReady. */
  streamText: string;
  streamSeq: number;
  cognitive: CognitiveEvent[];
}

const ZERO: Usage = { calls: 0, tokens_est: 0, cost_usd: 0 };

export const initialTaskState: TaskState = {
  status: "idle",
  busy: false,
  task: "",
  phaseMsg: "",
  errorMsg: "",
  question: "",
  resolvedText: "",
  heardText: "",
  assistantText: "",
  reportSummary: "",
  progress: 0,
  startedAt: 0,
  finishedMs: null,
  dryRun: false,
  usageNow: ZERO,
  usageBase: ZERO,
  finalMetrics: null,
  artifacts: { folder: "", files: [], url: "" },
  plan: [],
  planRoute: "",
  steps: [],
  replies: [],
  turns: [],
  review: null,
  runId: null,
  lastRunId: 0,
  streamText: "",
  streamSeq: -1,
  cognitive: [],
};

/** Respostas da conversa sao longas (analises); o que sai da tela vai inteiro para a conversa. */
export const TURN_SUMMARY_MAX = 12000;

const runOf = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** O evento e desta execucao? Com run_id, compara pelo id; sem ele (nucleo antigo), pelo texto do pedido. */
function sameRun(s: TaskState, runId: unknown, said: unknown): boolean {
  const id = runOf(runId);
  if (id !== null) return s.runId === id;
  return said === s.task;
}

export type TaskAction =
  | { type: "start"; text: string; heard?: string; dryRun: boolean; now: number }
  | { type: "newConversation" }
  | { type: "showConversation"; turns: Array<Record<string, unknown>> }
  | { type: "reviewDecided" }
  | { type: "event"; name: string; payload: unknown; now: number };

type P = Record<string, unknown>;
const str = (v: unknown) => (typeof v === "string" ? v : v == null ? "" : String(v));
const norm = (s: string) => s.trim().toLowerCase().replace(/[.!?,]/g, "");

export function parseAgent(desc: string): { agent: string; text: string } {
  const m = /^\[(\w+)\]\s*/.exec(desc || "");
  return m ? { agent: m[1]!, text: desc.slice(m[0].length) } : { agent: "", text: desc || "" };
}

/** O pedido que terminou vai para a conversa, em forma compacta. */
function archive(s: TaskState): Turn[] {
  if (s.status === "idle" || !s.task) return s.turns;
  const lastReply = s.replies.at(-1) ?? "";
  const summary = (s.assistantText || s.reportSummary || s.streamText || s.errorMsg || s.question || lastReply).slice(0, TURN_SUMMARY_MAX);
  return [...s.turns, { said: s.task, resolved: s.resolvedText, status: s.status, summary,
    ...(s.artifacts.documents?.length ? { artifacts: s.artifacts } : {}) }];
}

function cleared(s: TaskState, turns: Turn[]): TaskState {
  return {
    ...initialTaskState,
    usageNow: s.usageNow,
    usageBase: s.usageNow,
    lastRunId: s.lastRunId,
    turns,
  };
}

export function taskReducer(s: TaskState, a: TaskAction): TaskState {
  switch (a.type) {
    case "start": {
      const heard = a.heard && norm(a.heard) !== norm(a.text) ? a.heard : "";
      return {
        ...cleared(s, archive(s)),
        status: "running",
        busy: true,
        task: a.text,
        heardText: heard,
        phaseMsg: "Entendendo o pedido",
        startedAt: a.now,
        dryRun: a.dryRun,
      };
    }
    case "newConversation":
      return s.busy ? s : cleared(s, []);
    case "showConversation": {
      if (s.busy) return s;
      const turns: Turn[] = a.turns.map((t) => ({
        said: str(t.said),
        resolved: str(t.resolved),
        status: t.kind === "chat" ? "done" : t.success === false ? "failed" : "done",
        summary: str(t.reply || t.summary).slice(0, TURN_SUMMARY_MAX),
        ...(t.artifacts && typeof t.artifacts === "object" ? {
          artifacts: mergeArtifacts(initialTaskState.artifacts, t.artifacts as P),
        } : {}),
      }));
      return cleared(s, turns);
    }
    case "reviewDecided":
      return { ...s, review: null };
    case "event":
      return onEvent(s, a.name, (a.payload ?? {}) as P, a.now);
  }
}

function onEvent(s: TaskState, name: string, p: P, now: number): TaskState {
  // Uso acumulado e conversa espontânea são globais. Os demais eventos com id pertencem a uma execução.
  const id = runOf(p.run_id);
  if (id !== null && name !== "phaseChanged" && name !== "apiUsage" && name !== "voiceChat"
      && name !== "sessionReset" && id !== s.runId) return s;
  switch (name) {
    case "cognitiveActivity": {
      if (s.runId === null || p.run_id !== s.runId) return s;
      const event = cognitiveEvent(p);
      if (!event || s.cognitive.length >= 256 || event.seq <= (s.cognitive.at(-1)?.seq ?? -1)) return s;
      return { ...s, cognitive: [...s.cognitive, event] };
    }
    case "phaseChanged": {
      // Só a primeira fase nova vincula o pedido. Uma fase atrasada não reabre execução encerrada.
      if (s.status !== "running" || (id !== null && (s.runId !== null
          ? id !== s.runId : id <= s.lastRunId))) return s;
      const runId = s.runId ?? id;
      return { ...s, busy: true, runId, lastRunId: runId ?? s.lastRunId, phaseMsg: str(p.msg) || s.phaseMsg };
    }
    case "answerSnapshot": {
      if (p.ok !== true || s.runId === null || p.run_id !== s.runId || (!s.busy && s.status !== "running")) return s;
      const live = p.v === 1 ? onEvent(s, "answerDelta", p, now) : s;
      const finished = p.finished as P | undefined;
      if (!finished || finished.run_id !== s.runId) return live;
      const entry = p.entry as P | undefined;
      const status = entry?.status ?? finished.status;
      const answered = typeof p.answer === "string" ? onEvent(live, "answerReady", { run_id: s.runId, msg: p.answer }, now) : live;
      const terminal = answered.status === "running" ? {
        ...answered,
        status: status === "cancelled" ? "cancelled" as const : finished.success ? "done" as const : "failed" as const,
      } : answered;
      const restored = entry?.run_id === s.runId ? onEvent(terminal, "historyChanged", { entry }, now) : terminal;
      return onEvent(restored, "executionFinished", finished, now);
    }
    case "answerDelta": {
      if (s.runId === null || runOf(p.run_id) !== s.runId || s.status !== "running") return s;
      if (p.v === undefined) return s.streamSeq < 0 ? { ...s, streamText: str(p.text) } : s;
      if (p.v !== 1 || typeof p.seq !== "number" || !Number.isSafeInteger(p.seq)
          || p.seq <= s.streamSeq || typeof p.text !== "string") return s;
      if (p.op === "replace" || p.op === "final") return { ...s, streamText: p.text, streamSeq: p.seq };
      if (p.op === "append" && p.seq === s.streamSeq + 1 && p.offset === s.streamText.length) {
        return { ...s, streamText: s.streamText + p.text, streamSeq: p.seq };
      }
      return s;
    }
    case "planReady": {
      const steps = (((p.plan as P | undefined)?.steps as P[] | undefined) ?? []).map((st) => {
        const a = parseAgent(str(st.description));
        return { agent: a.agent || str(st.action), text: a.text };
      });
      return { ...s, plan: steps, planRoute: str((p.plan as P | undefined)?.route), phaseMsg: "Executando" };
    }
    case "planPatched": {
      // GraphPatch (C1): o plano mudou no meio da execução; a pessoa vê o motivo, não só o novo passo.
      if (s.runId === null || runOf(p.run_id) !== s.runId || s.status !== "running") return s;
      const reason = str(p.reason).trim().slice(0, 160);
      return { ...s, phaseMsg: reason ? `Plano ajustado: ${reason}` : "Plano ajustado" };
    }
    case "stepStart": {
      const a = parseAgent(str(p.desc));
      const n = Number(p.step);
      const step: Step = { kind: "step", n, agent: a.agent, desc: a.text, state: "running", result: "" };
      return {
        ...s,
        steps: [...s.steps, step],
        progress: Number(p.progress) || s.progress,
        phaseMsg: `Passo ${n}${p.total ? ` de ${p.total}` : ""}`,
      };
    }
    case "stepDone": {
      const n = Number(p.step);
      const result = str(p.result).trim().slice(0, 600);
      const state = p.ok ? "ok" : "fail";
      const i = s.steps.findIndex((x) => x.kind === "step" && x.n === n);
      let steps: Step[];
      if (i >= 0) {
        steps = s.steps.map((x, j) => (j === i ? { ...x, state, result } : x));
      } else {
        const a = parseAgent(str(p.desc));
        steps = [...s.steps, { kind: "step", n, agent: a.agent, desc: a.text, state, result }];
      }
      return { ...s, steps, progress: Number(p.progress) || s.progress };
    }
    case "logEntry": {
      // So o que o usuario precisa saber: avisos e erros que nao viraram passo.
      const level = str(p.level).toUpperCase();
      const msg = str(p.msg);
      if (!s.busy || (level !== "ERROR" && level !== "WARN") || msg.startsWith("Step falhou")) return s;
      const note: Step = { kind: "note", n: -1, agent: str(p.agent), desc: msg, state: level === "ERROR" ? "fail" : "warn", result: "" };
      return { ...s, steps: [...s.steps, note] };
    }
    case "apiUsage":
      return { ...s, usageNow: { ...ZERO, ...(p as Partial<Usage>) } };
    case "contextExtracted":
      return { ...s, artifacts: mergeArtifacts(s.artifacts, p) };
    case "taskDone":
      return { ...s, progress: 100, phaseMsg: "Finalizando" };
    case "executionFinished":
      return { ...s, busy: false, review: null, finishedMs: s.finishedMs ?? (s.startedAt ? now - s.startedAt : null) };
    case "reportReady":
      return { ...s, reportSummary: str((p.report as P | undefined)?.summary) };
    case "planReview": {
      const plan = (p.plan as P | undefined) ?? {};
      const token = str(p.token);
      const effect = !!p.effect;
      const closingEffect = !!s.review?.effect && !token;
      let steps = ((plan.steps as unknown[]) ?? []).map(str);
      if (effect && p.spoken_code) steps = [...steps, `Por voz, diga: confirmo ${str(p.spoken_code)}`];
      const phaseMsg = token ? "Aguardando sua aprovação" : closingEffect && s.busy ? "Executando" : s.phaseMsg;
      return { ...s, review: token ? { token, effect, summary: str(plan.summary), steps } : null, phaseMsg };
    }
    case "cancelled":
      return { ...s, review: null, status: s.status === "running" ? "cancelled" : s.status };
    case "errorRaised": {
      const kind = str(p.kind);
      if (kind === "clarification") return { ...s, question: str(p.msg) || "Pode dar mais detalhes?", status: "clarify" };
      if (kind === "limitation") return { ...s, question: str(p.msg) || "Não posso fazer isso como pedido.", status: "limited" };
      return { ...s, errorMsg: str(p.msg) || "Erro desconhecido", status: "failed" };
    }
    case "resolved":
      return p.said === s.task && p.task !== p.said ? { ...s, resolvedText: str(p.task) } : s;
    case "voiceReply": {
      const t = str(p.text);
      return t && s.status !== "idle" ? { ...s, replies: [...s.replies, t] } : s;
    }
    case "assistantMessage":
      // A resposta sai em segundo plano depois do fim: pedir o mesmo texto de novo nao pode receber a anterior
      return sameRun(s, p.run_id, p.said) ? { ...s, assistantText: str(p.text) } : s;
    case "voiceChat": {
      // Papo por voz ("valeu", "oi"): mensagem propria, sem grudar no pedido anterior
      const heard = str(p.heard);
      const reply = str(p.reply);
      if (s.busy) return { ...s, replies: [...s.replies, reply] };
      return { ...cleared(s, archive(s)), turns: [...archive(s), { said: heard, resolved: "", status: "done", summary: reply }] };
    }
    case "answerReady": {
      const id = runOf(p.run_id);
      if (id !== null && s.runId !== null && id !== s.runId) return s;
      return { ...s, reportSummary: str(p.msg), streamText: "" };
    }
    case "historyChanged": {
      const entry = (p.entry as P | undefined) ?? {};
      if (!sameRun(s, entry.run_id, entry.task)) return s;
      let status = s.status;
      if (status === "running") status = entry.success ? "done" : "failed";
      const errorMsg = status === "failed" && !s.errorMsg ? str(entry.error) || "Um ou mais passos não funcionaram." : s.errorMsg;
      return {
        ...s,
        status,
        errorMsg,
        finalMetrics: (entry.metrics as TaskState["finalMetrics"]) ?? null,
        finishedMs: Number(entry.duration_ms) || s.finishedMs,
        artifacts: mergeArtifacts(s.artifacts, (entry.artifacts as P | undefined) ?? {}),
      };
    }
    case "sessionReset":
      return s;
    default:
      return s;
  }
}

function mergeArtifacts(cur: Artifacts, p: P): Artifacts {
  const files = Array.isArray(p.files) && p.files.length ? (p.files as unknown[]).map(str) : cur.files;
  const documents = Array.isArray(p.documents) ? p.documents as Artifacts["documents"] : cur.documents;
  return { folder: str(p.folder) || cur.folder, files, url: str(p.url) || cur.url,
    ...(documents ? { documents } : {}) };
}

/** Eventos que a tela de tarefa consome. */
export const TASK_EVENTS = [
  "cognitiveActivity",
  "phaseChanged", "planReady", "planPatched", "stepStart", "stepDone", "logEntry", "apiUsage", "contextExtracted", "taskDone",
  "executionFinished", "reportReady", "planReview", "cancelled", "errorRaised", "resolved", "voiceReply",
  "assistantMessage", "voiceChat", "answerReady", "answerDelta", "historyChanged",
] as const;

// ── Formatacao (mesma da TaskView) ─────────────────────────────
export function fmtDuration(ms: number): string {
  const s = Math.round(ms / 1000);
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}min ${s % 60}s`;
}

export function fmtTokens(n: number): string {
  return n >= 1000 ? `${(n / 1000).toFixed(1).replace(".", ",")}k` : `${n}`;
}

export function fmtCost(v: number): string {
  return `US$ ${(v || 0).toFixed(4).replace(".", ",")}`;
}

export function usageLine(s: TaskState, elapsedMs: number): string {
  const m = s.finalMetrics;
  const calls = m ? m.api_calls : s.usageNow.calls - s.usageBase.calls;
  const tokens = m ? m.tokens_est : s.usageNow.tokens_est - s.usageBase.tokens_est;
  const cost = m ? m.cost_usd : s.usageNow.cost_usd - s.usageBase.cost_usd;
  const parts = [fmtDuration(elapsedMs)];
  if (calls > 0) parts.push(`${calls} ${calls === 1 ? "chamada" : "chamadas"}`, `${fmtTokens(tokens)} tokens`,
    (m ? m.cost_known === false : (s.usageNow.unknown_cost_calls ?? 0) > (s.usageBase.unknown_cost_calls ?? 0))
      ? "custo desconhecido" : fmtCost(cost));
  return parts.join("  ·  ");
}

/** Etapa do indicador: 0 entender, 1 planejar (revisao), 2 executar, 3 concluir, 4 concluido. */
export function phaseIndex(s: TaskState): number {
  if (s.status === "done") return 4;
  if (s.review && !s.review.effect) return 1;
  if (s.busy && s.progress >= 100) return 3;
  return s.steps.length > 0 || s.plan.length > 0 ? 2 : 0;
}
