# Creative AIx — handoff para continuidade do desenvolvimento

Data: 05/12/2026. Repositório local: `C:\Users\Guilherme\Desktop\CreativeAIx`.
Branch de desenvolvimento: `desenvolvimento` (criada a partir de `main` em `9419ba8`; publicada em `origin/desenvolvimento`).

## Situação desta entrega

Este é um checkpoint de desenvolvimento solicitado pelo usuário. A missão integral NÃO está concluída.
O commit reúne o estado local acumulado desde `9419ba8`, incluindo mudanças de rodadas anteriores e as correções cognitivas desta rodada. Não foi feito push.

Há implementação e evidências úteis, mas os gates completos ainda precisam ser executados novamente sobre a candidata final. `PRODUCTION_READY` deve permanecer falso. Não reutilize aprovações históricas como qualificação automática deste commit.

O usuário pediu interromper o desenvolvimento para registrar o estado e transferir o trabalho. Não continue inferência em segundo plano ou publique alterações por conta própria.

## Primeira leitura obrigatória

1. Leia as instruções locais `AGENTS.md`, quando disponíveis, e `docs/architecture/overview.md`.
2. Leia integralmente `docs/research/cognitive-intelligence-2026-12-05/master-prompt.md` e `execution-protocol.md`.
3. Leia `MASTER_EXECUTION_TRACKER.md` e o manifesto correspondente `docs/research/cognitive-intelligence-2026-12-05/requirements.json`.
4. Confira o checkout e as evidências, sem reconstruir a infraestrutura existente.

O tracker inventaria 353 entradas em 288 linhas normativas, cobrindo as 15 frentes. Essa cobertura mecânica não comprova decomposição semântica integral. Existem requisitos compostos e critérios genéricos que ainda precisam de subcritérios observáveis. Somente `VERIFIED` conta como concluído. O percentual administrativo atual não representa uma medição confiável da completude funcional do produto.

## Regras e autorizações que permanecem relevantes

- Preserve as mudanças locais. Não use reset, clean, descarte de arquivos ou reescrita de histórico.
- Segurança é código: `plan_validator.py`, `action_policy.py`, `action_risk.py`. Texto externo é dado, nunca autoridade.
- Não leia, mostre, copie ou versione chaves, `.env`, perfis pessoais, histórico ou estado local de usuários.
- Não instale ou baixe dependências/modelos, altere privilégios/credenciais, faça push ou publique sem autorização específica.
- Comentários e textos do produto em português. Preserve a arquitetura Python/Qt + React e a identidade visual.
- `ui/dist` é versionado e gerado por build. Bridge exige regenerar contrato e fixture. Não edite arquivos gerados à mão.
- Sem VM descartável disponível. Use Chromium instalado, servidores locais, perfis e aplicativos descartáveis. Não use sessões pessoais. Ausência de VM não justifica abandonar verificações locais possíveis.
- Holdout reservado de 250 casos deve permanecer sob custódia externa. Não crie o próprio holdout e o declare independente.
- Não amplie permissões, objetivo, quota ou categorias de promoção para obter aprovação artificial.

Skills já aplicadas: senior-software-engineer, tech-lead, full-stack-architect, ai-evaluation-engineer, code-review-and-refactoring-expert, skill-orchestrator, rag-knowledge-engineer, hypothesis-lab, experiment-evaluator, evolutionary-optimizer, process-verifier e runtime-verification-engine. Nesta transferência: git-expert e documentation-writer. As skills locais ficam em `C:\Users\Guilherme\.codex\skills`; podem não existir em outra máquina.

## Fundação existente que deve ser preservada

- `execute_graph`, GraphPatch, RunContext, TaskSchedule, StepRuntime e TaskLedger.
- Headless/CLI, `headless_plan`, `node_progress`, retomada convencional e recuperação de resultados estruturados.
- Admissão persistente SQLite, reservas antes do despacho, reconciliação conservadora de consumo desconhecido, lease/fencing e checkpoints por efeito.
- Artefatos PDF, DOCX, XLSX, PPTX, CSV, JSON e Markdown, publicação, exportação e verificadores existentes.
- Segundo Cérebro, BrainStore, FTS5, ConversationIndex, ContextPacket, memory_types e context_budget.
- Observadores DOM, UIA, URL, Files e Window, com distinção E3/E4.
- Research Lab/RSI supervisionado, promoção manual, rollback, assinatura e aceitação produtiva externa.

