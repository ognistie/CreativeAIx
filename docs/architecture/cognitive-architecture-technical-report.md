# Creative AIx — Relatório técnico de evolução da arquitetura cognitiva

## Escopo e estado

Este relatório consolida o trabalho iniciado pelo prompt **Creative AIx — Cognitive Architecture, Goal Engineering & Production Evolution**. A referência Git é `5685089b0e1fd50a1bb105435fd1757ea682a01c`. A primeira intervenção partiu de uma árvore local com alterações anteriores preservadas. O digest daquela árvore, antes das mudanças deste ciclo, era `b0b93e3f3dc18f36214edd5087311a2aaa713423fdd34bc1efd2b6f81c6a747c`.

As seções abaixo distinguem implementação integrada, demonstrações em fixtures, validação nativa e requisitos ainda abertos. Os relatórios de cada incremento preservam evidências e decisões intermediárias. O estado consolidado deste arquivo substitui o status histórico quando uma etapa posterior ampliou a cobertura.

## Entregas por fase

| Fase do prompt | Entregue | Pendente |
| --- | --- | --- |
| 1. Objetivo e evidência | `Goal` imutável guarda a intenção e os critérios nos fluxos delimitados. `Outcome` distingue execução, observação, verificação independente, resultado parcial e objetivo comprovado. Controller, ledger, histórico, Bridge, métricas, cérebro e Lab receberam os campos. Rotas completas exigem E4 e prova vinculada à execução atual. | Critérios E4 para pedidos abertos e verificadores independentes de WEB, DESKTOP, MCP e execução delegada. |
| 2. Runtime do Maestro | `TaskSchedule` suporta junções e invalidação seletiva. `execute_graph` coordena o fluxo documento → planilha no desktop e CLI. Checkpoints compostos vinculam objetivo, plano, escopo e política, revalidam recibos e bloqueiam intentos de escrita sem resultado. FILE → DATA, FILE → CODE e WEB → DATA passaram no mesmo coordenador em ambiente controlado. A seleção semântica escolhe entre alternativas de leitura previamente registradas. | Migrar planos arbitrários do Maestro para o coordenador composto. Generalizar replanejamento de subtarefas pendentes, reconciliação multidomínio, recuperação após reinício pela interface e uso dos fluxos demonstrados fora da fixture. |
| 3. Contexto e agentes | FTS5 passou a complementar a seleção lexical de referências e lições. `ContextPacket` limita caracteres, deduplica blocos e preserva fontes. O chat pode reunir histórico e referências elegíveis de fábrica via opção explícita. Filtros de curadoria, privacidade e exclusão de notas pessoais ou editadas foram preservados nesse fluxo. | Orçamento exato de tokens para todos os provedores, embeddings locais, resolução de conflitos por proveniência, ranking calibrado e avaliações PT-BR independentes para todos os agentes. |
| 4. Conversação e Computer Use | Leitura Web confirmada pelo executor permanece E2. Recuperação mantém a URL do pedido, e leitura FILE diferencia trecho fiel de leitura integral. Windows executou QtWebEngine em perfil temporário e sondagens nativas de UIA, SAPI e OCR. | Validação dos pilotos em apps e contas descartáveis, identidade de aba e conta, foco real entre janelas, STT/microfone, Piper e Vision multimodal ponta a ponta. |
| 5. Desempenho e multi-LLM | SQLite reserva ações e, quando configurado, chamadas, tokens e custo Anthropic e Ollama local. Há subtetos por agente, liquidação idempotente e registro de custo desconhecido. O CLI de leitura conserva débitos após reinício. Delegações sem teto comprovável são recusadas em modo estrito. Medição local de 100 reservas teve mediana de 5,49 ms e p95 de 6,48 ms. | Cobrir todos os gateways, delegações, MCP e voz ao vivo. Medir CPU, RAM, latência percebida e regressões por modelo em inferência autorizada. |
| 6. Research Lab e RSI | Resultados do runtime alimentam a observação do Lab com níveis explícitos de evidência. A infraestrutura de promoção manual e reversão do RSI foi preservada. O script Windows cria e verifica a ACL protegida do avaliador. | Executar a prova de negação sob uma segunda identidade não administrativa, segregar corpus e avaliador, vincular a atestação independente à promoção e completar ablações pareadas. |
| 7. Produção | Inventário CycloneDX pré-build dos lockfiles com 403 componentes. O seletor local verifica RSA-PSS/SHA-256, pin de chave, hash e sequência, alterna slots e volta ao pacote anterior autenticado. | Launcher e instalador integrados ao seletor, canal assinado e custódia de chave, migrações e rollback de dados, retenção dos registros e validação nativa dedicada. |

## Evidências comparativas

