# Creative AIx · Evidência de execução e recuperação contextual

## Estado inicial

Checkout na revisão `5685089b0e1fd50a1bb105435fd1757ea682a01c`, com a candidata local anterior descrita em [engineering-evolution-5685089.md](engineering-evolution-5685089.md). Essa é a baseline operacional desta rodada, com 864 casos Python descobertos, 75 testes React e os dois gates locais aprovados. Os arquivos e artefatos modificados na rodada anterior foram preservados. Ambiente Windows, Python 3.11.9.

## Entregas

| Caminho | Alteração | Evidência e limites |
| --- | --- | --- |
| `verification.py`, `run_context.py`, `step_runtime.py`, `task_ledger.py` | O runtime atribui E0 quando não há sucesso demonstrado, E1 para sucesso operacional, E2 para confirmação do executor e E3 para conferência independente da pós-condição. O ledger mantém o nível sem reclassificar eventos antigos. | `test_evidence_levels_at_runtime_boundary` cobre sucesso, confirmação do executor, tentativa de forjar evidência, resultado parcial e falso sucesso. Presença do destino e ausência da origem numa movimentação ainda valem E2, porque essas condições não provam a identidade nem o conteúdo. |
| `controller.py`, `learned_plans.py` | Memória de rotas e promoção de novos planos exigem E3 em todos os passos substantivos. O indicador legado de verificação da interface permanece compatível. A revisão dos planos aprendidos mudou para impedir reaproveitamento automático dos moldes anteriores. | `test_production_requires_verified_distinct_executions` rejeita E2 e exige execuções distintas em E3. Casos que antes aprendiam a partir da confirmação de WEB/DESKTOP deixam de promover até terem verificador independente. Entradas históricas de roteamento, distintas dos planos aprendidos, ainda precisam de revisão específica. |
| `lab.py` | O avaliador FILE anota E4 quando todos os critérios explícitos do caso passam, sem recusa ou falha de ferramenta. | Execução sintética do conjunto `arquivos-basico` obteve E4 em quatro casos. O nível descreve o objetivo do caso de fixture. Ele não comprova inferência real ou objetivo aberto do produto. |
| `verification.py` | A conferência DATA distingue booleanos de números em células reabertas. | A checagem de células não recalcula fórmulas nem verifica critérios de negócio abertos. Permanecem as conferências de conteúdo de CODE do incremento anterior. |
| `context_engine.py`, `chat_agent.py` | O modo opt-in existente reaproveita um índice de pedidos e respostas, com ranking ponderado e proveniência. A recuperação automática e a ferramenta de consulta compartilham índice e limite de 4.096 bytes de JSON por resultado. O limite de entrada por tokens existente continua aplicado quando configurado. | A atualização de um turno substitui os termos antigos. O índice vive apenas durante o pedido. O conteúdo continua citado como dado, com o bloqueio existente de busca remota depois da leitura. O default segue desligado. |

## Comparação offline

O teste pareado de verificação exercita o caminho `RunContext.execute_step → verified_success → LearnedPlans`. Uma confirmação do executor sem verificador era elegível para aprendizado, mas agora termina em E2 e é rejeitada. Uma pós-condição conferida continua elegível em E3. Um falso sucesso continua bloqueado mesmo quando a revisão do agente devolveria sucesso.

Na comparação direta, a função da baseline carregada com `git show 5685089:app/core/step_runtime.py` admitiu ambos os registros sintéticos com `verified=True`. A candidata recusou E2 e aceitou E3 sob o limiar usado no aprendizado. Foram aprovados 74 testes focados e 17 testes existentes de runtime e recuperação, incluindo retomada de leitura e reconciliação de cópia. A primeira rodada focada encontrou uma incompatibilidade com a compactação de tokens. O índice passou a retornar uma lista de turnos para que o ChatAgent preserve a compactação existente. A primeira execução do gate passou nas etapas, mas perdeu validade porque a revisão dos planos e o teste DATA mudaram durante a validação.

Para contexto, quatro turnos sintéticos continham PostgreSQL somente na resposta do turno 1, orçamento no pedido do turno 2, backup no pedido do turno 3 e SQLite somente na resposta do turno 4. Ambos os algoritmos rodaram sobre os mesmos turnos, sem modelo.

| Consulta | Esperado | Baseline | Candidata |
| --- | --- | --- | --- |
| PostgreSQL | 1 | ∅ | 1 |
| Detalhe a verba | 2 | 2 | 2 |
| status do resguardo | 3 | 3 | 3 |
| ambiente principal SQLite | 4 | ∅ | 4, 3 |
| Redis | ∅ | ∅ | ∅ |