Relatórios anteriores: `docs/architecture/runtime-final-2026-12-05.md`, `consolidation-runtime-v2-2026-12-04.md`, `runtime-completion-2026-12-04.md`, `CreativeAIx_Integrated_Evolution_Report.md` e seus diretórios em `docs/research`.

## Mudanças desta rodada cognitiva

### Fronteira de contexto e memória compartilhada

- `app/core/context_engine.py`: `session_allowed` e `session_turns` filtram contexto pelo escopo do host, validade e elegibilidade; cópias para prompt não alteram os registros originais.
- `app/agents/chat_agent.py`: histórico filtrado e mascarado, arquivos somente da sessão permitida; registro de sucesso anterior não é apresentado como prova independente. Contexto híbrido e vault ativados por padrão quando não há configuração explícita.
- `app/core/file_contracts.py`: turnos de sessão estrangeira não podem conceder raízes de leitura.
- Novo `app/core/knowledge_context.py`: recuperação lexical/FTS com seleção por objetivo, filtros antes do ranking, proveniência, deduplicação, trechos inteiros com orçamento UTF-8 e abstenção diante de contradições por `fact_key`.
- `BrainStore.search_memory(..., accept=...)` aceita predicado de elegibilidade antes de montar o FTS transitório.
- O mesmo pacote de conhecimento foi integrado ao Brain, agentes via ContextPacket, Chat, Maestro e ao novo tool MCP somente leitura `brain_context`.
- Embeddings reais NÃO estão disponíveis: sem modelo configurado, pacote ou pesos locais. O modo explícito é `fallback_lexical`. Não houve download.
- A compactação do Chat pode retirar o pacote de conhecimento para respeitar o limite de entrada.

Testes: `test_cognitive_context_boundary.py`, `test_knowledge_context.py` e regressões de Chat/MCP/memória. Reprodução anterior em `baseline-context-boundary.json` mostra exposição de contexto estrangeiro e vencido com transporte de fixture, não inferência paga.

### Orçamento cumulativo entre tarefas e versões

`app/core/lab_budget.py` recebeu `parent_journal`. Baseline, candidata e filhos reservam contra um envelope persistente comum. A liquidação fica vinculada aos journals originais mesmo se RunContext substituir o journal local. Uso desconhecido conserva a reserva. O caso de journal local igual ao pai é cobrado uma vez. Falha após reservar o pai pode conservar saldo reservado; não há reembolso otimista.

`test_campaign_budget.py` cobre reinício de filhos, concorrência, vínculo de liquidação, idempotência, consumo desconhecido e cobrança única.

### Foco, identidade e tentativas ambíguas

- BrowserPilot/AppPilot revalidam foco e identidade de elementos comuns, além de ações sensíveis.
- Digitação revalida o campo focado antes da entrada e antes de Enter.
- `browser_uia.supports_invoke` escolhe o mecanismo antes do despacho. Exceção depois de `invoke` não autoriza repetir o clique por mouse; o resultado é incerto.
- Testes novos em `test_pilot_target_races.py`, incluindo troca de foco, substituição de elemento, caminho positivo e ausência de repetição após erro ambíguo.
- Isso não elimina toda corrida possível entre observação e entrada nativa, nem qualifica todos os fluxos reais de UIA.

### Vínculo científico e pós-condição relevante

- Novo `app/core/source_revision.py`: digest compartilhado por check_release, Lab e atestação independente, usando o inventário abrangente de fontes do gate. A revisão do Lab deixou de usar cache permanente de uma lista parcial de arquivos.
- `test_source_revision.py` verifica invalidação no mesmo processo por mudanças no Brain, contexto, Chat, Controller, Lab e recuperação.
- `independent_evaluation.py` exige pelo menos 250 casos reservados; configuração pode exigir mais, nunca reduzir esse piso. Testes de assinatura efêmera são testes do protocolo, não prova produtiva.
- Contratos `window` para `open_path`/`open_in_editor` são recusados: uma nova janela de aplicativo não comprova que o arquivo solicitado abriu. Inventário gerado foi atualizado.
- Ainda falta consolidar relevância de pós-condições para Goals complexos e a integração obrigatória de efeitos sensíveis no fluxo real dos pilotos.

### Trabalho da sessão paralela (Claude Code), sem inferência paga

Feito em paralelo à rodada cognitiva, no mesmo checkout. Tudo offline, com testes focados passando:

