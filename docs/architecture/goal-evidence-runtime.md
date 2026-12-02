# Creative AIx — Objetivos, evidências e coordenação

## Baseline

O trabalho partiu do checkout completo sobre `5685089b0e1fd50a1bb105435fd1757ea682a01c`, com digest `b0b93e3f3dc18f36214edd5087311a2aaa713423fdd34bc1efd2b6f81c6a747c` antes das alterações. O diagnóstico em `CreativeAIx_Deep_System_Assessment.md` descreve a árvore local de referência.

| Caso | Baseline medida | Candidata medida |
| --- | --- | --- |
| Leitura Web com resposta simulada do executor | E2, `verified`, agregado verificado | E2, `observed`, agregado sem conferência independente |
| Arquivo UTF-8 de 5.001 caracteres | E3, `verified`, agregado verificado | E3 no trecho, `partial`, agregado sem objetivo comprovado |
| Arquivo UTF-8 de 5.000 caracteres com caminho absoluto no pedido | Conferência do trecho | EOF, estabilidade e identidade confirmados, E4 no resultado do pedido |

A fronteira Web usa uma resposta simulada. Os testes FILE usam arquivos temporários reais. São provas determinísticas de comportamento. A validação de inferência real e de sessões nativas segue pendente.

## Arquitetura implementada

```mermaid
flowchart TD
  U[Pedido original] --> R[RunContext e Goal]
  R --> P[Validação do plano e TaskSchedule]
  P --> A[Política existente e StepRuntime]
  A --> V[Verificação independente por ação]
  V --> O[Resultado agregado e critérios do pedido]
  O --> L[Ledger, histórico, interface, métricas e Lab]
  O --> M[Admissão de aprendizado com E4]
  P --> C[Contexto dos predecessores declarados]
```

- `goal.py` captura os critérios em um contrato imutável. O verificador comprova leitura integral com caminho absoluto explícito e o fluxo delimitado documento → planilha. Pedidos abertos preservam a intenção original e podem obter E3 por ação.
- `run_context.py`, `verification.py` e `step_runtime.py` distinguem confirmação, conferência, resultado parcial e prova do objetivo. Uma leitura parcial mantém E3 para o trecho, sinaliza a falta de completude e impede o consumo do trecho como documento integral por outra etapa. O hash local da evidência vincula o resultado à execução corrente.
- `controller.py`, `task_ledger.py`, `bridge_core.py`, `HistoryView.tsx`, `quality_metrics.py`, `brain.py` e `lab.py` transportam os níveis, a completude quando conhecida e o resultado do objetivo. Dados históricos sem nível explícito perdem o indicador de conferência.
- `learned_plans.py`, `memory_agent.py`, `workflow_store.py` e `suggestions.py` deixam de aceitar sucesso operacional como prova de uma rota reutilizável. A promoção automática exige execução atual com objetivo comprovado e plano correspondente. A revisão do armazenamento de rotas impede reutilização automática de entradas anteriores. Registros episódicos e lições de falhas permanecem disponíveis.
- `task_schedule.py`, `plan_schema.py`, `plan_validator.py` e `context_manager.py` aceitam junções ordenadas. `depends_on` preserva a origem primária para contratos existentes. `requires` declara os demais predecessores. A interpolação usa somente dependências declaradas e passa uma vez pelo texto. Invalidar uma etapa bloqueia seus descendentes e mantém o histórico sem repetir efeitos.

## Matriz de capacidade

| Frente | Estado após este incremento | Limite ou pendência |
| --- | --- | --- |
| Maestro e Controller | Resultado tipado no caminho desktop | Coordenação geral ainda distribuída |
| Scheduler | Junções integradas e validadas | Admissão concorrente e grafo durável geral |
| Replanejamento | Recuperação existente por ação preservada | Estratégia geral para substituir subtarefas pendentes |
| FILE → DATA | Fluxo delimitado preservado | FILE → CODE e WEB → DATA no mesmo coordenador persistente |
| Verificação de objetivo | Critérios explícitos de leitura e planilha | Critérios verificáveis de pedidos abertos e consistência de evidência em todos os consumidores nativos |
| CODE e DATA | Conferências existentes de artefato e células | Semântica aberta e validação de fórmulas |
| FILE | Fidelidade, limite e EOF diferenciados | Leitura incremental integral de arquivos grandes |
| WEB e DESKTOP | Confirmação do executor registrada em E2 | Prova independente de identidade, estado de conta e pós-condição |
| EXTCODE e MCP | Contratos existentes preservados | Verificação do efeito delegado e testes de integração isolados |
| Conversação | Estado de execução disponível para histórico | Avaliações PT-BR e continuidade fundamentada em escala |
| Voz e Vision | Integrações existentes | Validação Windows dedicada com contas fictícias |
| Busca e memória | Rotas legadas fora da reutilização automática | Seleção unificada com FTS5, Obsidian e privacidade |
| Embeddings e conflitos | Sem mudança | Integração local opcional e avaliação pareada |
| Aprendizado e Research Lab | E4 para promoção de rotas, E3 para passos | Cobertura E4 por domínio, holdout independente e comparação com modelos reais |

## Gates e limites externos

O grafo aceita dependências múltiplas e conserva o controle de autorização por ação. Checkpoints, leases e reservas existentes permanecem delimitados aos fluxos que já os usam. Orçamento hierárquico persistente, produção, SBOM, atualizações autenticadas, profiling de Qt e validação nativa ainda exigem trabalho próprio. O requisito de produção continua em aberto.

Reproduza as regressões em PowerShell a partir da raiz.

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
.venv/Scripts/python.exe -m unittest app.tests.test_goal_integrity app.tests.test_task_ledger
.venv/Scripts/python.exe app/scripts/check_release.py
```

## Resultado final da validação

O gate completo executou 880 testes Python e retornou `CODE_READY=True`, `MAIN_READY=True` e `PRODUCTION_READY=False`. O digest das fontes permaneceu estável em `65aa6c275ee297bff4759642d86245ffef12ea0d6f75cd9a1fff95df10e6b672`. A rodada dentro do sandbox atingiu o limite de tempo no teste de subprocesso simulado. O teste isolado e o gate completo passaram fora do sandbox. A interface passou no typecheck, em 75 testes, no build e na verificação do carimbo.
