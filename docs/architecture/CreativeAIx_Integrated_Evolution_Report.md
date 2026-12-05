> Atualização mais recente: [consolidação v2 do runtime, memória e distribuição](consolidation-runtime-v2-2026-12-04.md). A [qualificação integrada anterior](integrated-qualification-2026-12-04.md) permanece como evidência histórica. O restante deste arquivo preserva o relatório da intervenção anterior.

# Creative AIx — Relatório de evolução integrada (04/12/2026)

Base: `9419ba8` (relatório executivo de 03/12, Entregas A e B). Escopo: prompt-mestre "Integrated Cognitive
Intelligence & Production Engineering". Nenhuma chamada paga, download, alteração de credencial, commit ou push
nesta intervenção. **PRODUCTION_READY continua falso.** As frentes que dependem de infraestrutura externa
estão na seção 7.

## 1. Resumo

| Indicador | 03/12 | 04/12 |
| --- | --- | --- |
| Gate de release | CODE_READY/MAIN_READY, digest `73de3e32…` | CODE_READY/MAIN_READY, digest `7d58eeb2…`, `source_unchanged` verdadeiro |
| Testes Python | 966 | 1016 (+50 em 6 suítes novas) |
| Patch estrutural do grafo (C1) | ausente (só reformulação de nó) | **integrado** no caminho convencional, opt-in |
| Retomada de pedido convencional (C2) | só leitura e planilha | **integrada** para qualquer plano registrado, lease + fencing |
| Entrega no destino pedido (G7) | "gravação no destino ainda não comprovada" | **entregue**, com criação exclusiva e prova SHA-256 |
| Versões de documento (G7) | versão fixa 1 | **versão N+1** ligada a `artifact_id` e linhagem |
| Tempo por fase (C6) | `timing` grosso (resolve/maestro/agent_plan/steps) | **fila, inferência, ferramenta, verificação, espera**, exclusivo, no histórico e no ledger |
| Recuperação híbrida (G3) | sem medida | **benchmark offline**: o ranker atual vence RRF no top-1; a produção fica como está |
| Inferência real | nenhuma | nenhuma (transporte simulado e fixtures) |

## 2. G0: baseline e correção encontrada

- O gate do digest publicado `73de3e32…` falhava de forma **intermitente** (`docs/architecture/next-cycle-baseline-gate.json`).
  O teste `test_permissions_cancellation_budget_and_identity_prevent_file_dispatch` falhava assim.
- **Causa:** a estratégia alternativa de leitura (`core/run_context.py`) identificava o arquivo só por metadados.
  "estado verde" e "substituído" têm 12 bytes em UTF-8, então uma troca no mesmo tique de mtime passava despercebida.
- **Correção:** a identidade agora inclui o SHA-256 do conteúdo (`bounded_content`).
- **Prova:** 6 execuções seguidas verdes do teste, e a suíte completa verde.

## 3. C1 — GraphPatch estrutural (prioridade obrigatória)

**O que é.** Um patch é uma mudança tipada e versionada do grafo de subtarefas (`core/graph_patch.py`), proposta depois de uma
falha observada de nó. O modelo só propõe; quem decide é o código:

- **Versionamento.** `base` é o SHA-256 do plano em que a proposta foi feita. Patch obsoleto é recusado, o que cobre a concorrência.
- **Só nós pendentes mudam.** Adicionar nós ao fim, substituir, remover (o nó fica marcado e o id estável) e reconectar.
  Nó concluído ou iniciado nunca muda.
- **Acíclico por construção.** Toda dependência aponta para um nó de id menor.
- **Sem escopo novo.** Os agentes precisam ser os disponíveis na execução. Os nós mudados passam por `validate_plan`
  com o pedido **original**; um envio não pedido é recusado por POL-009.
- **Tetos.** `MAX_PATCHES=2` por execução e `MAX_NODES=8`. Remover todo o trabalho é recusado, e também remover
  um nó do qual outro depende.
