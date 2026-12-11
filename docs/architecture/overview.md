# Arquitetura do Creative AIx

Estado revisado em 2026-12-11 (versão `0.1.0-internal`). Um app só: `python app/main.py`.

O [incremento cognitivo de 10/12](cognitive-evolution-2026-12-10.md) registra experiências pessoais com recibos,
workflow TXT qualificado, confiabilidade do Chat, leitura por snapshot e MCP somente leitura.
O [fechamento local de 11/12](cognitive-completion-2026-12-11.md) amplia workflows nativos, RSI tipado,
consentimento por arquivo, janelas documentais e integrações MCP na interface, com limites e dependências externos explícitos.

Incrementos e evidências da evolução operacional: [harness-evolution.md](harness-evolution.md).
O [observatório cognitivo](cognitive-observatory.md) documenta as regiões 3D, eventos observados, replay e seus limites de evidência.
O [relatório Master Engineering](master-engineering-validation.md) registra a baseline, o diff candidato e a matriz A01–A18.
A [evolução integrada de 04/12](CreativeAIx_Integrated_Evolution_Report.md) cobre GraphPatch (C1), retomada convencional (C2), entrega no destino e versões (G7), tempo por fase (C6) e o benchmark de recuperação (G3).
O [incremento de CLI e qualificação](runtime-completion-2026-12-04.md) registra a entrada declarativa offline, observadores condicionais e os limites da avaliação independente e da liberação produtiva.
A [consolidação v2](consolidation-runtime-v2-2026-12-04.md) registra replanejamento durável, reconciliação supervisionada, memória/MCP, distribuição autenticada e a validação autorizada do Chromium real.
O [fechamento dos contratos locais](runtime-final-2026-12-05.md) descreve pós-condições por ferramenta, progresso por efeito, corpus público de 250 casos, ensaios pagos limitados e admissão autenticada da aceitação externa.

Registros históricos (decisões e estado da época; o código atual prevalece): [relatório executivo de 03/12](relatorio-executivo-2026-12-03.md), [handoff da consolidação do runtime](handoff-consolidacao-runtime-2026-12-05.md), [documento para planilha no Maestro](maestro-file-data.md), [contrato original do Segundo Cérebro](second-brain.md) e [decisão sobre a voz em tempo real](voice-on-demand.md).

## Visão geral

```
python.exe (Qt / PySide6)
├─ desktop/web_host.py ── janela principal (sem moldura) + mini chat, QtWebEngine, esquema app://
│     página: ui/dist (React)  ──ws://127.0.0.1:<porta> (token por execução, JSON-RPC 2.0)──┐
├─ desktop/server.py ── EventServer (asyncio, thread própria) + Dispatcher (métodos permitidos)  │
├─ desktop/bridge.py ── Bridge(QObject, BridgeCore): Signals Qt + métodos de janela ◄─────────────┘
│     desktop/bridge_core.py ── a lógica dos métodos, sem Qt
├─ desktop/controller.py ── executa um pedido: resolve a conversa, planeja, valida, roda, observa
│     controller_reply.py (conversa e resposta) · controller_gates.py (aprovação e confirmação de efeito)
│     controller_telemetry.py (log, custo, andamento)
│     agents/maestro.py → agents/*_agent.py → core/automation.py (motor de ações)
│     automation_files.py (arquivos, projetos, código) · automation_web.py (navegador próprio, legado)
├─ desktop/voice.py ── voz: gravação, conversa ao vivo (GPT-Live), entendimento, fila de pedidos
└─ desktop/window_mode.py + core/voice/hotkey.py ── mini chat e atalhos globais
```

## Fluxo de um pedido

1. **Interface** (`ui/src`) chama `executeTask` pelo WebSocket para pedidos digitados. A voz chama o Controller
   diretamente; o evento `voiceCommand` apresenta a execução já aceita, sem uma segunda chamada da interface.
2. **Controller** resolve a conversa (`core/followup.py`: continuação, resposta a pergunta pendente, pedido novo),
   tenta atalhos sem modelo (`existing_targets`, `extcode_agent`, `vault_plan`, `continue_plan`), plano aprendido
   (`learned_plans`) e abrir/pesquisar do dicionário (`shortcut_open_plan`). Sem nada disso, o pedido vai à
   **Conversa** (`agents/chat_agent.py`): histórico da conversa, ferramentas só de leitura (`core/chat_tools.py`:
   pastas, arquivos incluindo PDF/DOCX/XLSX/PPTX, imagens com `ver_imagem`, Cérebro, tarefas), busca na web com fontes
   e resposta em streaming (`answerDelta`). O que o app consegue fazer agora vem de `core/capabilities.py` (disponível,
   não configurado, não autorizado ou não implementado, por sinais reais) e entra no system prompt. Ela responde
   direto, abre um arquivo/pasta pelo caminho exato (`abrir_no_computador`) ou devolve um pedido de ação
   (`executar_no_computador`) ao Maestro. Só pedido novo pode virar ação: pergunta e comentário recebem resposta, sem
   ferramentas de ação. Voz usa a Conversa com resposta curta (`chat.voice`); Simular segue direto ao Maestro.