| Caso | Referência | Resultado da candidata |
| --- | --- | --- |
| WEB simulado com confirmação do executor | `verified` com E2 | `observed` com E2, sem verificação independente |
| Arquivo UTF-8 de 5.001 caracteres | Prefixo de 5.000 caracteres tratado como suficiente | `partial`, E3 para o trecho e objetivo integral em aberto |
| Arquivo de 5.000 caracteres | Conferência do trecho | EOF e identidade confirmados, com E4 para o pedido explícito |
| Composição após interrupção | Retomada confinada ao workflow específico | FILE → CODE retomou a leitura conferida, criou artefato real e revalidou o resultado sem novo despacho |
| Efeito iniciado sem recibo | Regra específica do documento → planilha | O coordenador composto também impediu a repetição |
| Alternativas de leitura | Ordem fixa esgotou a quota de uma alternativa | A seleção simulada escolheu uma alternativa elegível e completou a fixture com a mesma quota |
| Recuperação do vault | Dois playbooks DATA empatados por termos | O ranking FTS5 elevou o playbook que descrevia SKU e saldo. As notas inelegíveis continuaram excluídas |
| Orçamento Ollama simulado | Modo estrito recusava chamadas locais sem limite | O livro de reservas registrou uma geração, 22 tokens liquidados e custo de API zero |
| Release adulterado | Sem seleção autenticada neste fluxo | Assinaturas e conteúdos adulterados recusados. Rollback aprovado mesmo com pacote ativo corrompido |

Na fixture FILE → CODE, o construtor CODE produziu e verificou um README sem executar o artefato. WEB → DATA usou um endpoint HTTP de loopback e conferência de células gravadas. As comparações de estratégia e provedor usaram transportes simulados. Essas medições sustentam as garantias específicas exercitadas e deixam a avaliação de competência com modelos reais em aberto.

## Arquitetura integrada

```mermaid
flowchart LR
    U[Pedido e escopo] --> G[Goal e plano validado]
    B[BrainStore, FTS5 e histórico] --> C[ContextPacket]
    C --> G
    G --> S[TaskSchedule]
    S --> R[RunContext e StepRuntime]
    R --> A[Autorização e reserva SQLite]
    A --> T[Ferramentas e provedores]
    T --> V[Verificação e Outcome]
    V --> L[Ledger, histórico, métricas e Lab]
    V --> M[Admissão de aprendizado]
    L --> Q[Reconciliação de checkpoint]
    Q --> S
```

## Arquivos, operação e riscos

| Área | Referência |
| --- | --- |
| Contratos modificados, baseline dos falsos sucessos e matriz inicial | [Objetivos e evidências](goal-evidence-runtime.md) |
| Orçamento persistente, FTS5 e primeira validação Qt | [Recuperação e validação nativa](runtime-recovery-budget-native.md) |
| Grafos compostos, SBOM e matriz consolidada de capacidades | [Entrega do runtime composto](composed-runtime-delivery.md) |
| Replanejamento semântico controlado, Ollama, sondagens nativas, ACL e releases | [Fronteiras de produção](runtime-release-hardening.md) |
| Inventário de dependências | [SBOM CycloneDX](creative-aix-sbom.cdx.json) |

O risco principal de execução continua nos pedidos abertos que ainda não passam pelo coordenador composto. A expansão deve conservar o escopo aprovado e bloquear tentativas após efeitos incertos. A habilitação de orçamento Ollama exige configuração explícita. Provedores sem uso verificável permanecem bloqueados no perfil estrito. O seletor de releases depende de uma pasta de confiança, pin distribuído por canal independente e operação autorizada. O laboratório ainda não comprovou isolamento de holdout com duas identidades reais.

A validação nativa Qt abriu o núcleo e registrou 10 capturas sem rotas ausentes nem erros no console. As sondagens locais confirmaram identidade de controle via UIA, um WAV SAPI com 65.381 amostras a 22.050 Hz e texto com limites detectados pelo OCR na imagem sintética. O teste do holdout confirmou apenas a provisão da ACL e leitura do avaliador. O smoke de releases usou chave efêmera e pacotes de teste.

## Reprodução e prontidão

```powershell
.venv/Scripts/python.exe app/scripts/check_release.py
.venv/Scripts/python.exe app/scripts/check_native_isolated.py
.venv/Scripts/python.exe app/scripts/check_native_components.py
.venv/Scripts/python.exe app/scripts/export_sbom.py "$env:TEMP/creative-aix-sbom.json"
Set-Location ui
npm run typecheck
npm test
npm run build:check
```

O gate completo em Windows pode exigir execução fora do sandbox de subprocessos. A rodada histórica limitada pelo sandbox expirou em um teste de CLI simulada. O mesmo teste e o gate completo passaram no ambiente apropriado. A avaliação nativa, a publicação de código e a certificação de produção têm critérios distintos. `PRODUCTION_READY` permanece falso.

A execução deste ciclo não usou inferência paga nem alterou credenciais. A produção ainda requer instância Windows e contas descartáveis dedicadas, autorização de inferência quando aplicável e uma cadeia de assinatura de distribuição aprovada.

## Verificação para publicação

Na verificação imediatamente anterior à publicação, a suíte offline completa passou em Windows e o digest das fontes permaneceu estável em `3d41b99ef0a1130af16e3b99918372abd6a8ccdf73e2376f70da29e9007bbc72`. O frontend passou no typecheck, nos 75 testes e na conferência do carimbo do build. CODE_READY e MAIN_READY foram aprovados. PRODUCTION_READY permanece falso.