- **Integração.**
  - `execute_graph(..., patcher, stage_for, on_patch)` aplica o patch no lugar e reconstrói o `TaskSchedule`
    preservando o que já terminou (`TaskSchedule.rebuilt`). Cancelamento durante a proposta descarta o patch.
  - O Controller liga o proponente (`objective_replanner.propose_graph_patch`, saída em JSON Schema com `base`
    em enum) só com `execution.model_replan` e `execution.graph_patch` ligados, orçamento e prazo definidos e
    o app online.
  - O ledger recebe `graph_patch` (razão, evidência, operações, removidos) ou `graph_patch_rejected`.
  - O ajuste aparece na tela pelo log da execução ("Plano ajustado: …").
  - O histórico (`entry.subtasks`, `runtime.graph_patches`) guarda a versão nova.
  - O evento `plan_patched` é publicado no barramento, mas ainda não tem assinante no Bridge: a exibição
    dedicada fica pendente para não mudar o contrato nesta rodada.
- **Recuperação.**
  - A falha substituída por um patch aceito deixa de decidir o resultado **só** se todo nó vivo terminou bem.
    Bloqueio, nó pulado ou falha nova mantêm a falha.
  - A falha original continua no ledger e nos recibos (`goal.assess` ignora as linhas de nó substituído, por
    `graph_node`, só na decisão de sucesso).
  - A verificação do objetivo continua decidindo E3/E4.

**Casos de falha cobertos** (`app/tests/test_graph_patch.py`, 16 testes):

- ciclo e dependência para a frente;
- nó concluído e nó iniciado;
- escopo novo (agente fora da lista, envio não pedido);
- patch obsoleto e mutação concorrente entre proposta e aplicação;
- dependente de removido;
- formato com campo extra (por exemplo, `code`);
- teto de nós e teto de patches;
- remover tudo;
- cancelamento durante a proposta;
- proponente sem alternativa;
- patcher com checkpoint durável (recusado);
- desligado por padrão.

**Integração real:** pelo Controller (`_run` real, agentes falsos, transporte do Maestro simulado), a falha do nó 2
vira um patch que adiciona a alternativa. O nó novo roda, o nó 1 não repete, o ledger registra `graph_patch` e
`graph_recovered`, e a tarefa termina `completed` com a falha original preservada. A proposta com efeito não
pedido chega pelo mesmo transporte, é recusada (`graph_patch_rejected`) e a tarefa fica `failed`.

**Padrão:** desligado (`execution.graph_patch` = falso). Os casos "reinício" e "queda antes ou depois do
efeito" pertencem à C2, abaixo: o GraphPatch não persiste estado próprio. A versão nova do plano é gravada
(`graph_plan`), e a retomada usa exatamente essa versão.

## 4. C2 — Retomada de pedido convencional

`core/conventional_resume.py`. O ledger já marcava como interrompida a tarefa cujo processo morreu. Agora:

- **Plano registrado.** Todo pedido convencional grava o plano executável (`graph_plan`, com digest) e cada versão nova após um GraphPatch.
- **Análise só do ledger** (`analyze`), sem executar nada:
  - nó concluído com efeito fica **feito** e nunca roda de novo;
  - nó só de leitura roda de novo;
  - passo com efeito sem resultado conhecido, nó que parou no meio depois de um efeito, efeito que falhou ou
    nó que esperava confirmação **bloqueiam** a retomada, com o motivo.
- **Integridade.** Plano com assinatura errada, plano ausente, simulação, tarefa terminada ou já retomada são recusados.
  Uma linha final cortada pela queda é tolerada, porque o ledger faz fsync antes de agir. Corrupção no meio bloqueia.
- **Lease + fencing.** `claim` usa a lease exclusiva do sistema operacional (a mesma de `read_checkpoint`), refaz a análise
  sob a lease e grava uma época nova (`lease`) e `resumed_by`. Antes de cada nó, `execute_graph` confere a época:
  quem perdeu a lease para com `GraphStopped("lease_lost")` antes do próximo passo.
- **Integração.**
  - `/retomar-tarefa <id>` no chat. O contrato e as políticas usam o pedido **original**, sem chamar o Maestro;
    o plano passa por validação e revisão como qualquer outro.
  - Os efeitos feitos entram como `prior_done`: concluídos no agendamento e nunca despachados.
  - A tarefa nova registra `resumes` com o que foi mantido e o que foi refeito.

