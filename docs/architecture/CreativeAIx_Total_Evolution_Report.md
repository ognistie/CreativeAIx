# Creative AIx — Total Evolution

O [incremento de consolidação](pending-consolidation.md) registra as correções posteriores de orçamento, alternativas anteriores ao efeito e recuperação terminal da planilha. Seus resultados atualizam o estado de validação desta candidata.

## Baseline e escopo

Data de referência 3 de dezembro de 2026. O checkout começou limpo no commit `a26dd2cfc5f8aa134504f557e97c896b0bf04942`. O digest Python/config/vault era `3d41b99ef0a1130af16e3b99918372abd6a8ccdf73e2376f70da29e9007bbc72`, igual ao da publicação anterior. O HEAD imutável preserva a baseline sem checkout destrutivo. Python 3.11.9, Node 24.21.0 e npm 11.19.0.

| Artefato | SHA-256 inicial |
| --- | --- |
| Lock Python Windows | `82b631ddbfe86f38cc8b1814ac49dc046765f5142007ee8766220b02adb8e2f1` |
| Lock npm | `e848cb8574a9a48591cf7bd2bd94a4511470b37345b0cb111fa689a4135a9343` |
| Carimbo do build React | `a560c5dcbb0694c7d5723f054d0e93eb04432c3920f59a5a06a74f5d7a1ea608` |

Defaults observados no YAML. Ledger e recuperação determinística ligados. As opções de replanejamento por modelo, contexto híbrido e vault automático do chat seguem desligadas. Prazo absoluto e orçamento monetário opcionais ficam em zero por padrão. Esses defaults não descrevem preferências privadas do usuário. O arquivo `CreativeAIx_Next_Engineering_Cycle.md` não foi localizado no checkout ou em Downloads. Os resultados anteriores constam do [relatório consolidado](cognitive-architecture-technical-report.md) e dos relatórios intermediários ligados abaixo.

## Entrega vertical

