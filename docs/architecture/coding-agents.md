# Claude Code e Codex dentro do app (agente EXTCODE)

## O que faz

"Faz um README no projeto `C:\...\meu-site` com o Claude" ou "pede ao Codex para corrigir os testes":
o app chama a CLI oficial, já instalada e conectada pela pessoa, **só na pasta citada** (ou no projeto
aberto na conversa), mostra o andamento linha a linha e devolve um resumo com os arquivos novos,
alterados e removidos. Sem pasta no pedido nem na conversa, a resposta é uma pergunta.

## Peças

| Peça | Arquivo | Papel |
|---|---|---|
| Adaptadores | `core/coding_agents.py` | Descobre a CLI, confere a sessão, monta o comando, lê os eventos, compara a pasta antes/depois |
| Processo | `core/process_runner.stream_process` | Processo filho num Job Object (morre com o app, no Parar e no tempo limite), saída linha a linha, ambiente sem segredos |
| Agente | `agents/extcode_agent.py` | Plano de um passo `ext_code_task`, montado em código; atalho `extcode_plan` antes do Maestro |
| Política | `core/action_policy.py`, `core/plan_validator.py` (POL-010) | Só `ext_code_task`, só em pasta existente, nunca na pasta do próprio app |
| Motor | `core/automation.py` → `_ext_code_task` | Liga progresso e cancelamento do app ao adaptador |
| Configuração | `config.yaml` → `coding_agents` | Tempo limite, teto de custo, executáveis, pastas com acesso total |

## Comandos usados (versões conferidas pelo `--help` instalado)

- **Onde as CLIs ficam (2026-11-25):** os apps Claude e Codex para Windows passaram a ser pacotes MSIX. O Claude
  Code embutido fica em `%LOCALAPPDATA%\Claude-Data\claude_<pacote>\claude-code\<versão>\<hash>\claude.exe` e a CLI do
  Codex dentro do pacote (`PackageRootFolder\app\resources\codex.exe`, lido do registro do usuário). Os caminhos antigos
  continuam na busca. O login do app Claude **não** vale para o Claude Code chamado por fora: é preciso entrar uma vez
  com `& "<caminho do claude.exe>" auth login` (a tela e as mensagens mostram o comando exato desta máquina).