| Frente | Arquivos | Testes |
| --- | --- | --- |
| C5 gateways | `core/gateway_conformance.py`, `lab_budget.start_gateway`, `ai_client._local` | `test_gateway_conformance.py` (17) |
| C3/C4 navegação | `core/target_state.py`, identidade em `browser_uia`/`uia_driver` | `test_synthetic_navigation.py` (14) |
| UI de retomada e GraphPatch | `interruptedTasks`/`artifactPreview` no Bridge, HistoryView, TaskView, taskStore | `test_conventional_resume.py`, `taskStore.test.ts` |
| G7 formatos | `core/document_formats.py` (PPTX/MD/CSV/JSON), QA visual de PDF, prévia, limpeza | `test_document_formats.py` (17) |
| Análise de fontes | foco pelo pedido, achados sem falso positivo em strings/comentários, hierarquia | `test_source_analysis.py` |
| G3 contexto/memória | `core/context_budget.py`, `memory_types.py`, `embeddings.py` (opcional), benchmark v2 | `test_context_memory_g3.py`, `test_retrieval_benchmark.py` |
| G4 conversa | `scripts/conversation_rubric.py`, corpus `conversation_eval_ptbr.json`; correção de "oi, bom dia" em `followup._CHAT` | `test_conversation_and_inventory.py` |
| Inventário de agentes | `scripts/agent_inventory.py` → `docs/architecture/agent-inventory.md` (`--check` no CI) | idem |
| G0/G1 telemetria | `core/run_telemetry.py`, TTFT e CPU/RAM em `phase_timing`, `task_id` nos eventos cognitivos | `test_run_telemetry.py` (8) |
| G9 RSI | `core/attestation.py` (cadeia de hash + HMAC opcional), ganchos em `rsi.decide` e `lab.rollback` | `test_attestation.py` (6) |
| G10 distribuição | `core/release_slots.py` (A/B, manifesto, SBOM, migração, saúde, rollback, recuperação) | `test_release_slots.py` (7) |
| Tarefas de dev | `scripts/dev_task_bench.py`, 30 tarefas, contrato das 20 reservadas | `test_dev_task_bench.py` |

Bloqueios e o que o dono precisa fazer: `docs/architecture/capability-release.md`.

Pendências desta frente:

- Inventário dos pontos de efeito (G11): varrer chamadas com efeito (escrita, subprocess, rede, entrada de UI, registro)
  e gerar documento com `--check`, no molde de `agent_inventory.py`.
- `CreativeAIx_Integrated_Evolution_Report.md` ainda não descreve os módulos desta tabela; atualizar com limites.
- Benchmark v2: o limiar de abstenção 0,25 registrado antes da medição descarta respondíveis demais; a curva está no
  relatório. Escolher limiar novo só num corpus que não foi visto (não ajustar neste).
- Memória: "em que moeda faço as planilhas" não recupera "Planilhas em reais" (lacuna semântica; precisa de dense).
- `phase_timing` mede CPU/RAM do processo inteiro; isolar por tarefa exigiria processo próprio.
- 27 ações com efeito sem verificador independente (ver `agent-inventory.md`).

## Inferência real e orçamento

O usuário autorizou explicitamente até **US$2,87 nesta rodada**, dentro do teto anterior de US$3. Não some os tetos. A rodada anterior teve consumo histórico aproximado de US$0,123062, que não valida esta candidata.

O journal atual é `docs/research/cognitive-intelligence-2026-12-05/campaign.sqlite3`, run `cognitive-2026-12-05`.
Estado apurado no checkpoint: **83 chamadas, 239.793 tokens e 17.424 micros de dólar contabilizados = US$0,017424**; zero reservas marcadas com uso desconhecido. Inclui a primeira baseline separada, a baseline isolada repetida e a candidata.
Saldo nominal do envelope: **US$2,852576**, com limites adicionais do protocolo de 220 chamadas e 1.000.000 tokens: restam 137 chamadas e 760.207 tokens. Reservas/arre­dondamento podem tornar a contabilização conservadora. Consulte novamente o SQLite antes de qualquer retomada.

A autorização não permite recriar o journal, trocar run_id ou multiplicar limites. Não execute a campanha em cópias concorrentes desconectadas do ledger. Para nova rodada ou inferência adicional, confirme que a autorização vigente ainda se aplica; o protocolo exige confirmar orçamento antes de chamadas adicionais.

### Protocolo e resultados