O caminho convencional do Controller agora chama [`execute_graph`](../../app/core/composed_runtime.py#L39) após roteamento, validação e revisão do plano. As rotas rápidas que executam planos convencionais compartilham a coordenação. A conversa direta continua fora da execução de tarefas. O Controller mantém sessão, eventos, planejadores, validação de passos e adaptadores de ferramenta. O coordenador decide disponibilidade e estados de nós, preserva junções, permite continuar ramos independentes após falha conhecida e interrompe a execução quando o adaptador sinaliza efeito parcial ou incerto. As reservas e autorizações por ação continuam passando por RunContext e StepRuntime. A retomada durável de grafos predefinidos e o fluxo documento → planilha permanecem disponíveis.

O extrator tratava valores curtos verificados, como `12` e `30`, como mensagens de progresso e os retirava do contexto de dependências. [A extração](../../app/core/context_manager.py#L95) agora recebe texto de leituras FILE verificadas pela execução e o mantém na fonte declarada. O texto não entra na extração de caminhos baseada nesses resultados. A política existente continua proibindo interpolar textos lidos como endereços. O ledger passa a associar o início de cada passo ao nó do grafo sem adicionar conteúdo de arquivo ao evento de início.

Para pedidos explícitos de leitura integral de `.txt`, o [contrato do objetivo](../../app/core/goal.py#L21) recusa planos que omitem a leitura ou escolhem outro caminho. A checagem precede o despacho e a leitura continua sujeita à política FILE. A regra se limita a TXT para preservar rotas de leitura de formatos que dependem de outros adaptadores. E4 continua dependente de verificação independente do pedido delimitado.

```mermaid
flowchart LR
  U[Pedido escrito ou voz] --> C[Controller: sessão, roteamento, revisão]
  C -->|conversa direta| H[Chat]
  C -->|plano convencional validado| G[execute_graph e TaskSchedule]
  C -->|fluxo explícito de documento| D[document_workbook]
  CLI[CLI de documento] --> D
  D --> G
  G --> S[Adaptadores e RunContext]
  S --> B[Reserva e autorização existentes]
  B --> V[Ferramenta e verificação]
  V --> L[Ledger, Outcome, histórico e interface]
  G --> CP[Checkpoint durável em grafos declarados]
  LAB[Research Lab] --> EXP[Execução experimental segregada por contrato]
```

## Comparação e rastros sanitizados

Mesmas fixtures de planejamento, arquivos reais temporários, orçamento padrão e verificadores de artefato. Baseline carregou Controller e ContextManager do commit publicado em processo separado. Nenhuma chamada real de modelo. Os testes do Controller substituem o transporte, os planejadores e a validação de passos para isolar coordenação. O gate também contém testes separados de política. Nenhum despacho de tela ou ferramenta externa ocorre nesses casos.

| Pedido convencional | Baseline publicada | Candidata |
| --- | --- | --- |
| Ler arquivo TXT explicitamente indicado | Leitura concluída em E4, zero chamadas ao coordenador comum | 1 nó, uma chamada ao coordenador comum, E4 |
| Somar a única entrada e gerar planilha | Valor curto perdido, etapa DATA falhou | 2 nós, célula A2 com 12, E3 |
| Somar duas entradas e gerar planilha | Dois valores curtos perdidos, etapa DATA falhou | 3 nós, junção 1 + 2 → 3, célula A2 com 42, E3 |
| Leitura de TXT proposta para outro arquivo ou substituída por listagem | Ausência da nova regra de cobertura | Zero despachos e motivo de recusa no ledger |

As planilhas foram reabertas em avaliação determinística e conferidas contra gabaritos independentes do planejador. O produto conserva E3 porque ainda não possui critério geral do objetivo para esses pedidos abertos. Houve 1 sucesso em 3 na baseline e 3 em 3 na candidata nesse grupo fixo. O tamanho da amostra não sustenta generalização. Os testes de checkpoint real preservaram leitura após reinício, recusaram entrada modificada e impediram nova publicação após intenção sem recibo, no protocolo de documento e nas fixtures do grafo durável. A retomada pela UI para pedidos convencionais continua em aberto.

## Matriz A–K

Responsável técnico por execução e testes locais é a engenharia da plataforma. Os recursos de produção e a avaliação independente exigem responsáveis distintos conforme indicado.

| Gate e requisitos | Estado | Chamador e evidência | Próxima ação e risco |
| --- | --- | --- | --- |
| A1–A3 · Baseline, rastros e corpus | PARTIAL | HEAD limpo registrado, digest e locks congelados. Controller e ledger correlacionam nó, passo e tarefa. | Instrumentar separação de tempos e montar corpus de 30 casos de desenvolvimento e 20 reservados independentes. Risco de medir apenas caminhos fáceis. |
| B1–B4 · Objetivo, resultado, verificadores e aprendizado | PARTIAL | Checagem TXT pré-despacho, E2/E3/E4 preservados, auditoria do ledger e filtros existentes de aprendizado. | Vincular requisitos abertos e verificadores semânticos por domínio. E3 da planilha verifica conteúdo, sem substituir prova de objetivo. |
| C1–C5 · Maestro, DAG, replanejamento e retomada | PARTIAL | Entradas convencionais integradas ao mesmo coordenador. Junção real testada. Checkpoints duráveis delimitados continuam funcionando. | Patches tipados de nós pendentes, leases e retomada convencional pela UI/CLI com verificação independente. Risco de duplicar efeito se retomada for ampliada sem protocolo. |
| D1–D4 · Contexto | PARTIAL | Valores FILE com prova entram nos bindings. BrainStore, FTS5 e pacote opt-in de chat preservados. | Procedência completa, ACL antes do ranking, verificação de tokens e avaliação PT-BR de conflitos. |
| E1–E3 · Agentes e conversação | PARTIAL | Especialistas e chat preservados. FILE e DATA exercitados no caminho convencional. | Corpus de diálogo, avaliação factual independente e resultados por agente. |
| F1–F4 · Navegação, UIA e voz | PARTIAL | Sondas nativas Windows de componentes, sem alteração dos pilotos. | Ambiente dedicado para foco, conta, documento, aba, UIA/visão e áudio consentido. |
| G1–G3 · Provedores, reservas e cancelamento | PARTIAL | RunContext continua debitando ações. Contabilidade Anthropic/Ollama e perfil estrito preservados. | Concorrência multiprocesso, gateways, delegações, live e reconciliação de faturamento incerto. |
| H1–H3 · Desempenho e UX | PARTIAL | Testes React, carimbo e UI fora da tela. | Medir TTFT útil, p95, CPU/RAM, cancelamento e reload sob carga. |
| I1–I4 · Lab, RSI e Meta-Harness | BLOCKED para promoção isolada | ACL e promoção manual anteriores preservadas. | Avaliador independente deve provar acesso negado ao autor, assinar atestação e ensaiar recuperação de publicação. |
| J1–J2 · Validação científica | PARTIAL | Comparação fixa de 3 casos, negativos e recuperação. | Corpus e protocolo independentes, ablações e inferência autorizada com custo e incerteza medidos. |
| K1–K5 · Fronteiras e distribuição | PARTIAL | Efeitos continuam no executor aprovado. SBOM pré-build e seletor assinado em fixture. | Retenção, isolamento, cadeia real, launcher/instalador e migração/rollback de dados em Windows limpo. |

## As 14 frentes

| Frente | Estado e próxima evidência |
| --- | --- |
| Observabilidade | INTEGRATED em nó/passo no ledger. Falta rastrear tentativa e latência por fase de ponta a ponta. |
| Integridade do runtime | VERIFIED nos três pedidos convencionais da fixture e na regressão delimitada de publicação incerta. Falta ameaça e reinício geral. |
| Modularidade | INTEGRATED em Controller convencional, documento desktop e documento CLI. O adaptador de execução do Lab continua separado. |
| Memória e aprendizado | PARTIAL. Barreiras E3/E4 preservadas. Falta medir utilidade, validade e reutilização por escopo. |
| Independência de modelos | PARTIAL. Contratos e reservas anteriores preservados. Falta competência por modelo e teto em todos os gateways. |
| Verification Engine | VERIFIED em TXT delimitado e células na fixture. Falta semântica aberta e demais domínios. |
| Runtime adaptativo | PARTIAL. DAG e junção no caminho normal. Faltam patches estruturais, recuperação durável convencional e UI/CLI geral. |
| Inteligência conversacional | PARTIAL. Compatibilidade comprovada pela suíte. Naturalidade e factualidade real permanecem não medidas. |
| Segurança e isolamento | PARTIAL. Negativa de cobertura pré-despacho e política existente. Falta isolamento por identidade e por ambiente em produção. |
| Context Engineering | INTEGRATED nos bindings verificados. Falta corpus híbrido, controle por tokens e avaliação de conflitos. |
| Navegação e Computer Use | VERIFIED em sondas nativas delimitadas. Pilotos reais e identidade de conta/aba seguem pendentes. |
| Distribuição | IMPLEMENTED para inventário e seletor autenticado em fixture. Falta instalação ligada à cadeia real e rollback de dados. |
| Meta-Harness e RSI | PARTIAL. Promoção manual preservada. Atestação e autoridade isolada ausentes. |
| Validação científica | PARTIAL. Avaliações controladas reproduzíveis. Holdout protegido e inferência real permanecem em aberto. |

## Liberação e próximos passos

| Nível | Estado de evidência |
| --- | --- |
| L1 · Assistente/leitura | Qualificado localmente para contratos e casos delimitados. Falta avaliação de diálogo real e liberação operacional. |
| L2 · Operador supervisionado | Parcial. Exige pilotos completos e revisão de autorização em Windows dedicado. |
| L3 · Compostas delimitadas | Fixtures e documento desktop/CLI exercitados. Exige retomada convencional e teste de falha após efeito real em ambiente dedicado. |
| L4 · Workflows prolongados | Bloqueado por isolamento, retomada, retenção e quotas externas. |
| L5 · Pesquisa | Bloqueado para publicação científica por holdout e autoridade independente. |

**Offline, em ordem:** persistir e revalidar checkpoints do plano convencional com recibos por tipo de efeito. Expor retomada UI/CLI sob o mesmo escopo. Testar alterações de entradas, quedas e exaustão de orçamento no Controller. Em seguida, pré-registrar corpus de desenvolvimento e comparar ranking, conversação e verificadores. Implementar integrações de distribuição com fixtures antes de conectar uma cadeia de assinatura.

**Externo:** VM Windows e apps/contas descartáveis, duas identidades não administrativas para o holdout, modelo local já autorizado ou orçamento de inferência, custódia da chave de distribuição e beta consentido. Nenhuma chamada paga, alteração de credencial, commit ou push foi realizada.

## Reprodução

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
.venv/Scripts/python.exe -m unittest app.tests.test_task_ledger.ControllerIntegration app.tests.test_composed_runtime app.tests.test_document_workbook
.venv/Scripts/python.exe app/scripts/check_native_isolated.py
.venv/Scripts/python.exe app/scripts/check_native_components.py
.venv/Scripts/python.exe app/scripts/check_release.py
```

Referências anteriores [Objetivos e evidências](goal-evidence-runtime.md), [Recuperação e orçamento](runtime-recovery-budget-native.md), [Grafos e inventário](composed-runtime-delivery.md), [Fronteiras de produção](runtime-release-hardening.md) e [SBOM](creative-aix-sbom.cdx.json).

## Egress de voz e validação nativa

O primeiro smoke Qt, embora configurado como offline, acessou o Hugging Face ao inicializar Piper e registrou cache temporário de modelo. Esse acesso ocorreu sem autorização de download e não conta como evidência offline. Piper agora exige cache local para o ONNX e o JSON quando a política egress está offline. O teste simulado confirmou `local_files_only=True` nas duas chamadas. O runner Qt também define `HF_HUB_OFFLINE=1` e `TRANSFORMERS_OFFLINE=1`. A repetição final concluiu 10 capturas, sem rotas ausentes, erros de console ou mensagens de acesso ao Hub. Os avisos de atalhos globais ocupados e de módulo de limpeza ausente na cópia são limitações do cenário. Uma rodada intermediária encontrou retenção temporária do diretório por um processo Qt e motivou a espera limitada na limpeza.

As sondagens nativas separadas de UIA, SAPI e OCR passaram. O teste de assinatura e rollback em slots temporários também passou. Nenhuma dessas sondagens certifica pilotos, voz de ponta a ponta ou distribuição em produção.

[Traço sanitizado dos três pedidos convencionais](total-evolution-development-trace.json). Cada registro contém apenas estado, nível de evidência, identificadores ordinais e transições de fixture.

## Gate final

CODE_READY e MAIN_READY aprovados com digest estável `a04a0e51b9275866d48842a61af85de11b9a805a33ddc435ed5a14df73063273`. A descoberta encontrou 900 casos Python sem erros de carga. O gate marcou regressões em 259,06 s, smoke em 20,97 s, dependências, compilação, vault e whitespace aprovados. A saída pública do gate não detalha os skips. React passou 75 testes, typecheck e carimbo. PRODUCTION_READY permanece falso.
