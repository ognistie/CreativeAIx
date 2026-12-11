# MCP — servidor, cliente e transporte autenticado

## Entrega local

O conector anuncia `Creative AIx`. O servidor stdio preserva JSON-RPC 2.0 e as versões MCP
`2024-11-05`, `2025-03-26` e `2025-06-18`; não anuncia extensões que não implementa.
O catálogo tem onze ferramentas de leitura. `scoped_task_status`, `scoped_task_evidence` e
`scoped_artifact_info` acrescentam consulta de metadados operacionais e integridade de artefatos.

Uma chamada externa não exporta histórico global pelos métodos legados. `task_status`,
`recent_tasks` e `list_projects` continuam disponíveis para chamadas internas do Chat, mas o protocolo externo
recusa esses métodos. A leitura externa do Cérebro utiliza somente a camada de fábrica: uma aprovação de
recuperação pessoal dentro do app não constitui autorização de exportação para outro cliente.

Workflows aprovados retornam apenas identificador, contrato, estado e contagens; não retornam parâmetros,
caminhos, conteúdo privado nem passos executáveis. Descrições, schemas e resultados MCP são dados.

## Concessões de exportação

Os leitores em `core/mcp_scope.py` exigem um arquivo de concessão fornecido pelo host, fixado por SHA-256.
O cliente MCP não escolhe a própria autoridade passando um `session_id`. São necessários:

- `CREATIVE_AIX_MCP_SCOPE`: caminho absoluto e local do arquivo de concessão.
- `CREATIVE_AIX_MCP_SCOPE_SHA256`: hash dos bytes autorizados.
- Objeto JSON `version: 1`, `session`, `expires_at` (no máximo 24 horas).
- Para tarefas: `ledger_root` e lista explícita `task_ids`.
- Para artefatos: `artifact_root` e lista explícita `artifact_ids`.

O leitor verifica arquivo estável, ausência de redirecionamento, digest, prazo, ID concedido e pertencimento à
sessão. Artefatos reutilizam a resolução com verificação de integridade do builder. Resultados não incluem o
conteúdo nem o objetivo privado. Remover ou alterar a concessão revoga o acesso. Não foi criada concessão
para dados pessoais durante o desenvolvimento; os testes usam somente fixtures descartáveis.

## Creative AIx como cliente

`core/mcp_client.py` fornece `get_mcp_clients()` e `McpClientManager`:

| Operação | Contrato |
| --- | --- |
| `register(id, script, approved=True, permissions=...)` | Origem Python local explicitamente aprovada, digest fixado, permissões e limites |
| `connect(id)` | Inicialização, negociação e descoberta reais por stdio |
| `tools(id)` | Catálogo como dados, `read_only`, `resources`, `schema_supported` e `permitted` |
| `health(id)` | Ping real; estado ocupado quando há consulta em andamento |
| `call(id, tool, arguments)` | Validação local, escopo, reserva e despacho único; resultado marcado `trust: data` |
| `disconnect(id)` / `revoke(id)` | Encerra árvore do processo; revogação interrompe também consulta em andamento |
| `list_servers()` | Estado, erro sanitizado, quota, prazo e permissões efetivas |

`ToolPermission(name, read_only=True, resources={argumento: (raízes,)})` concede uma ferramenta e vincula
argumentos de recurso a raízes locais explícitas. O schema aceito admite objetos, arrays, tipos escalares,
campos obrigatórios, `additionalProperties`, enumerações e limites básicos. `$ref`, combinações ou outras
palavras-chave não implementadas não são buscadas na rede: o catálogo mostra o schema, mas a chamada é recusada.

Escrita externa permanece indisponível: um checkbox ou uma anotação de servidor não cria um contrato de ação
no gateway do runtime. Cadastro `read_only=False` não autoriza despacho. Isso evita um caminho de efeitos que
contorne `plan_validator`, políticas e verificadores. Todas as ferramentas executáveis nesta entrega são de
leitura, previamente concedidas pelo host e anunciadas como leitura pelo servidor aprovado.

São admitidos no máximo 32 cadastros e oito conexões simultâneas, até 100 ferramentas por catálogo,
mensagens de 64 KiB, prazo de 0,1–30 s e quota de 1–1.000 chamadas por concessão. A concessão dura
1 s–24 h. Timeout ou conexão perdida consome a chamada e não provoca repetição automática.
O prazo também cobre escrita no pipe quando o servidor deixa de ler stdin.