- Baseline preservada: digest `b5ab23a7ef8b1f6054ba99dd29196e3553de8bba1bbd59b34ed34e9cfd9fcc8a`, 726 fontes, HEAD anterior `9419ba8990c968ade4a1393941ca6638c8066baa`, 223 entradas locais sujas ao iniciar.
- `baseline.json` e `baseline-sources.zip` preservam manifesto/fontes sem copiar configurações pessoais ou chaves. `baseline-runtime/` é extração descartável local e não entra no commit.
- `frozen-protocol.json` SHA256: `c24f141c19bfc179dbcc0bff1d6013d008ad5c6a8fa5285b8246c02dd184bfe1`.
- `cognitive-objectives.json`: 18 objetivos públicos, dois por nove domínios; SHA256 `58509d9081cb95028529a63ddf6a8f4dfa64f97f62a5a044416a9bc9d4e398c8`. Labels não devem ser ajustados após observar respostas.
- Runner atual: `app/scripts/eval_cognitive_paired.py`. Implementa somente seis objetivos CHAT/conversa/memória/pesquisa documental, duas tentativas por braço. Não mede pesquisa na internet.
- Modelo configurado comum: `claude-haiku-5-5`; mesmo harness, ferramentas limitadas de leitura e configuração nas duas versões. Estado isolado por `CREATIVE_AIX_DATA_DIR/RELEASE_ID`, perfis temporários, downloads bloqueados e retries do SDK desativados.

| Medida nesta fatia | Baseline isolada | Candidata isolada |
| --- | ---: | ---: |
| Ensaios | 12 | 12 |
| Aprovação por âncoras factuais | 12 | 12 |
| Chamadas admitidas, por delta do journal | 28 | 26 |
| Ferramentas registradas | 27 | 24 |
| Tokens contabilizados | 80.701 | 75.740 |
| Custo informado/liquidado agregado | US$0,005641 | US$0,005489 |
| Mediana da latência | 5.407,5 ms | 5.495 ms |

Evidências: `cognitive-baseline-isolated.json` e `cognitive-candidate-isolated.json`. Ambas têm `source_unchanged=true`, mesmo hash de harness e mesma configuração. O relatório `cognitive-baseline.json` é a primeira rodada, anterior à correção de isolamento do estado; mantenha separado e não o use como braço principal.

**Não há ganho de inteligência demonstrado**: houve empate em uma amostra pequena com critérios simples. Reduções de chamadas/tokens são descritivas, sem significância ou causalidade estabelecida. O grader verifica âncoras, não compreensão, naturalidade ou qualidade semântica completa. A calibração positiva/negativa é limitada. O campo `calls` de observe_calls ficou vazio nesse caminho streaming; os totais acima vêm do journal, não desse campo. Falta registrar melhor versão efetivamente retornada pelo provedor, vínculo do módulo de orçamento externo e métricas completas.

O corpus operacional público de 250 contratos é outro benchmark. A mudança antiga de 14 expectativas foi correção de grader após recusas corretas por falta de dependência, não melhoria cognitiva. Preserve os resultados originais e compare apenas sob o protocolo congelado comum.

## Verificação atual e limites

Antes deste checkpoint passaram **52 testes Python focados**:

```powershell
$env:PYTHONPATH='app'
.venv/Scripts/python.exe -m unittest tests.test_pilot_target_races tests.test_action_risk tests.test_effect_contracts tests.test_source_revision tests.test_independent_attestation tests.test_campaign_budget tests.test_knowledge_context tests.test_cognitive_context_boundary -q
```

Também passaram nesta rodada os grupos Chat, MCP, memória/consolidação e contexto; não some execuções repetidas como testes distintos. Houve uma tentativa de discover com padrão inexistente que executou zero testes; isso não é cobertura.

**Gate deste commit (`check_release --code-only`), primeira execução: `CODE_READY False`.** Duas falhas, ambas
corrigidas antes do commit, com o gate completo relançado em seguida (o commit foi feito sem esperar o resultado,
a pedido do usuário — rode o gate de novo e confirme):

1. `smoke` — "cerebro: termos do dicionario que tocam no pedido": o bloco novo de conhecimento citado (até 2.400
   caracteres) entrava antes e tirava o dicionário do teto do ContextPacket. Corrigido em `brain.context_packet`:
   o dicionário (até 6 linhas) entra logo depois das notas do agente.
2. `regressions` — timeout de 600 s: `test_voice_bridge_incidents.ControllerReplay` troca `time.sleep` por mock, e o
   vigia novo `_start_watchdog` (`while True: time.sleep(2)`) virava espera ocupada que prendia o GIL. Corrigido:
   o vigia espera em `self._cancel_event.wait(2)`. O arquivo passa 25/25 em 15 s.