Primeiro resultado correto em 2/4 consultas com resposta esperada na baseline, contra 4/4 na candidata. Uma consulta recuperou segundo resultado irrelevante. Os resultados serializados ocuparam de 2 a 318 bytes; o limite é testado separadamente com orçamento de 10 bytes. Esta amostra demonstra recuperação lexical de respostas, sem medir qualidade do modelo, contradições, embeddings, custo ou latência de inferência.

## Gates

| Gate | Estado e evidência |
| --- | --- |
| G0 | Parcial. Baseline e comparação determinística registradas. Falta perfil nativo de tempo e recursos. |
| G1 | Parcial. Níveis em runtime/ledger e limiar de aprendizado exercitados. WEB/DESKTOP ainda precisam de verificadores independentes de alvos e efeitos. |
| G2 | Parcial. Runtime de passo compartilhado preservado. O Controller ainda coordena o grafo completo. A recuperação existente cobre leituras e reconciliação delimitada de cópias. FILE → DATA com retomada em dois canais continua pendente. |
| G3 | Parcial. Sem nova avaliação de competência dos agentes ou corpus de intenção PT-BR. |
| G4 | Parcial. Mudança de contexto no ChatAgent integrada e exercitada com transporte simulado. Reload integral e áudio nativo pendentes. |
| G5 | Parcial. Busca de turnos com índice incremental em memória e orçamento demonstrada. Faltam índice persistente, conjunto de avaliação independente, contradições, notas autorizadas e backend de embeddings. |
| G6 | Bloqueado para inferência externa. Reserva hierárquica e reconciliação entre provedores ainda requerem implementação. |
| G7 | Bloqueado para certificação nativa. Faltam fixtures de conclusão do BrowserPilot e provas de identidade em VM. |
| G8 | Parcial. Observatório preservado. Falta profiling de desempenho nativo. |
| G9 | Parcial. Lab distingue critério de objetivo em FILE. Faltam transações duráveis, autoridade de atestação separada e holdout protegido pelo SO. |
| G10 | Bloqueado para produção. Faltam testes de instalação/migração, assinatura, isolamento e beta supervisionado. |

O proprietário pode disponibilizar VM Windows com contas e documentos de teste, ambiente separado para o avaliador, modelo local previamente autorizado ou orçamento explícito para inferência remota e infraestrutura de assinatura. A retomada composta, os verificadores por domínio e o corpus de desenvolvimento são trabalho de checkout e podem avançar em fixtures.

## Reprodução

O gate final aprovou dependências, compilação, regressões (140,59 s), smoke offline (14,67 s), vault e whitespace. `CODE_READY=True`, `MAIN_READY=True`, `PRODUCTION_READY=False`. Digest estável `c328233a75e967b9ccdd488a88315452a763c52868e8690494ede0a353c0c7cb`. Typecheck, 75 testes React, carimbo do build e contratos gerados também aprovados.

```powershell
$env:PYTHONPATH='app'
.\.venv\Scripts\python.exe -m unittest tests.test_independent_verification tests.test_learned_plans tests.test_phase_four_completion tests.test_lab tests.test_rsi_lab
.\.venv\Scripts\python.exe -m unittest tests.test_phase_five_recovery tests.test_phase_five_runtime tests.test_harness_phase_two
.\.venv\Scripts\python.exe app/scripts/check_release.py --code-only --output "$env:TEMP/creativeaix-capability-check.json"
git diff --check
```

Com `PYTHONPATH=app`, reproduza a comparação lexical pelo interpretador do projeto:

```python
from core.context_engine import ConversationIndex, RememberedTurn, retrieve

turns = [
    RememberedTurn(1, "Como vai o projeto?", "O repositório usa PostgreSQL."),
    RememberedTurn(2, "Qual o orçamento?", "O limite é de 300 reais."),
    RememberedTurn(3, "Qual o status do backup?", "Foi feito para o ambiente de testes."),
    RememberedTurn(4, "Revisar decisão", "Depois da revisão, migrar o ambiente principal para SQLite."),
]
index = ConversationIndex(turns)
for query in ("PostgreSQL", "Detalhe a verba", "status do resguardo", "ambiente principal SQLite", "Redis"):
    print(query, [turn.turn for turn in retrieve(turns, query)], [turn.turn for turn in index.select(query)])
```

Sem alterações de configuração, credenciais ou UI, sem inferência paga, commit ou push. A candidata desta rodada inclui as mudanças locais da candidata anterior.
