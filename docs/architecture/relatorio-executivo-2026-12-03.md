# Creative AIx — Relatório executivo de engenharia

**Data:** 3 de dezembro de 2026 · **Base:** `main` a partir de `a26dd2c`, mais as entregas A e B desta rodada
**Público:** dono do produto, mantenedores e a próxima IA de engenharia que continuar o trabalho

---

## 1. Resumo executivo

O Creative AIx é um assistente desktop para Windows que transforma pedidos em linguagem natural (texto ou voz) em
planos validados por políticas em código e executados no computador, no navegador, em arquivos, planilhas, código e
documentos. Desde a auditoria de 25/11 o produto evoluiu de "executa ações" para "entende o objetivo, executa,
confere com evidência independente e entrega o resultado na conversa", sem trocar a arquitetura.

| Indicador | Estado em 03/12 |
| --- | --- |
| Gate de release (fontes congeladas) | CODE_READY e MAIN_READY aprovados, digest estável `73de3e32…` |
| Testes automatizados | 966 Python, 76 de interface, typecheck, build e contrato TypeScript em dia |
| Validação nativa (app Qt real, perfil sintético) | Pedido de análise → PDF entregue, cartão conferido após reload, abrir/salvar comprovados |
| Prontidão de produção | **PRODUCTION_READY = falso** (bloqueios externos listados na seção 6) |
| Inferência real nesta rodada | Nenhuma; todo ganho reportado vem de fixtures, ferramentas locais reais ou transporte simulado |

**Leitura honesta:** a fundação (políticas em código, verificação independente, retomada delimitada, orçamento
persistente, entrega de documentos) está sólida e testada. A competência generalista com modelos reais ainda não
foi medida, e a certificação de Computer Use, voz, holdout científico e distribuição depende de recursos que o
projeto ainda não tem.

## 2. O que foi feito

### 2.1 Linha do tempo

