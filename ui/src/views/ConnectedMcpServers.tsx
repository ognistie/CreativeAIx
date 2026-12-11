import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "../components/ui";
import { CopyButton } from "../components/CopyButton";
import { core, pickFiles, pickFolder } from "../lib/host";
import { useCoreEvent } from "../lib/useCore";
import { Section } from "./Page";

interface McpServer {
  id: string;
  script?: string;
  status?: string;
  state?: string;
  transport?: string;
  calls?: number;
  max_calls?: number;
  last_error?: string;
  permissions?: string[];
  expires_in?: number;
  timeout?: number;
}
interface McpTool {
  name: string;
  description?: string;
  permitted?: boolean;
  read_only?: boolean;
  inputSchema?: unknown;
}
interface FileConsent {
  path: string;
  versions: number;
  provider: string;
  authorized: boolean;
}
interface Registration {
  id: string;
  script: string;
  sourceApproved: boolean;
  tool: string;
  readOnly: boolean;
  resourceArgument: string;
  root: string;
}
interface McpPermission {
  name: string;
  read_only: boolean;
  resources: Record<string, string[]>;
}
interface ConnectionTemplates {
  name?: string;
  transport?: string;
  claude_desktop?: unknown;
  claude_code?: unknown;
  codex_toml?: string;
  chatgpt?: { status?: string; accepted?: unknown; stdio_is_sufficient?: boolean };
}

const inputClass = "w-full rounded-r2 border border-hairline-hi bg-surface px-3 py-2 text-sm text-fg outline-none focus:border-accent/60";
const localPath = (value: string) => /^(?:[a-z]:[\\/]|\/(?!\/))/i.test(value) && !value.startsWith("\\\\");

function permissionFromDraft(draft: Pick<Registration, "tool" | "readOnly" | "resourceArgument" | "root">): McpPermission {
  const tool = draft.tool.trim();
  const resource = draft.resourceArgument.trim();
  if (!draft.readOnly) throw new Error("Conexões MCP admitem somente leitura nesta versão.");
  if (!/^[a-zA-Z0-9_-]{1,100}$/.test(tool)) throw new Error("Informe o nome exato de uma ferramenta permitida.");
  if ((resource && !draft.root) || (!resource && draft.root)) throw new Error("Informe o argumento de recurso e selecione sua pasta, ou deixe ambos vazios.");
  if (resource && (!/^[a-zA-Z0-9_-]{1,100}$/.test(resource) || resource.startsWith("__") || !localPath(draft.root))) throw new Error("O recurso precisa de um argumento válido e uma pasta local.");
  return { name: tool, read_only: true, resources: resource ? { [resource]: [draft.root] } : {} };
}

export function appendPermission(permissions: McpPermission[], draft: Pick<Registration, "tool" | "readOnly" | "resourceArgument" | "root">): McpPermission[] {
  const permission = permissionFromDraft(draft);
  if (permissions.length >= 100) throw new Error("Limite de 100 permissões por servidor atingido.");
  if (permissions.some((current) => current.name === permission.name)) throw new Error("Esta ferramenta já está na lista de permissões.");
  return [...permissions, permission];
}

export function removePermission(permissions: McpPermission[], name: string): McpPermission[] {
  return permissions.filter((permission) => permission.name !== name);
}

export function registrationPayload(draft: Registration, savedPermissions: McpPermission[] = []) {
  const id = draft.id.trim();
  if (!/^[a-z][a-z0-9_-]{1,47}$/i.test(id)) throw new Error("Informe um identificador com 2 a 48 letras, números, hífen ou sublinhado.");
  if (!localPath(draft.script) || !draft.script.toLowerCase().endsWith(".py")) throw new Error("Selecione um script Python local (.py).");
  if (!draft.sourceApproved) throw new Error("Confirme que você confia na origem do script antes de cadastrá-lo.");
  const hasDraft = !!(draft.tool.trim() || draft.resourceArgument.trim() || draft.root);
  const permissions = hasDraft ? appendPermission(savedPermissions, draft) : savedPermissions;
  if (!permissions.length) throw new Error("Adicione pelo menos uma ferramenta permitida.");
  return {
    id, script: draft.script, approved: true,
    permissions,
    timeout: 5, max_calls: 100, expires_in: 3600,
  };
}