3. **Políticas em código** validam o plano antes de qualquer ação (`core/plan_validator.py`, `action_policy.py`,
   `action_risk.py`). Efeitos sensíveis (enviar, pagar, apagar, publicar) pedem confirmação.
4. **Agentes** geram passos; o motor (`core/automation.py`) executa: rotina determinística, depois UI Automation, e
   visão só como último recurso. Claude Code e Codex rodam como CLIs numa pasta escolhida (`core/coding_agents.py`).
5. **Observação** (`core/observer.py`) anota na sessão o que ficou aberto; o resultado volta à interface por eventos
   e ao segundo cérebro como lição/procedimento, só com aprovação.

## Camada de harness (papéis fixos)

Cada pedido, falado ou digitado, passa pelos mesmos papéis, e cada papel só faz o que é dele:

| Papel | Onde | Faz | Nunca faz |
| --- | --- | --- | --- |
| Voz | `desktop/voice.py`, `core/voice/understand.py` | ouve, entende se é pedido, conversa ou pergunta | responder sobre a tela sem olhar |
| Intérprete | `core/followup.py` | completa a fala com a conversa (continuação, resposta pendente, "olhar a tela") | executar |
| Conversa | `agents/chat_agent.py`, `core/chat_tools.py` | conversa com histórico, lê pastas/arquivos liberados e responde | alterar algo no computador (ação vai ao Maestro) |
| Maestro | `agents/maestro.py` | divide o pedido e delega aos agentes | agir no computador |
| Agentes | `agents/*_agent.py` | montam passos declarativos | burlar `plan_validator` / `action_policy` |
| Vision | `core/vision.py`, `core/screen_question.py` | **só olha**: acha o elemento (coordenada) ou responde o que vê | clicar, digitar, salvar, gravar |
| Executor | `core/automation.py` | executa um passo por vez, com a porta de efeitos | executar o que a política reprovou |

O formato do plano (Plan, Subtask, Step) é um contrato tipado em `core/plan_schema.py` (Pydantic, versão 1); as
regras de negócio ficam em `core/plan_validator.py`. Um rascunho do AI Research Lab com rota **aplicada** vira um
perfil sobre um agente-base (`core/lab_drafts.py`): escolhe o agente e acrescenta instruções da pessoa, sem criar
capacidade nova. A qualidade real sai de `python app/scripts/quality_metrics.py` (registros locais, sem custo) e
de `app/scripts/eval_agents_live.py` (modelo real, pago, com teto).

Perguntas como "você está vendo o YouTube?" viram `kind="look"` e são respondidas sem nenhuma ação, do grátis ao pago:
1. leitura local (`VisionEngine.read_local`): título da janela da frente, URL do navegador e textos da árvore de
   acessibilidade (`core/browser_uia.py`), que já respondem presença ("estou vendo X?") e "qual site/janela";
2. só quando a pergunta pede a imagem ("o que tem na tela?", "o vídeo está tocando?"): recorte da janela da frente
   (1024 px) para o modelo auxiliar `assist` (Haiku 5.5, `MODEL_ASSIST`), com título/URL como contexto;
3. o modelo principal do Vision só entra se o auxiliar falhar ou responder com confiança abaixo de 0,45.
Localizar um elemento para clicar (`find_element`) também recorta a janela da frente primeiro e cai para a tela
inteira só se o alvo não estiver nela. Pedidos de salvar/fechar num editor aberto vão para o piloto na janela aberta; um plano que não salva é reprovado
(`POL-007`) e a falha aparece com o motivo (incidente de 2026-11-17).

## Estado e memória

A integração entre conversa, visão, resultados e seus limites está em [voice.md](voice.md).