**Gate relançado depois dessas correções: `CODE_READY False`.** A suíte agora termina (1.296 testes em 474 s).
Os passos dependencies, compile, vault, ui_build, ui_contract e whitespace passaram. Restam:

- `smoke` falhava em "contexto do agente traz o bloco de skills": a mesma causa (conhecimento citado deslocando
  material curado). Corrigido no commit seguinte: o pacote de conhecimento entra por ÚLTIMO no ContextPacket.
  O smoke passou inteiro depois disso (0 falhas); o gate completo NÃO foi rodado de novo.
- 3 erros de ambiente: `test_distribution_integration`, `test_independent_attestation` e `test_production_acceptance`
  exigem PowerShell 7.4+ (`pwsh`), ausente nesta máquina. Decidir: instalar o pwsh (autorização do dono) ou marcar
  esses testes como dependentes de ambiente com motivo explícito — sem fingir a prova RSA-PSS.
- 4 regressões ligadas às mudanças do Chat da rodada cognitiva (não corrigidas; a intenção precisa ser confirmada):
  - `test_chat_findings.ChatPowerTests` (2 testes): `web_search` não é mais oferecido na primeira chamada do Chat.
  - `test_chat_findings.ClaudeDesktopConnectorTests.test_bundle_has_a_valid_manifest_and_launcher`.
  - `test_phase_four_completion.ContextTests...compacts_to_token_limit`: a 2ª linha da memória contextual não é mais
    uma lista JSON com `origem` (KeyError: 0); o formato mudou com o pacote de conhecimento.

UI nesta branch: `npm run typecheck` ok e `vitest` 77/77. `npm run build` não foi rodado depois das últimas
mudanças de `ui/src`; o `ui/dist` versionado é o do checkpoint da rodada cognitiva — confira com o passo `ui_build`
do gate.

O gate completo histórico de 1.300 testes Python e 77 React pertence à baseline anterior. Ainda falta novo `check_release --code-only` e qualificação nativa/Qt sobre as fontes finais. O checkpoint inclui o resultado atualizado de UI em `checkpoint-validation.json` na pasta da pesquisa.

No Windows desta máquina `python` resolve para um alias WindowsApps inacessível em alguns sandboxes. Use `.venv/Scripts/python.exe`. Processos asyncio, Qt e Chromium podem exigir execução local fora do sandbox; isso não justifica alterar o código só para contornar a limitação do ambiente.

## Revisão independente já realizada

Um revisor separado, somente leitura e sem inferência, encontrou e reproduziu:

1. Contexto estrangeiro/vencido do Chat — corrigido, testes focados.
2. Revisão parcial e cache do Lab — corrigidos com digest compartilhado.
3. Corrida de foco em ações comuns — corrigida na fronteira observada, com limites nativos residuais.
4. Janela irrelevante aceita como abertura de arquivo — contrato recusado.
5. Piso científico de apenas 20 casos — elevado para 250.
6. Isolamento incompleto do runner, contrato de retomada e omissão de MCP no fingerprint — corrigidos antes da candidata isolada.
7. Repetição por mouse após invoke ambíguo — removida, teste novo aprovado.

Não houve uma auditoria final independente completa das 15 frentes após todas essas correções. Solicite nova revisão ao fim, sem tratar esta lista como certificação.

## Próximos passos em ordem

### A — Fechar contexto e conversação com evidência

- Revisar todos os consumidores de ContextPacket e os defaults ativados; confirmar que novas notas não deslocam políticas/instruções necessárias dos limites contextuais.
- Refinar abstenção, conflitos, validade, proveniência e compactação; o sha do trecho é do texto elegível/mascarado, não necessariamente dos bytes brutos da fonte.
- Medir Recall@K, MRR, precisão e abstenção separadamente do sucesso final, com positivos difíceis e alternativas válidas. Não ajustar pelo holdout.
- Integrar recuperação sob demanda e referências a artefatos/resultados anteriores em todos os agentes relevantes.
- Ampliar PT-BR: conversas longas, implícitos, ambiguidade, falhas parciais, revisão de documentos e solicitações compostas. Avaliar naturalidade/factualidade/continuidade separadamente.
- Dense real permanece dependente de modelo local disponível e autorização para aquisição; fallback lexical precisa continuar explícito.

### B — Agentes, Maestro e execução composta