| Período | Entrega | Resultado principal |
| --- | --- | --- |
| 25/11 | Auditoria dos agentes (travamentos e ações não pedidas) | Correções C1–C4: comentário não vira ação, pergunta pendente não captura ruído, efeitos por teclado e verbos sensíveis passam pela porta de confirmação |
| 25/11 | Planos aprendidos (auto-aperfeiçoamento limitado) | Pedidos repetidos com plano estável deixam de chamar o modelo; avaliação paga de US$ 0,66 no total (quatro rodadas) |
| 25/11 | PR #3 — Conversa com ferramentas de leitura | Chat lê pastas e o Cérebro; busca na web separada de leitura local (anti-exfiltração) |
| 25–26/11 | Provedores de modelo | DeepSeek, OpenAI, OpenRouter, Groq, Mistral, Together, Ollama, LM Studio e API personalizada; chave protegida por DPAPI; tela no formato de conexões |
| 26/11 | Harness Phases I–V (outra IA) | Autorização de efeitos durável, modo offline, TaskSchedule, StepRuntime, retomada de leituras, orçamento SQLite, RSI supervisionado sobre o Lab |
| 27/11 | Observatório cognitivo 3D (PR #4) | Panorama de rotas, memória e auto-aperfeiçoamento com replay de eventos |
| 27/11–02/12 | Runtime cognitivo (outra IA) | `execute_graph` no caminho convencional, objetivos E0–E4, observadores, recuperação de planilha, SBOM e seletor de releases em fixture |
| 03/12 | Incidente de artefatos (outra IA) | Fim dos "três Markdown no lugar do PDF": formato exigido pelo objetivo, PDF real, registro por conversa e cartão |
| 03/12 | **Entrega A** — qualificação e Artifact Engineering | Manifesto declarativo rico, PDF profissional, DOCX, verificação em camadas, sondagem nativa endurecida |
| 03/12 | **Entrega B** — análise de fontes e capacidades | Análise hierárquica com cobertura e `arquivo:linha`, relatório PDF/DOCX fundamentado, Chat que confronta falsa incapacidade |

### 2.2 Entrega A — qualificação e documentos ([detalhes](entrega-a-artifact-engineering.md))

- **Qualificação P0:** baseline com hashes, gate com fontes congeladas, UI e contratos. A sondagem nativa "aprovada"
  mostrava a tela de abertura na captura; o critério foi endurecido (abertura dispensada, botão visível, imagem
  pintada) em vez de afrouxado.
- **Manifesto v2** (`core/document_model.py`): títulos, parágrafos, listas, tabelas, citações, destaques, código,
  gráficos de dados reais, quebra de página, sumário com página real, cabeçalho, rodapé, paginação e referências.
  Conteúdo do modelo sempre escapado; marcadores de template recusados.
- **PDF profissional e DOCX** sem dependência nova; DOCX verificado por parser próprio que recusa macro e link externo.
- **Verificação em camadas:** formato, integridade dos bytes, fidelidade ao manifesto e ausência de marcadores.
  Veracidade e objetivo integral ficam explicitamente "não verificados".

### 2.3 Entrega B — inteligência sobre fontes ([detalhes](entrega-b-source-intelligence.md))

- **Análise de fontes** (`core/source_analysis.py`): mapa do repositório, dependências, módulos e responsabilidades,
  grafo de imports, fluxos a partir de pontos de entrada e riscos sustentados pelo código. Até 400 arquivos/8 MiB;
  acima disso o relatório é **parcial** e diz o que ficou de fora (antes: erro acima de 40 arquivos).
- **Fundamentação:** cada `arquivo:linha` é reaberto e conferido; achado sem sustentação impede o relatório.
- **Consciência de capacidades:** "não tenho acesso aos seus arquivos" com ferramentas de leitura disponíveis é
  descartado e o modelo recebe o inventário real (causa direta do incidente original).
- **Resultado no próprio código:** `app/core` (118 arquivos) → relatório de 9 páginas em 1,5 s, 27 pontos de atenção
  com `arquivo:linha`, zero chamadas de modelo.

## 3. Arquitetura atual

```mermaid
flowchart TD
  U[Texto, voz, mini chat] --> C[Controller: sessão, resolução, roteamento]
  C -->|pergunta| CH[Chat com ferramentas de leitura e Cérebro]
  C -->|tarefa| M[Atalhos, planos aprendidos, perfis do Lab ou Maestro]
  CH -->|pedido de ação| M
  M --> G[Goal E0–E4 e validação de plano em código]
  G --> X[execute_graph · TaskSchedule · RunContext · StepRuntime]
  X --> A[Agentes: FILE, DATA, CODE, WEB, DESKTOP, EXTCODE]
  A --> P[Política de ação e porta de efeitos durável]
  P --> E[Executor e builders declarativos: arquivos, XLSX, PDF, DOCX, análise de fontes]
  E --> V[Verificação independente e fundamentação]
  V --> L[Ledger, Outcome, histórico, registro de artefatos]
  L --> UI[Resposta e cartão de documento na conversa]
  B[(Segundo Cérebro / Obsidian)] --> M
  B --> A
  B --> CH
  MP[Provedores: Anthropic, DeepSeek, OpenAI, Ollama, ...] --- CH
  MP --- M
  LAB[AI Research Lab + RSI supervisionado] --> X
```

**Princípios preservados:** segurança em código (nunca só em prompt); conteúdo de páginas, arquivos e notas é dado,
nunca instrução; execução determinística primeiro; nenhuma ação sensível sem confirmação e trilha durável; nenhum
efeito incerto repetido automaticamente; modelo-base congelado (aprendizado = memória, planos e instruções versionadas).

**Mapa de responsabilidades (principais):**

| Camada | Módulos |
| --- | --- |
| Orquestração | `desktop/controller*.py`, `agents/maestro.py`, `core/composed_runtime.py`, `core/task_schedule.py` |
| Objetivo e evidência | `core/goal.py`, `core/verification.py`, `core/step_runtime.py`, `core/run_context.py` |
| Segurança | `core/plan_validator.py`, `core/action_policy.py`, `core/action_risk.py`, `core/egress.py`, `core/secret_store.py` |
| Documentos | `core/document_model.py`, `core/document_artifact.py`, `core/source_analysis.py`, `core/source_report.py` |
| Durabilidade | `core/task_ledger.py`, `core/budget_journal.py`, `core/lab_budget.py`, `core/resumable_reads.py`, `core/document_workbook.py` |
| Modelos | `core/ai_client.py`, `core/model_provider.py`, `core/provider_registry.py` |
| Conhecimento | `core/brain*.py`, `core/context_engine.py`, `core/learned_plans.py`, `agents/memory_agent.py` |
| Pesquisa | `core/lab*.py`, `core/rsi.py` |

## 4. Estado das 15 frentes

Legenda: **VERIFIED** (exercitado no escopo declarado) · **INTEGRATED** (consumidor real ativo) · **PARTIAL** ·
**BLOCKED** (depende de recurso externo).

| # | Frente | Estado | Evidência | Lacuna principal |
| --- | --- | --- | --- | --- |
| 1 | Observabilidade | INTEGRATED | Ledger por nó, recibos de artefato | Latência por fase, TTFT, CPU/RAM |
| 2 | Integridade do runtime | VERIFIED (delimitado) | Retomada de leitura e planilha, observador de arquivo | Reinício geral de planos abertos |
| 3 | Modularidade | INTEGRATED | Builders, registro e verificador separados | Lab ainda com adaptador próprio |
| 4 | Memória e aprendizado | PARTIAL | Barreiras E3/E4, planos aprendidos | Utilidade e validade medidas |
| 5 | Independência de modelos | PARTIAL | 9 provedores com contrato testado | Competência real por modelo |
| 6 | Verification Engine | VERIFIED (FILE/DATA/documentos/fontes) | Camadas e fundamentação | WEB, DESKTOP, MCP, CODE funcional |
| 7 | Runtime adaptativo | PARTIAL | Reformulação de nó e reordem de leituras | Patches estruturais do grafo |
| 8 | Inteligência conversacional | PARTIAL | Falsa incapacidade confrontada | Corpus PT-BR e avaliação cega |
| 9 | Segurança e isolamento | PARTIAL | Porta de efeitos, offline, DPAPI, segredos fora da análise | Identidades distintas, corridas de filesystem |
| 10 | Context Engineering | PARTIAL | Evidência estruturada, FTS5, contexto híbrido opt-in | Embeddings locais e avaliação |
| 11 | Navegação e Computer Use | BLOCKED (certificação) | Sondagens de componentes | VM e contas descartáveis |
| 12 | Distribuição | BLOCKED | SBOM e seletor em fixture | Cadeia de assinatura, instalador |
| 13 | Meta-Harness e RSI | PARTIAL / promoção isolada BLOCKED | Rodada governada, rollback | Atestação independente |
| 14 | Validação científica | PARTIAL | Comparações sintéticas | Corpus 30/20 independente, inferência |
| 15 | Artifact Engineering & Delivery | INTEGRATED | PDF/DOCX ricos, registro, cartão após reload | Destino, versões, prévia, retenção |

## 5. O que falta — plano por entrega

### 5.1 Entrega C — Maestro generalista, observadores, navegação e orçamento (próxima)

| ID | Trabalho | Arquivos de partida | Aceitação (offline, salvo indicação) |
| --- | --- | --- | --- |
| C1 | **Patches estruturais tipados** do grafo: adicionar, substituir e reconectar nós pendentes, escolher especialista/estratégia já autorizados | `run_context.py`, `composed_runtime.py`, `task_schedule.py`, `objective_replanner.py` | Recusa de ciclo, de nó concluído alterado, de ferramenta/alvo novos e de escopo ampliado; cobertura do objetivo preservada; teste com modelo simulado propondo patch válido e inválido |
| C2 | **Retomada generalista** de pedidos convencionais após reinício | `task_ledger.py`, `composed_runtime.py`, `history_store.py`, UI de Histórico | Checkpoint do plano com recibos por tipo de efeito; queda induzida antes/depois do efeito; nada repetido sem recibo; retomada pela UI e CLI |
| C3 | **Observadores WEB e DESKTOP** de recurso e pós-condição | `browser_uia.py`, `browser_pilot.py`, `app_pilot.py`, protocolo de observadores do `Stage` | Identidade de janela/aba/URL/documento; `done` do piloto só com pós-condição observada; troca de foco, aba semelhante e elemento alterado em fixtures UIA/DOM |
| C4 | **Navegação estruturada** | `browser_pilot.py`, `app_pilot.py`, `wait_engine.py` | Esperas fixas trocadas por condições observáveis; DOM/UIA antes de visão; testes de foco perdido e falha de rede simulada. *Certificação nativa: BLOCKED até haver VM* |
| C5 | **Orçamento universal** | `budget_journal.py`, `lab_budget.py`, `ai_client.py`, `coding_agents.py`, `mcp_server.py`, voz ao vivo | Reservas para provedores com preço, MCP remoto, CLIs, delegações e voz; custo desconhecido nunca zero; concorrência entre processos, reinício e liquidação idempotente |
| C6 | **Instrumentação de desempenho** | `controller*.py`, `ai_client.py`, `quality_metrics.py` | Tempo por fase (fila, inferência, ferramenta, verificação, espera do usuário), primeira resposta útil, CPU/RAM; otimizar só gargalos medidos |

**Ordem recomendada:** C1 → C2 (dependem do mesmo contrato de grafo) → C5 (protege C1/C2 de custo) → C3/C4 → C6.
**Critério de encerramento:** cada item com consumidor real, teste positivo, negativo e de recuperação, comparação
com a baseline atual e gate com digest estável.

### 5.2 Pendências das entregas A e B

| Pendência | Tipo | Observação |
| --- | --- | --- |
| Exportar para destino pedido em linguagem natural | Implementável offline | Política, aprovação, criação exclusiva e prova de pós-condição |
| Editar e versionar documento anterior por follow-up | Implementável offline | Referência ao `artifact_id` da conversa; versão nova, nunca sobrescrita |
| Prévia de PDF/DOCX dentro do app | Implementável offline | Renderização local de página; sem serviço externo |
| PPTX, CSV, JSON e Markdown como formatos oficiais | Implementável offline | Mesmo manifesto e verificadores próprios |
| Quotas, retenção e limpeza de órfãos do registro | Implementável offline | Política de dados e recuperação de publicação interrompida |
| Síntese narrativa da análise por modelo | Requer inferência autorizada | Modelo recebe a evidência estruturada; cada `arquivo:linha` conferido por `grounding_errors` |
| Embeddings multilíngues locais | Requer download autorizado | Comparar com o lexical em corpus próprio antes de ativar |
| Corpus PT-BR de conversação por agente | Requer autoria e, para medir, inferência | Separar desenvolvimento e reservado |

### 5.3 Entrega D — ciência, RSI e produção

- **Validação científica:** corpus de 30 tarefas de desenvolvimento e 20 reservadas, escrito por quem não implementa;
  métricas pré-registradas (sucesso verificado, falsos sucessos, efeitos indevidos, custo por sucesso, p50/p95).
- **RSI:** novas categorias (contexto, skills, estratégias) só depois de isolamento e avaliação independente
  comprovados; sem autoalteração de código, políticas ou avaliadores.
- **Produção:** retenção de histórico e artefatos, proteção em repouso além de chaves, instalador e launcher ligados ao
  seletor assinado, migração e rollback de dados, SBOM do pacote distribuído, matriz de compatibilidade.

## 6. Bloqueios externos e decisões do dono

| Bloqueio | O que destrava | Quem decide |
| --- | --- | --- |
| Inferência real (Anthropic ou outro provedor) | Medir competência, síntese narrativa, corpus | Dono: orçamento e provedor |
| VM Windows dedicada com apps e contas descartáveis | Certificar Computer Use, pilotos e observadores | Dono: infraestrutura |
| Duas identidades Windows não administrativas | Holdout independente e promoção científica | Dono: contas |
| Cadeia de assinatura aprovada | Distribuição, atualização e rollback reais | Dono: chave e processo |
| Download de modelo local de embeddings | Busca semântica avaliada | Dono: autorização de download |
| Confirmação de revogação de credenciais antigas | Item obrigatório do gate de produção | Dono |

## 7. Riscos e recomendações

1. **Não confundir testes verdes com competência.** Todos os ganhos desta rodada são de fixtures; a próxima evidência
   de valor é uma avaliação com modelo real sob orçamento definido.
2. **Manter a disciplina de evidência.** Duas aprovações aparentes desta rodada (capturas de cartão) eram falsas até o
   critério ser endurecido. Toda nova sondagem deve provar o que a pessoa vê, não só o DOM.
3. **Crescimento do Controller.** O caminho convencional já usa o coordenador comum; a próxima extração (C1/C2) deve
   reduzir responsabilidades do `controller.py`, não acrescentar.
4. **Evidências versionadas.** Manter só os artefatos decisivos de cada validação no repositório (resultado, captura do
   que prova o critério, arquivo entregue) para não inflar o histórico.

## 8. Reprodução

```powershell
.venv/Scripts/python.exe app/scripts/check_release.py --output docs/architecture/entrega-b-gate.json
.venv/Scripts/python.exe app/scripts/check_native_isolated.py --artifact-delivery --evidence docs/research/<pasta-nova>
cd ui; npm run typecheck; npm test; npm run build:check
```

Relatórios relacionados: [Entrega A](entrega-a-artifact-engineering.md) · [Entrega B](entrega-b-source-intelligence.md) ·
[Passagem de contexto 03/12](technical-handoff-2026-12-03.md) · [Total Evolution](CreativeAIx_Total_Evolution_Report.md) ·
[Visão geral da arquitetura](overview.md)