**Testes** (`app/tests/test_conventional_resume.py`, 14):

- queda entre nós;
- queda depois de efeito iniciado;
- queda durante leitura;
- nó parado no meio;
- efeito que falhou;
- tarefa concluída;
- linha cortada e corrupção;
- plano adulterado;
- plano ausente;
- duas retomadas concorrentes e segunda retomada;
- época obsoleta que para o grafo;
- efeito anterior nunca despachado;
- ponta a ponta pelo Controller: a queda é simulada cortando o ledger real logo depois do efeito do nó 2 e
  `recover()` marca a interrupção. A retomada executa leitura e nó 3, o efeito não repete e o Maestro não é chamado;
- retomada recusada não executa nada.

**Lacunas:** sem botão no Histórico nem CLI (o critério 03/12 pedia UI e CLI; hoje é o comando no chat). Os
dependentes de efeitos anteriores não recebem o valor de saída do nó anterior, só o contexto da sessão. Estado
transitório de interface (janela aberta) não é reconstruído; por isso efeito no meio bloqueia.

## 5. G7 — Destino em linguagem natural e versões (fechamento de A/B)

**Destino** (`core/artifact_export.py`):

- **Origem.** "salve na área de trabalho", "grava em documentos", "exporta pra pasta downloads" ou um caminho
  absoluto entre aspas. Só do pedido; nunca de texto lido.
- **Política.**
  - pasta existente, local, sem link ou junção;
  - fora de `Windows`, `Program Files`, `ProgramData` e `AppData`, o que inclui a pasta Inicializar.
- **Cópia.**
  - intenção durável (`effect intent`) antes da cópia;
  - **criação exclusiva** (`open("xb")`): nunca sobrescreve e usa "nome (2).pdf";
  - recibo do artefato gerenciado conferido antes de copiar.
- **Pós-condição.** O destino é relido e precisa ter o mesmo tamanho e SHA-256. Se não tiver, apenas a cópia
  criada por esta função é apagada. `goal.assess` só considera a entrega feita se o arquivo no destino ainda
  confere (`artifact_export.proven`).
- **Destino recusado.** O arquivo continua na conversa, e o motivo aparece em `artifact_delivery_error`.
- **Testes** (9): linguagem natural, contrato, recusas (rede, relativo, inexistente, sistema, AppData), não
  sobrescrever, recibo divergente, pós-condição falha, cancelamento, e ponta a ponta pelo Controller com DOCX
  real entregue em pasta (tarefa `verified`, intenção antes da prova) e com pasta inexistente (parcial e motivo).

**Versões** (`core/document_artifact.py`):

- **Registro.** Cada documento novo grava o manifesto conferido ao lado do arquivo. Uma revisão vira versão N+1
  com `parent_id` e `lineage` (o id da primeira versão). O pai precisa ser íntegro e da mesma sessão. As versões
  anteriores ficam intactas. `resolve_artifact` aceita versão > 1 só com pai e linhagem válidos.
- **Seleção** (`revision_parent`):
  - "ajuste/corrija/acrescente… o documento/relatório" escolhe o último documento do mesmo formato da conversa;
  - pedido novo continua sendo documento novo;
  - `requested_format` passou a reconhecer revisão de conteúdo, mas não renomear ou mover arquivo.
- **Controller.** O manifesto anterior entra como **dado** (`documento_anterior`) no contexto do agente CODE, e o
  motor recebe o `artifact_id` pai.
- **Testes** (6): cadeia v1→v3, pai de outra sessão ou adulterado, registro forjado, regras de seleção e
  ponta a ponta pelo Controller.

**Lacunas G7 restantes:** prévia na tela, política de retenção e formatos novos não evoluíram.

## 6. C6 e G3

**C6 — tempo por fase** (`core/phase_timing.py`):

- **Medição.** Relógio por execução em ContextVar com tempo **exclusivo**: inferência dentro de uma ferramenta
  sai da ferramenta. As fases e onde são medidas:
  - fila: de `execute_task` até a thread;
  - inferência: `AIClient.message_with_meta` e `converse`;
  - ferramenta: `run.execute_step`;
  - verificação: `apply_independent_check`;
  - espera da pessoa: revisão do plano e confirmação de efeito.