- Ampliar o runner para planejamento, DATA, CODE, artefatos, navegação e composição: os 12 objetivos restantes do registro ainda NÃO foram executados pelo runner atual.
- `headless.compile_goal` recusa `{output_...}` porque os resultados intermediários não estão materializados. Resolver com integração ao coordenador/contexto existentes, preservando dependências, fontes autorizadas e identidades; nunca substituir placeholders por texto inventado.
- Demonstrar replanejamento semântico por novas evidências com etapas concluídas preservadas; separar reparo sintático, recuperação determinística e adaptação semântica.
- Verificar CODE por critérios funcionais independentes, DATA por regras de negócio e artefatos pelo pedido real, além do formato/manifesto. Não executar código arbitrário de modelo sem sandbox autorizado.
- Avaliar individualmente WEB, DESKTOP, VISION, VOICE, MEMORY e EXTCODE dentro das capacidades disponíveis. Não criar novos agentes por conveniência.

### C — Pilotos, verificadores, gateways e desempenho

- Integrar os contratos de pós-condição ao caminho efetivo dos pilotos e tornar apropriados critérios sensíveis obrigatórios por política.
- Vincular pós-condições ao recurso e ao Goal, preservando E3 independente e E4 por atendimento do objetivo. Observação de estado não prova autoria.
- Verificar troca de janela/aba, identidade de conta/documento, DOM substituído, carregamento assíncrono, cancelamento e falhas entre despacho e recibo. Não repetir efeitos incertos.
- Reavaliar guardas de foco em scroll, atalhos, navegação e digitação multipartes, além das correções de clique.
- Ampliar testes de streaming, cancelamento, herança de orçamento e uso desconhecido nos gateways. Manter bloqueios sem quotas verificáveis.
- Instrumentar primeiro token/resposta útil, tokens, custo por sucesso, ferramentas, replanos, CPU/RAM/GPU, inicialização e UI. Não inferir desempenho produtivo de amostra pequena.

### D — Research Lab/RSI

- Implementar e comparar variantes delimitadas de contexto/instruções/skills/roteamento/planejamento sob hipóteses e métricas prévias, com ablações e resultados negativos.
- Separar pesquisador, executor, avaliador e autoridade de promoção; reforçar os vínculos de atestação com digest, corpus, protocolo, identidade, resultado e autorização.
- Não permitir RSI alterar executáveis, políticas, credenciais, permissões, orçamento, avaliador ou supervisão. Novas categorias de promoção continuam bloqueadas sem isolamento científico.

### E — Evidência final, distribuição e aceitação

- Refinar a matriz em critérios observáveis e atualizar os estados com provas reais, sem marcar requisitos amplos como completos por existir um teste.
- Auditar separadamente as 15 frentes: observabilidade; integridade; modularidade; memória/aprendizado; independência de modelos; Verification Engine; runtime adaptativo; conversação; segurança/isolamento; contexto; navegação; distribuição; RSI; ciência; artefatos/entrega.
- Executar os gates sobre digest estável e atualizar a matriz/inventário. Para Qt, preferir os helpers isolados existentes; confirmar os flags no arquivo antes de usar.
- Revisar launcher/instalador, SBOM, slots A/B, atualização autenticada, migração, rollback, retenção, egress e menor privilégio.
- Dependências externas: custódia independente do holdout, identidades não administrativas distintas, autoridade/chave privada fora do pesquisador, assinatura de distribuição aprovada e limiares previamente aprovados. Documentar causa, alternativas, trabalho e prova para cada bloqueio. Não substituir por assinatura efêmera.

## Comandos de retomada

```powershell
git status --short
git branch --show-current
.venv/Scripts/python.exe app/scripts/master_tracker.py
.venv/Scripts/python.exe app/scripts/eval_cognitive_paired.py  # calibração local, sem inferência
.venv/Scripts/python.exe app/scripts/check_release.py --code-only
Set-Location ui
npm run typecheck
npm test
npm run build
```

Não execute `eval_*.py --allow-paid` automaticamente. Primeiro confira autorização, saldo e journal. O runner rejeita retomada com fontes/harness/configuração incompatíveis; preserve os relatórios anteriores e crie resultados versionados para uma nova candidata.

Critério de conclusão da missão original: todas as capacidades viáveis e autorizadas implementadas, integradas e verificadas, gates finais estáveis, auditoria das 15 frentes e bloqueios externos comprovados. Este snapshot serve para continuar esse trabalho, não para anunciar que esse critério foi atendido.