- **Conector no app Claude:** `python app/scripts/claude_desktop_connector.py bundle` gera `Creative AIx.mcpb`
  (extensão MCP com o servidor só de leitura: Cérebro, tarefas, projetos), instalada em Configurações › Extensões ›
  Instalar extensão; `config` mostra a entrada clássica de `claude_desktop_config.json` (no app MSIX:
  `%LOCALAPPDATA%\Claude-Data\claude_<pacote>\`) e `check` abre o servidor como o Claude abriria.
- **Claude Code 2.1.321** (binário que o app Claude para Windows traz em `%APPDATA%\Claude\claude-code\<versão>\<hash>\claude.exe`, ou `claude` no PATH):
  `claude -p --output-format stream-json --verbose --permission-mode acceptEdits --max-budget-usd <teto> --restricted`,
  prompt pelo stdin. `--restricted` remove Bash/WebFetch e confina as ferramentas de arquivo à pasta de trabalho;
  `acceptEdits` aceita só edições nessa pasta. Sessão conferida com `claude auth status` (JSON `loggedIn`).
- **Codex 0.167** (`%LOCALAPPDATA%\OpenAI\Codex\bin\<hash>\codex.exe`, ou `codex` no PATH):
  `codex exec --json --color never --skip-git-repo-check --cd <pasta> --sandbox workspace-write`, prompt pelo stdin.
  Sessão conferida com `codex login status`.
- **Acesso total** (`coding_agents.full_access_projects`): só para pastas que a pessoa listou; tira o `--restricted` do
  Claude e usa `danger-full-access` no Codex. O app avisa no andamento quando está ligado.

## Regras

- O app nunca pede, lê, grava ou repassa chave ou token. O processo filho recebe só as variáveis de sistema
  (`USERPROFILE`, `APPDATA`, `PATH`...) e nenhuma com `KEY`, `TOKEN`, `SECRET`, `PASSWORD` ou `CREDENTIAL` no nome.
- Caminho fora da pasta nos eventos da CLI (Write/Edit do Claude, `file_change` do Codex) = falha, não sucesso.
- Pasta do próprio AI Farm Agent é recusada em três lugares (atalho, validador POL-010, motor). O modo Desenvolvedor (E3)
  entra por outra porta, com worktree e lista de pastas permitidas.
- O botão Parar e o atalho de parar cancelam pelo `should_stop` do motor; o Job Object derruba a árvore inteira.

## Verificação

- `tests/test_coding_agents.py`: CLI falsa que fala os dois formatos. Cobre pasta certa + progresso, cancelar mata
  o processo (batimento para), arquivo fora da pasta = falha, sem sessão = mensagem clara e nada roda,
  nenhum segredo chega ao filho, políticas (outros agentes não chamam `ext_code_task`; EXTCODE não roda outra coisa).
- Validação real (2026-11-10, autorizada): Codex criou `OLA.md` numa pasta descartável em 25 s, resultado verificado.
  O Claude Code embutido no app Claude respondeu `loggedIn: false` fora do app; é preciso entrar uma vez na CLI
  (`claude` → `/login`) para o AI Farm Agent usar a sessão.

## Servidor MCP de leitura (E1.5)

`app/mcp_server.py` (stdio, JSON-RPC, sem dependências) expõe ao Claude Code e ao Codex oito
ferramentas **só de leitura**: `approved_workflows`, `platform_capabilities`, `brain_context`, `brain_search`, `brain_read`
(apenas `.md` elegíveis do Cérebro, sem `..`), `task_status`, `recent_tasks` e `list_projects`.
O catálogo usa o modelo configurado pelo host e distingue disponibilidade, configuração, autorização e
implementação; o cliente não escolhe o modelo nem ganha permissão por consultar o catálogo.
Trechos com cara de chave são mascarados. Ligado por padrão
(`coding_agents.mcp` no config, e o interruptor em Configurações > Agentes de código, que vence o config):

- Claude: `--mcp-config {"mcpServers":{"aifarm":…}} --allowedTools mcp__aifarm` (só as ferramentas deste servidor
  dispensam pergunta).
- Codex: `-c mcp_servers.aifarm.command=… -c mcp_servers.aifarm.args=[…]`.

### Contrato e diagnóstico local

O servidor anuncia a identidade `Creative AIx`, valida envelopes JSON-RPC e argumentos antes de consultar dados,
recusa mensagens maiores que 64 KiB e conserva o processo após uma mensagem inválida. Campos adicionais não
declarados nas ferramentas são recusados. Erros de execução não devolvem caminhos, dados ou exceções internas.
Esses controles não substituem permissões de recurso nem a autorização da pessoa para conectar um cliente.

`core.coding_agents.mcp_selftest()` realiza `initialize`, `tools/list` e uma chamada real de
`platform_capabilities`, usando perfil descartável e o modelo efetivo do host. Não lê o histórico, não consulta
o Cérebro, não chama modelo e não modifica configurações dos clientes. O resultado inclui `capabilities_ok`;
listar ferramentas sem executar a consulta não é considerado diagnóstico aprovado.

O protocolo stdio exige uma mensagem UTF-8 por linha e reserva stdout exclusivamente para JSON-RPC;
logs ficam em stderr. O cliente inicia o servidor como subprocesso. Fonte:
[MCP — transportes](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports).

### Clientes e limites de interoperabilidade

Claude Desktop usa o bundle/configuração gerados por `app/scripts/claude_desktop_connector.py`; Claude Code e
Codex usam as opções stdio acima. Gerar uma configuração não instala o conector nem comprova login ou uso real
nesses clientes. A pessoa autoriza e instala cada integração. O identificador legado `aifarm` permanece nas flags
das CLIs para preservar compatibilidade; a identidade anunciada pelo servidor é Creative AIx.

O ChatGPT permite conectar um endpoint MCP HTTPS público ou um Secure MCP Tunnel, conforme o plano e as
permissões da conta/workspace. O fluxo oficial pede configurar autenticação e revisar ferramentas e riscos.
O servidor deste repositório oferece **somente stdio**: não existe endpoint remoto nem túnel implementado aqui.
Não publique a porta do app nem encaminhe o servidor local diretamente à internet. Uma futura conexão exige
transporte compatível, autenticação, escopo de recursos vinculado pelo host, revogação e avaliação de segurança.
Fonte: [OpenAI — conectar servidores MCP no ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
(consultada em 10/12/2026).

Os leitores de memória aplicam elegibilidade no BrainStore. Chamadas MCP externas usam somente a camada de
fábrica; aprovação de memória pessoal dentro do app não concede exportação. Métodos legados de histórico
e projetos continuam internos ao Chat, mas são recusados no protocolo externo. As novas consultas
`scoped_task_status`, `scoped_task_evidence` e `scoped_artifact_info` exigem concessão host com digest e prazo.
`approved_workflows` entrega somente identificador, contrato, estado e contagens de evidências dos workflows
promovidos e compatíveis com o ambiente atual; não entrega caminhos, parâmetros, conteúdo ou passos executáveis.
Artefatos não são exportados por uma sessão indicada livremente pelo cliente: um identificador de sessão não
autentica acesso. O cliente MCP stdio com origem aprovada, permissões e revogação, o transporte HTTP
autenticado de loopback e os templates revisáveis são descritos em
[MCP — fechamento local](mcp-completion-2026-12-11.md). Contas e túneis externos não foram configurados.

### Validação real (2026-11-10, autorizada)

- **Codex**: consultou `brain_search` do app e gravou um arquivo com os três títulos certos, verificado (26 s).
  A primeira tentativa achou um defeito do app: o Job Object das CLIs herdava o limite de 8 processos do worker de
  código, e o sandbox do Codex (helper de ACL + servidor MCP) não conseguia criar o 9º. Agora as CLIs rodam com 64
  processos e 4 GB; e um arquivo anunciado pela CLI que não existe no fim conta como falha (antes contava sucesso).
- **Claude Code**: sem login nesta máquina, mas com as flags exatas do app ele conectou ao MCP
  (`aifarm: connected`, 5 ferramentas), sem Bash (`--restricted`), e respondeu `Not logged in`, que o app traduz
  para a instrução de login.