export function parseMcpArguments(value: string): Record<string, unknown> {
  if (value.length > 32000) throw new Error("Argumentos excedem o limite de 32 mil caracteres.");
  let parsed: unknown;
  try { parsed = JSON.parse(value); } catch { throw new Error("Os argumentos precisam ser um objeto JSON válido."); }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Os argumentos precisam ser um objeto JSON.");
  if (Object.keys(parsed).some((key) => key.startsWith("__"))) throw new Error("Argumentos internos não são permitidos.");
  return parsed as Record<string, unknown>;
}

export function callNeedsApproval(tool: McpTool | undefined): boolean {
  return tool?.read_only !== true;
}

export function McpToolDetails({ tool }: { tool: McpTool }) {
  return <details className="text-sm text-fg">
    <summary className="cursor-pointer">{tool.name} · {tool.permitted === true ? "Permitida" : "Sem permissão"}</summary>
    <p className="mt-1 whitespace-pre-wrap break-words text-xs text-fg-muted">{tool.description}</p>
    <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-all text-xs text-fg-muted">{JSON.stringify(tool.inputSchema, null, 2)}</pre>
  </details>;
}

export function FileInventoryNotice({ loaded, blocked, count, failed = false }: { loaded: boolean; blocked: boolean; count: number; failed?: boolean }) {
  if (!loaded) return failed ? null : <p role="status" className="text-sm text-fg-muted">Consultando fontes de arquivos da conversa…</p>;
  if (blocked) return <p role="alert" className="rounded-r2 bg-bad/10 p-3 text-sm text-bad-ink">Esta conversa antiga não registra versões dos arquivos lidos. Inicie uma nova conversa para usar modelos externos com consentimento por arquivo.</p>;
  return !count ? <p className="text-sm text-fg-muted">Nenhum conteúdo de arquivo registrado para transmissão nesta conversa.</p> : null;
}