- **Registro.** `phases_ms` no histórico e `phase_timing` no ledger; só tempos.
- **Testes:** 3, incluindo um pelo Controller.
- **Lacunas:** TTFT, CPU/RAM e chamadas de modelo em threads auxiliares (fora do ContextVar).

**G3 — recuperação** (`app/scripts/retrieval_benchmark.py`, corpus `app/tests/fixtures/retrieval_ptbr.json`):

- **Método.** 30 consultas PT-BR sobre as 15 notas curadas, sem custo e sem embeddings. A fórmula de produção
  foi extraída para `core.brain.reference_score`, usada pela produção e pelo benchmark.

| Ranker | R@1 | R@3 | MRR | sem resultado |
| --- | --- | --- | --- | --- |
| lexical | 0,800 | 0,900 | 0,850 | 3 |
| bm25 | 0,800 | 0,933 | 0,870 | 1 |
| **atual** (lexical + bônus BM25) | **0,900** | 0,900 | **0,900** | 3 |
| rrf (k=60) | 0,800 | 0,933 | 0,870 | 1 |

- **Decisão.** A produção **não muda**. RRF só ganha cobertura no top-3, e o agente consome o top-2 com limiar.
  O teste fixa um piso (R@1 e MRR ≥ 0,85).
- **Candidato documentado.** BM25 como recurso só quando o lexical não acha nada.
- **Limites.** Corpus de desenvolvimento, não independente; validação semântica pendente (sem modelo local de embeddings).

## 7. Matriz das 15 frentes

| # | Frente | 03/12 | 04/12 | Evidência nova | Padrão | Critério não atendido |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Observabilidade | INTEGRATED | INTEGRATED+ | tempo exclusivo por fase no histórico e no ledger; ledger de patch, retomada e entrega | ligado | TTFT, CPU/RAM, traço único objetivo→entrega na UI |
| 2 | Integridade do runtime | VERIFIED (delimitado) | VERIFIED (convencional) | C2: lease + fencing + análise de efeitos; queda induzida antes/depois do efeito | ligado (comando explícito) | botão no Histórico/CLI; valor de saída entre tarefas |
| 3 | Modularidade | INTEGRATED | INTEGRATED | `reference_score` compartilhado; `execute_graph` serve patch e retomada sem coordenador novo | — | Lab com adaptador próprio |
| 4 | Memória e aprendizado | PARTIAL | PARTIAL | retomada e revisão não ensinam planos aprendidos (learnable falso) | — | **sem evolução de utilidade medida** |
| 5 | Independência de modelos | PARTIAL | PARTIAL | proposta do patch em JSON Schema, provedor-agnóstica | — | **sem evolução**: competência real por modelo exige chamadas pagas |
| 6 | Verification Engine | VERIFIED (FILE/DATA/doc/fontes) | VERIFIED + entrega | pós-condição SHA-256 do destino entra no objetivo | ligado | WEB, DESKTOP, MCP, CODE funcional |
| 7 | Runtime adaptativo | PARTIAL | **INTEGRATED (opt-in)** | GraphPatch estrutural real pelo Controller | opt-in `execution.graph_patch` | avaliação com modelo real (pago) |
| 8 | Inteligência conversacional | PARTIAL | PARTIAL | — | — | **sem evolução** nesta rodada |
| 9 | Segurança e isolamento | PARTIAL | PARTIAL+ | patch sob políticas e pedido original; destino fora de sistema/AppData, sem link; fencing | ligado | identidades distintas, corridas de FS amplas |
| 10 | Context Engineering | PARTIAL | PARTIAL+ | benchmark lexical×BM25×RRF; documento anterior como dado | — | embeddings locais, ContextPacket transversal |
| 11 | Navegação e Computer Use | BLOCKED | BLOCKED | — | — | **sem evolução**: VM e contas descartáveis |
| 12 | Distribuição | BLOCKED | BLOCKED | — | — | **sem evolução**: assinatura e instalador |
| 13 | Meta-Harness e RSI | PARTIAL | PARTIAL | — | — | **sem evolução**: atestação independente |
| 14 | Validação científica | PARTIAL | PARTIAL+ | corpus PT-BR de desenvolvimento com métricas reproduzíveis | — | corpus independente, inferência real autorizada |
| 15 | Artifact Engineering & Delivery | INTEGRATED | **INTEGRATED+** | destino em linguagem natural com prova; versões com linhagem | ligado | prévia, retenção, formatos novos |