O processo recebe ambiente filtrado e perfil descartável, sem chaves herdadas, e Job Object no Windows.
O Python executa um snapshot dos bytes aprovados, mantendo o caminho original para resolver imports.
Isso contém processos e impede reabertura concorrente do script principal; **não é sandbox de código
Python não confiável**. A aprovação da origem continua obrigatória. Bibliotecas, imports e efeitos internos
de um script aprovado dependem da confiança nessa origem; `readOnlyHint` não prova ausência de efeitos.
O catálogo retornado não permite mutar o registro de concessões por referência.

Cadastros e autorizações ficam em memória e exigem nova aprovação após reinício. Não há autenticação OAuth
ou transporte remoto de cliente habilitado silenciosamente. O modo stdio local autentica a origem pelo
script aprovado e seu digest, não por herdar credenciais de aplicações externas.

## HTTP autenticado preparado localmente

`core/mcp_http.py` implementa um listener MCP stateless com JSON em `POST /mcp` e diagnóstico autenticado em
`GET /health`. `McpHttpServer(token, host='127.0.0.1', port=0, ssl_context=None)` aceita segredo forte fornecido
pelo host em memória; não gera nem grava credenciais. O host pode fornecer `ssl.SSLContext` já configurado.
Não há leitura de arquivos de chave pelo módulo.

O listener recusa bind público, valida Bearer por comparação constante, Host e Origin, versões de protocolo,
headers duplicados, tamanho e quota. Possui oito conexões simultâneas e timeout de socket. Não anuncia SSE,
OAuth, sessão HTTP persistente ou delegação operacional. Sem TLS, o HTTP fica exclusivamente em loopback;
um proxy ou túnel HTTPS aprovado deve autenticar a ligação externa e encaminhar Host compatível.

Não foi aberto listener permanente nem publicado endpoint na internet. Ativar proxy, certificado, túnel ou
conexão em conta externa exige a infraestrutura e a autorização dessa conta. Teste local de HTTP autenticado
não é teste de integração ponta a ponta com ChatGPT.

## Templates revisáveis e configuração externa

`core.coding_agents.mcp_connection_templates()` retorna:

- JSON para Claude Desktop (`mcpServers.creative_aix`).
- JSON para Claude Code (`type: stdio`), com o mesmo Python e `app/mcp_server.py`.
- Trecho TOML para Codex (`mcp_servers.creative_aix`), com timeout explícito.
- Diagnóstico de que ChatGPT requer endpoint HTTPS autenticado ou Secure MCP Tunnel; stdio não basta.

A função usa caminhos reais do aplicativo, não contém credenciais e não modifica arquivos de outros clientes.
O identificador interno legado `aifarm` é preservado nas invocações existentes das CLIs para compatibilidade;
o nome anunciado pelo servidor é `Creative AIx`.

Antes de ativar, revisar a origem e os dados que serão compartilhados. Após configuração autorizada no
cliente, conferir catálogo e `platform_capabilities`; uma configuração gravada não prova conexão ativa.
`coding_agents.mcp_selftest()` faz initialize/list/call em perfil sintético e informa o resultado real.

Mecanismos conferidos em fontes oficiais em 11/12/2026:
[Claude Code MCP](https://code.claude.com/docs/en/mcp),
[servidores locais no Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers),
[Codex MCP](https://developers.openai.com/codex/mcp) e
[MCP customizado no ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).
As exigências de plano, workspace, administração e autenticação variam por cliente e precisam ser conferidas
na conta que efetivamente receberá o conector.

## Evidência e limites de conclusão

Os testes `test_mcp_client`, `test_mcp_server` e `test_mcp_http` executam processos reais, servidor real,
HTTP real em loopback e artefato DOCX real em diretórios sintéticos. Cobrem escopo estrangeiro, conteúdo
malicioso como dado, segredo mascarado, schema/argumentos, expiração, alteração do script, quota, timeout,
pipe sem leitura, revogação durante chamada, limite de frame e bloqueio de escrita externa.
Na revisão desta frente: 36 testes MCP aprovados em 11,273 s; os 58 testes adjacentes de Chat/findings e
provedores passaram em 7,611 s. `git diff --check` sem erros. O gate integral e a qualificação visual são
executados pelo integrador depois de reunir todas as frentes; esses testes focados não os substituem.

Não constituem evidência de login em Claude/Codex/ChatGPT, implantação de HTTPS público, autenticação de
um servidor de terceiros, nem publicação de app no workspace. Essas etapas dependem de participação ou
acesso externo. O código e os templates locais necessários não foram deixados pendentes por essa dependência.