| O quê | Onde | Observação |
| --- | --- | --- |
| Conversa (pedidos, alvos abertos, pergunta pendente) | `core/session.py` | `context_block()` = últimos 6 pedidos detalhados + `done_log()` com tudo o que foi feito |
| Histórico de execuções | `desktop/data/history.jsonl` | ignorado pelo git |
| Segundo cérebro | `vault/` (fábrica) + `Documentos/AI Farm Agent` (pessoal) | `core/brain_store.py`; escrita só na camada pessoal |
| Planos aprendidos | `memory/learned_plans.json` | `core/learned_plans.py`: um tipo de pedido com 3 sucessos seguidos e o mesmo plano passa a rodar sem chamar o Maestro; uma falha rebaixa o molde e duas o bloqueiam; políticas e porta de efeitos valem sempre; `learning.autopilot` desliga |
| Workflows aprendidos | seção `workflows` da mesma loja | `core/learned_workflows.py`: contrato `read-file-v1`, três execuções distintas e dois caminhos de entrada; TTL de 30 dias; versões incompatíveis e falhas suspendem reprodução; sem texto de arquivos ou caminhos concretos persistidos |
| Experiência episódica | camada pessoal, `40 Execucoes/` | `core/experience.py`: sucesso operacional, objetivo comprovado, recibos, dependências e uso; `Observadas` não equivale a `Sucesso`. Origem fornecida pelo host fora do Markdown permite recuperação apenas na sessão elegível |
| Preferências e Harness | `core/user_settings.py`, `core/harness.py` | validados por esquema |
| Documentos entregues (PDF, DOCX, XLSX) | `%LOCALAPPDATA%/CreativeAIx/artifacts/<sessão>/<execução>/<id>/` | `core/document_model.py` (manifesto v2 e renderizadores), `core/document_artifact.py` (registro com recibo SHA-256, acesso só por id e sessão); ver [Entrega A](entrega-a-artifact-engineering.md) |
| Análise de fontes | leitura local, nada enviado nem executado | `core/source_analysis.py` (mapa, módulos, relações, riscos com arquivo:linha, cobertura), `core/source_report.py`; ver [Entrega B](entrega-b-source-intelligence.md) |
| Aparência | `app/design/theme.json` → `ui/src/styles/tokens.css` | contraste AA conferido no gate |
| Papéis de parede gerativos | `ui/src/lib/scenes.ts`, `lib/wallpaper/` | cena → buffer → estilo; ver [wallpapers.md](wallpapers.md) |
| Panorama do harness (3D, ao vivo) | `core/panorama.py` (`harnessPanorama`), `ui/src/lib/panorama.ts`, `views/lab/HarnessPanorama.tsx` | roteamento (tráfego do histórico, campo `route`), memória dos agentes e evolução (planos aprendidos, hipóteses do Lab); sinais de eventos observados (`cognitiveActivity`), inspeção e replay sem reexecutar efeitos |

## Saída estruturada

Schemas de `output_config.format` são conferidos antes da chamada (`core/ai_client.schema_problems`): palavras que a
API recusa, objeto sem `additionalProperties: false`, limites de opcionais e uniões e, por regra do projeto, nenhum
campo opcional dentro de item de array (o documento com 11 opcionais por bloco dava 400 "Schema is too complex").
Tipos de bloco viram variantes em `anyOf`, todas com campos obrigatórios.

## Contrato da interface

- Métodos: `desktop/server.py` `RPC_METHODS` (os do BridgeCore) + `HOST_METHODS` (diálogos e janela, só no host Qt).
- Eventos: os Signals do Bridge, congelados em `app/tests/fixtures/bridge_contract.txt` (2026-11-24: `answerDelta`,
  texto da conversa enquanto o modelo escreve). Eventos de uma execução levam `run_id`; a tela ignora os de outra.
- `ui/src/lib/contract.gen.ts` é gerado por `app/scripts/export_ui_contract.py` (CI confere com `--check`).
- O servidor só aceita a origem `app://ui` (e o Vite com `--dev`), exige o token no primeiro frame e só manda o
  `hello` quando o núcleo terminou de carregar.

## Inicialização

`web_host.run()`: instância única (mutex do Windows + servidor local) → servidor → janela com a abertura (~1 s) →
núcleo importado numa thread (`_CoreLoader`) → Bridge montado na thread da interface → `server.attach()` (~3–5 s).

## Segurança (resumo)

- Ações com efeito passam por políticas em código, não por prompt. Texto de páginas e arquivos é dado, nunca ordem.
- O app nunca lê nem repassa chaves das CLIs; usa a sessão que a pessoa já fez nelas. Variáveis com cara de segredo não
  chegam aos processos filhos (`core/process_runner.py`).
- Modo Desenvolvedor: a CLI muda só `ui/src/views|components|dev` numa worktree; gate verde e clique antes de aplicar.
- Detalhes: [SECURITY.md](../../SECURITY.md), [security-review.md](../security-review.md).

## Dívidas conhecidas

- `Bridge.setTitleBarColor` e `desktop/titlebar.py` ficaram sem efeito com a janela sem moldura; continuam no contrato.
- `smoke_code_agent.py` é um arquivo único de 160 KB com muitos cenários; merece ser dividido em testes por área.
- A execução por voz ao vivo (GPT-Live) é validada por avaliação de entendimento (`scripts/eval_voice.py`), não por
  teste de ponta a ponta com execução real.