## 8. Validação

| Prova | Comando | Resultado |
| --- | --- | --- |
| Gate completo | `.venv/Scripts/python.exe app/scripts/check_release.py --output docs/architecture/next-cycle-gate.json` | exit 0; dependências, compilação, regressões (1016 testes, OK), smoke, vault e espaços aprovados; CODE_READY e MAIN_READY verdadeiros; digest `7d58eeb23a71b3e4…`; PRODUCTION_READY falso |
| Gate só de código (1ª rodada) | `check_release.py --code-only` | **falhou** no smoke: a verificação lê a linha `self._plan_gate.wait(180)`, que a medição de espera tinha reescrito. Corrigido com bloco `with measure(...)` mantendo a chamada literal; smoke 100% e gate completo verde depois |
| Sondagem nativa isolada | `check_native_isolated.py --artifact-delivery --evidence docs/research/next-cycle-artifacts` | exit 0; PDF real entregue, cartão visível após reload, abrir/salvar comprovados, 11 capturas válidas (perfil sintético) |
| Interface | `npm run typecheck`, `npm test`, `npm run build:check` | sem erros; 76/76; `ui/dist` em dia (`ui/src` não mudou) |
| Diff | `git diff --check` | sem problemas |
| Benchmark de recuperação | `python app/scripts/retrieval_benchmark.py` | tabela da seção 6 |

Tudo offline: transporte simulado para o Maestro, fixtures e ferramentas locais reais. Nenhum `eval_*.py`.

## 9. Riscos residuais

1. **GraphPatch sem modelo real.** O proponente real nunca foi exercitado. A qualidade das propostas é desconhecida
   até haver avaliação paga autorizada, por isso a função fica opt-in.
2. **Retomada assume o contexto da sessão.** Dependentes de efeitos anteriores não recebem o valor de saída do nó
   anterior, e uma retomada de interface pode encontrar a janela fechada. O bloqueio de "efeito no meio" reduz
   o risco, mas não elimina pós-condições de interface.
3. **Destino com OneDrive.** Pastas conhecidas redirecionadas com reparse point são recusadas pelo
   `_plain_source` (conservador). A pessoa vê o motivo, mas a entrega não acontece.
4. **Seleção de versão por regra lexical.** Uma revisão ambígua ("ajuste o documento" com dois documentos do mesmo
   formato) escolhe o mais recente.
5. **Tempo por fase em threads auxiliares** não é contado (aparece em `other`).

## 10. Bloqueios externos (fora do alcance offline)

- VM/contas descartáveis para certificar Computer Use e navegação.
- Assinatura de código e instalador.
- Inferência real autorizada para avaliar GraphPatch, conversação e competência por modelo.
- Modelo local de embeddings para validação semântica.
- Atestação independente para promoção RSI.

## 11. Arquivos

- **Novos:**
  - `app/core/graph_patch.py`, `app/core/conventional_resume.py`, `app/core/artifact_export.py`, `app/core/phase_timing.py`;
  - `app/scripts/retrieval_benchmark.py`, `app/tests/fixtures/retrieval_ptbr.json`;
  - seis suítes de teste.
- **Alterados:**
  - `core/composed_runtime.py`, `core/task_schedule.py`, `core/run_context.py`, `core/goal.py`;
  - `core/objective_replanner.py`, `core/document_artifact.py`, `core/automation_files.py`, `core/ai_client.py`, `core/brain.py`;
  - `desktop/controller.py`, `desktop/controller_gates.py`;
  - `tests/test_task_ledger.py` (o harness aceita configuração).
- **Contrato do Bridge e UI:** inalterados; nenhum Signal novo. `plan_patched` não chega à interface; ver a seção 3.