export function ExternalConnectionTemplates({ templates }: { templates: ConnectionTemplates }) {
  const clients = [
    { name: "Claude Desktop", value: templates.claude_desktop == null ? "" : JSON.stringify(templates.claude_desktop, null, 2) },
    { name: "Claude Code", value: templates.claude_code == null ? "" : JSON.stringify(templates.claude_code, null, 2) },
    { name: "Codex", value: templates.codex_toml || "" },
  ];
  return <div className="space-y-3 rounded-r2 border border-hairline p-3">
    <p className="text-sm font-medium text-fg">Configuração de {templates.name || "Creative AIx"} para clientes externos</p>
    <p className="text-xs text-fg-muted">Modelos para revisão e cópia. Esta tela não altera aplicativos nem contas. Transporte local: {templates.transport || "stdio"}.</p>
    {clients.map((client) => client.value && <div key={client.name}>
      <div className="flex items-center justify-between gap-2"><h3 className="text-sm text-fg">{client.name}</h3><CopyButton text={client.value} label={`Copiar configuração de ${client.name}`} /></div>
      <pre tabIndex={0} className="max-h-56 overflow-auto whitespace-pre-wrap break-all rounded-r2 bg-surface p-3 text-xs text-fg">{client.value}</pre>
    </div>)}
    <div className="text-sm text-fg-muted">
      <h3 className="text-sm font-medium text-fg">ChatGPT</h3>
      <p>Configuração stdio local não é suficiente. A conexão depende de endpoint HTTPS autenticado ou Secure MCP Tunnel e configuração na sua conta.</p>
      {templates.chatgpt && <pre className="mt-2 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(templates.chatgpt, null, 2)}</pre>}
    </div>
  </div>;
}

export function checkedIntegrationReply<T>(result: unknown): T {
  const status = result as { ok?: boolean; error?: string } | null;
  if (status?.ok === false) throw new Error(status.error || "O núcleo recusou a operação.");
  return result as T;
}

const checked = checkedIntegrationReply;

const initial: Registration = { id: "", script: "", sourceApproved: false, tool: "", readOnly: true, resourceArgument: "", root: "" };

export function ConnectedMcpServers() {
  const [servers, setServers] = useState<McpServer[]>([]);
  const [files, setFiles] = useState<FileConsent[]>([]);
  const [serversLoaded, setServersLoaded] = useState(false);
  const [filesLoaded, setFilesLoaded] = useState(false);
  const [legacyBlocked, setLegacyBlocked] = useState(false);
  const [draft, setDraft] = useState<Registration>(initial);
  const [permissions, setPermissions] = useState<McpPermission[]>([]);
  const [templates, setTemplates] = useState<ConnectionTemplates | null>(null);
  const [selected, setSelected] = useState("");
  const [discoveryRevision, setDiscoveryRevision] = useState(0);
  const [loadingTools, setLoadingTools] = useState(false);
  const [tools, setTools] = useState<McpTool[]>([]);
  const [toolName, setToolName] = useState("");
  const [argumentsText, setArgumentsText] = useState("{}");
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [errorArea, setErrorArea] = useState<"mcp" | "files">("mcp");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const mounted = useRef(true);
  const refreshGeneration = useRef(0);

  const refresh = useCallback(async () => {
    const generation = ++refreshGeneration.current;
    const replies = await Promise.allSettled([core().call("mcpClients"), core().call("fileEgressStatus")]);
    if (!mounted.current || generation !== refreshGeneration.current) return;
    const [mcp, consent] = replies;
    const failures: string[] = [];
    if (mcp.status === "fulfilled") {
      try { setServers(checked<{ servers?: McpServer[] }>(mcp.value).servers ?? []); setServersLoaded(true); }
      catch (failure) { failures.push((failure as Error).message); }
    } else failures.push((mcp.reason as Error).message);
    if (consent.status === "fulfilled") {
      try {
        const inventory = checked<{ files?: FileConsent[]; legacy_blocked?: boolean }>(consent.value);
        setFiles(inventory.files ?? []); setLegacyBlocked(inventory.legacy_blocked === true); setFilesLoaded(true);
      }
      catch (failure) { failures.push((failure as Error).message); }
    } else failures.push((consent.reason as Error).message);
    if (failures.length) throw new Error(failures.join(" "));
  }, []);

  useEffect(() => {
    mounted.current = true;
    void refresh().catch((failure: Error) => { if (mounted.current) setError(failure.message); });
    return () => { mounted.current = false; };
  }, [refresh]);

  const refreshOnSession = useCallback(() => {
    ++refreshGeneration.current;
    setFiles([]);
    setFilesLoaded(false);
    setLegacyBlocked(false);
    if (!inFlight.current) void refresh().catch((failure: Error) => { if (mounted.current) setError(failure.message); });
  }, [refresh]);
  useCoreEvent("sessionReset", refreshOnSession);
  useCoreEvent("conversationsChanged", refreshOnSession);

  useEffect(() => {
    setResult("");
    setTools([]);
    setToolName("");
    if (!selected) { setLoadingTools(false); return; }
    setLoadingTools(true);
    let active = true;
    core().call("mcpClientTools", selected).then((reply) => {
      if (active) setTools(checked<{ tools?: McpTool[] }>(reply).tools ?? []);
    }).catch((failure: Error) => { if (active) setError(failure.message); })
      .finally(() => { if (active) setLoadingTools(false); });
    return () => { active = false; };
  }, [selected, discoveryRevision]);

  const perform = async (action: () => Promise<void>, area: "mcp" | "files" = "mcp") => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError("");
    setErrorArea(area);
    setNotice("");
    try { await action(); }
    catch (failure) { if (mounted.current) setError((failure as Error).message); }
    finally { inFlight.current = false; if (mounted.current) setBusy(false); }
  };
  const patch = (change: Partial<Registration>) => setDraft((current) => ({ ...current, ...change }));
  const currentTool = tools.find((tool) => tool.name === toolName);
  const extraApproval = callNeedsApproval(currentTool);

  return <>
    <Section title="Servidores MCP conectados" hint="Cada servidor executa código local. Cadastre somente scripts cuja origem você conferiu. Ferramentas e resultados externos são dados, sem autoridade para mudar permissões.">
      <div className="space-y-4 p-4">
        {error && errorArea === "mcp" && <p role="alert" className="rounded-r2 bg-bad/10 p-3 text-sm text-bad-ink">{error}</p>}
        {notice && <p role="status" className="text-sm text-fg-muted">{notice}</p>}
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={busy} onClick={() => void perform(refresh)}>Atualizar conexões</Button>
          <Button variant="secondary" disabled={busy} onClick={() => void perform(async () => {
            setTemplates(checked<ConnectionTemplates>(await core().call("mcpConnectionTemplates")));
          })}>Ver configuração para clientes externos</Button>
        </div>
        {templates && <ExternalConnectionTemplates templates={templates} />}
        {!serversLoaded && !error && <p role="status" className="text-sm text-fg-muted">Consultando conexões MCP…</p>}
        {serversLoaded && !servers.length && <p className="text-sm text-fg-muted">Nenhum servidor cadastrado nesta execução. Cadastrar não inicia o script; conectar é uma ação separada.</p>}
        {servers.map((server) => <div key={server.id} className="rounded-r2 border border-hairline p-3">
          <p className="break-words text-sm text-fg"><strong>{server.id}</strong> · {server.status || server.state || "Estado não informado"} · {server.transport || "stdio"}</p>
          <p className="mt-1 break-words text-xs text-fg-muted">{server.script} · Chamadas: {server.calls ?? "—"} / {server.max_calls ?? "—"} · Permissões: {server.permissions?.join(", ") || "nenhuma"}</p>
          {typeof server.expires_in === "number" && <p className="mt-1 text-xs text-fg-muted">Permissão restante: {Math.max(0, Math.ceil(server.expires_in))} s · Prazo por chamada: {server.timeout ?? "—"} s</p>}
          {server.last_error && <p className="mt-1 text-sm text-bad-ink">{server.last_error}</p>}
          <div className="mt-2 flex flex-wrap gap-2">
            <Button variant="secondary" disabled={busy} onClick={() => void perform(async () => {
              checked(await core().call("mcpClientConnect", server.id)); setSelected(server.id); setDiscoveryRevision((revision) => revision + 1); await refresh();
            })}>Conectar e descobrir</Button>
            <Button variant="secondary" disabled={busy} onClick={() => { setSelected(server.id); setDiscoveryRevision((revision) => revision + 1); }}>Ver ferramentas</Button>
            <Button variant="secondary" disabled={busy} onClick={() => void perform(async () => {
              const health = await core().call("mcpClientHealth", server.id);
              await refresh(); checked(health); setNotice(`Conexão de ${server.id} respondeu ao diagnóstico.`);
            })}>Verificar conexão</Button>
            <Button variant="secondary" disabled={busy} onClick={() => void perform(async () => {
              checked(await core().call("mcpClientDisconnect", server.id)); if (selected === server.id) setSelected(""); await refresh();
            })}>Desconectar</Button>
            <Button variant="secondary" disabled={busy} onClick={() => void perform(async () => {
              checked(await core().call("mcpClientRevoke", server.id)); if (selected === server.id) setSelected(""); await refresh();
            })}>Revogar acessos</Button>
          </div>
        </div>)}

        <details className="rounded-r2 border border-hairline p-3">
          <summary className="cursor-pointer text-sm font-medium text-fg">Cadastrar servidor e permissões</summary>
          <form className="mt-3 space-y-3" onSubmit={(event) => {
            event.preventDefault();
            void perform(async () => {
              const payload = registrationPayload(draft, permissions);
              checked(await core().call("mcpClientRegister", JSON.stringify(payload)));
              setNotice("Servidor cadastrado. Revise a permissão e conecte quando desejar.");
              setDraft(initial); setPermissions([]); await refresh();
            });
          }}>
            <label className="block text-sm text-fg">Identificador do servidor<input required className={inputClass} value={draft.id} maxLength={48} onChange={(event) => patch({ id: event.target.value })} /></label>
            <div><Button variant="secondary" disabled={busy} onClick={() => void perform(async () => {
              const paths = await pickFiles();
              if (paths[0]) { if (!paths[0].toLowerCase().endsWith(".py")) throw new Error("Selecione um arquivo .py."); patch({ script: paths[0], sourceApproved: false }); }
            })}>Selecionar script Python</Button><p className="mt-1 break-all text-xs text-fg-muted">{draft.script || "Nenhum arquivo selecionado"}</p></div>
            <label className="flex items-start gap-2 text-sm text-fg"><input type="checkbox" checked={draft.sourceApproved} onChange={(event) => patch({ sourceApproved: event.target.checked })} />Confio na origem deste script e autorizo executá-lo localmente quando conectar.</label>
            <label className="block text-sm text-fg">Nome exato da ferramenta permitida<input required={!permissions.length} className={inputClass} value={draft.tool} maxLength={100} onChange={(event) => patch({ tool: event.target.value })} /></label>
            <p className="text-sm text-fg-muted">Permissão somente de leitura. Escrita e delegação operacional não estão disponíveis nesta conexão.</p>
            <label className="block text-sm text-fg">Argumento de arquivo ou pasta, quando houver<input className={inputClass} placeholder="Ex.: path" value={draft.resourceArgument} maxLength={64} onChange={(event) => patch({ resourceArgument: event.target.value })} /></label>
            <div className="flex flex-wrap gap-2"><Button variant="secondary" disabled={busy} onClick={() => void perform(async () => { const root = await pickFolder(); if (root) patch({ root }); })}>Selecionar pasta permitida</Button><Button variant="secondary" disabled={busy} onClick={() => patch({ root: "", resourceArgument: "" })}>Sem recurso de arquivo</Button></div>
            {draft.root && <p className="break-all text-xs text-fg-muted">Escopo: {draft.root}</p>}
            <Button variant="secondary" disabled={busy || !draft.tool.trim()} onClick={() => {
              try {
                setPermissions(appendPermission(permissions, draft));
                patch({ tool: "", root: "", resourceArgument: "" });
                setError("");
              } catch (failure) { setError((failure as Error).message); }
            }}>Adicionar ferramenta à lista</Button>
            {!!permissions.length && <ul className="space-y-2 rounded-r2 border border-hairline p-3">{permissions.map((permission) => <li key={permission.name} className="flex flex-wrap items-center justify-between gap-2 text-sm text-fg">
              <div className="min-w-0"><p>{permission.name} · somente leitura</p><p className="break-all text-xs text-fg-muted">{Object.entries(permission.resources).map(([arg, roots]) => `${arg}: ${roots.join(", ")}`).join("; ") || "Sem recurso de arquivo"}</p></div>
              <Button variant="secondary" disabled={busy} aria-label={`Remover permissão ${permission.name}`} onClick={() => setPermissions((current) => removePermission(current, permission.name))}>Remover</Button>
            </li>)}</ul>}
            <p className="text-xs text-fg-muted">Limites por cadastro: 100 chamadas, 5 segundos por resposta e permissão por até uma hora. O núcleo confere a declaração de leitura e o escopo de recursos. Para mudar permissões, revogue e cadastre novamente.</p>
            <Button type="submit" disabled={busy || !draft.script || !draft.sourceApproved}>Cadastrar com estas permissões</Button>
          </form>
        </details>

        {selected && <div className="space-y-3 rounded-r2 border border-hairline p-3">
          <p className="text-sm font-medium text-fg">Ferramentas de {selected}</p>
          {loadingTools && <p role="status" className="text-sm text-fg-muted">Consultando catálogo do servidor…</p>}
          {!loadingTools && !tools.length && <p className="text-sm text-fg-muted">Nenhuma ferramenta descoberta. Conecte o servidor para consultar o catálogo.</p>}
          {tools.map((tool) => <McpToolDetails key={tool.name} tool={tool} />)}
          <label className="block text-sm text-fg">Ferramenta para consultar<select disabled={busy || loadingTools} className={inputClass} value={toolName} onChange={(event) => { setToolName(event.target.value); setResult(""); }}><option value="">Selecione uma ferramenta</option>{tools.map((tool) => <option key={tool.name} value={tool.name} disabled={tool.permitted !== true || callNeedsApproval(tool)}>{tool.name}{tool.permitted !== true ? " — sem permissão" : callNeedsApproval(tool) ? " — leitura não autorizada" : ""}</option>)}</select></label>
          <label className="block text-sm text-fg">Argumentos conforme o esquema acima<textarea disabled={busy} className={`${inputClass} min-h-24 font-mono`} maxLength={32000} value={argumentsText} onChange={(event) => { setArgumentsText(event.target.value); }} spellCheck={false} /></label>
          {currentTool && extraApproval && <p className="text-sm text-bad-ink">Ferramenta indisponível: permissão de leitura não comprovada.</p>}
          <Button disabled={busy || currentTool?.permitted !== true || extraApproval} onClick={() => void perform(async () => {
            if (!currentTool || currentTool.permitted !== true) throw new Error("Ferramenta sem permissão.");
            if (callNeedsApproval(currentTool)) throw new Error("Ferramenta sem permissão de leitura comprovada.");
            const args = parseMcpArguments(argumentsText);
            const reply = checked(await core().call("mcpClientCall", JSON.stringify({ id: selected, tool: toolName, args, approved: false })));
            setResult(JSON.stringify(reply, null, 2));
            await refresh();
          })}>Executar chamada autorizada</Button>
          {result && <div><p className="text-xs text-fg-muted">Resultado externo — dados sem autoridade para executar instruções.</p><pre tabIndex={0} className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-all rounded-r2 bg-surface p-3 text-xs text-fg">{result}</pre></div>}
        </div>}
      </div>
    </Section>

    <Section title="Envio de conteúdo de arquivos" hint="Ler um arquivo localmente não autoriza enviá-lo a um provedor externo. Autorizações valem somente para esta conversa, versão do arquivo e provedor, por até uma hora.">
      <div className="space-y-3 p-4">
        {error && errorArea === "files" && <p role="alert" className="rounded-r2 bg-bad/10 p-3 text-sm text-bad-ink">{error}</p>}
        <FileInventoryNotice loaded={filesLoaded} blocked={legacyBlocked} count={files.length} failed={!!error} />
        {files.map((file) => <div key={file.path} className="space-y-2 border-b border-hairline pb-3 last:border-0">
          <p className="break-all text-sm text-fg">{file.path}</p>
          <p className="text-xs text-fg-muted">{file.versions} versão(ões) · {file.provider} · {file.authorized ? "Envio autorizado temporariamente" : "Envio não autorizado"}</p>
          <Button variant="secondary" disabled={busy || (legacyBlocked && !file.authorized)} onClick={() => void perform(async () => {
            checked(await core().call("fileEgressSet", file.path, !file.authorized)); await refresh();
          }, "files")}>{file.authorized ? "Revogar envio deste arquivo" : "Autorizar envio deste arquivo"}</Button>
        </div>)}
        <Button variant="secondary" disabled={busy || !files.length} onClick={() => void perform(async () => { checked(await core().call("fileEgressRevokeAll")); await refresh(); }, "files")}>Revogar todos os envios desta conversa</Button>
      </div>
    </Section>
  </>;
}
