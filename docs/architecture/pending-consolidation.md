# Consolidação de recuperação e orçamento

Revisão de referência `a26dd2c`. Alterações locais anteriores preservadas. Este registro descreve o incremento posterior à recuperação de publicação de planilha.

O incremento seguinte de [leitura convencional](conventional-read-integration.md) integra pedidos com múltiplos TXT ao mesmo protocolo durável sem exigir sufixo especial. As pendências de planos abertos e gates externos descritas abaixo continuam aplicáveis.

A [integração de planejamento, observação e MCP](semantic-recovery-integration.md) registra o incremento posterior, seus consumidores ativos e os limites que ainda impedem declarar suporte generalista.

## Correções confirmadas

| Contrato | Falha anterior | Comportamento implementado | Verificação |
|---|---|---|---|
| Consumo de modelos | Tokens negativos, booleanos ou ausentes podiam reduzir reservas ou provocar erro na liquidação | Consumo malformado mantém a estimativa, marca uso desconhecido e bloqueia chamadas subsequentes, inclusive após reinício | `test_malformed_usage_keeps_reservation_after_restart` |
| Delegações | Uma delegação acima da cota podia pedir nova chamada com reserva zero na dimensão excedida | Admissão compara todas as dimensões acumuladas com o teto pai e filho | `test_child_overrun_blocks_new_calls_after_restart` |
| Configuração de cotas | Limites negativos, booleanos e não finitos eram aceitos pelo journal | Validação antes de criar o banco, com subtetos limitados pelo pai | `test_invalid_limits_are_rejected_before_creating_database` |
| Recuperação do grafo | Alternativas de escrita eram recusadas mesmo com falha comprovada antes do efeito | Adaptador confiável pode emitir `UnavailableBeforeEffect`. O ledger registra a ausência do efeito antes de persistir a escolha de uma alternativa aprovada. Cada nova tentativa de escrita recebe intenção própria | `test_pre_effect_write_failure_resumes_approved_alternative` |
| Conclusão durável | Queda depois de `document_completed`, antes do Histórico, tornava a retomada impossível | Revalida fonte, identidade, política, hash e células, devolvendo o mesmo artefato sem nova geração ou segundo registro terminal | `test_resume_preserves_extraction_and_verifies_goal` |
| Resultado terminal alterado | A recuperação terminal exige proteção contra mudanças posteriores | Rejeita artefato alterado e conserva seus bytes para inspeção | `test_completed_checkpoint_still_rejects_changed_artifact` |

Os chamadores ativos do orçamento são `Budget.settle`, os gateways existentes de `AIClient` e `RunContext.bind_budget_journal`. O Controller, `resumable_reads` e `document_workbook` usam `execute_graph`. O novo protocolo de alternativa de escrita tem validação de integração headless. A escolha de novas estratégias de escrita pelo Maestro convencional permanece pendente de integração e avaliação. A exceção anterior ao efeito é um contrato do adaptador confiável. Texto de modelo ou resultado textual de ferramenta não constitui essa prova.

## Estado das cinco frentes solicitadas

| Frente | Estado | Trabalho restante |
|---|---|---|
| Replanejamento | PARTIAL | Substituição semântica de subtarefas pendentes com cobertura do objetivo e verificadores por domínio. O ajuste de ordem e a escolha entre alternativas previamente registradas estão disponíveis |
| Retomada durável | VERIFIED para leitura TXT e contagem TXT → XLSX | O caminho convencional aberto do Controller ainda não serializa todos os adaptadores, entradas e recibos necessários a uma retomada geral |
| Orçamento | VERIFIED para os contratos SQLite e gateways já vinculados | MCP, CLI, voz ao vivo e serviços externos ainda precisam fornecer limites e consumo verificáveis para execução sob teto estrito |
| Holdout | BLOCKED para comprovação independente | Requer execução das sondagens NTFS sob duas contas reais distintas, atestação independente e vínculo à promoção. Gerar casos reservados pelo próprio implementador violaria a independência |
| Produção | PARTIAL | Pilotos com apps e contas descartáveis em Windows dedicado, áudio humano consentido, launcher/instalador integrado ao seletor, migração e rollback de dados, cadeia de assinatura aprovada |

## Reprodução

```powershell
$env:PYTHONPATH = 'app'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.venv/Scripts/python.exe -m unittest app.tests.test_persistent_budget app.tests.test_composed_runtime app.tests.test_document_workbook app.tests.test_model_providers -q
.venv/Scripts/python.exe app/scripts/check_native_isolated.py --workbook-recovery
.venv/Scripts/python.exe app/scripts/check_release.py
```

Os ensaios usam fixtures de engenharia. A avaliação de competência com inferência real, corpus reservado e medições de produção permanece pendente. A primeira execução dos testes compostos no sandbox recusou o socket HTTP local com WinError 10013. A repetição com permissão para a fixture local aprovou 48 testes. Os testes adicionais de documento e orçamento aprovaram 17 casos.

A comparação executou `Budget` do HEAD e da candidata com a mesma configuração e metadados de consumo negativo. A baseline liquidou a reserva para `tokens=-1` sem parada. A candidata manteve `tokens=544` e registrou `uso do provedor desconhecido`. O comportamento foi medido com consumo sintético, sem inferência.

## Riscos residuais

O gate final, executado sem o ensaio Qt concorrente e com fontes congeladas, aprovou `CODE_READY` e `MAIN_READY`. Regressões em 289,48 s e smoke em 26,06 s. Dependências, compilação, vault e whitespace passaram. O resultado sanitizado está em [pending-consolidation-gate.json](pending-consolidation-gate.json). `PRODUCTION_READY` permanece falso. O resultado anterior e a falha do ensaio nativo estão mantidos abaixo para rastreabilidade.

O primeiro gate desta rodada executou 915 testes e encontrou um timeout de 60 s em `test_closing_the_window_ends_the_process_even_with_a_stuck_thread`. Houve alterações de fonte durante esse gate, portanto seu digest também não qualifica a árvore final. A reprodução isolada do fechamento encerrou com código zero em 46,72 s, com `closing` e `exec returned 0`. A disputa de recursos com o Qt concorrente é hipótese. O ensaio nativo da planilha concluiu a tarefa, registrou dez capturas sem erros de console e excedeu o prazo ao encerrar. O timeout permanece registrado como falha do ensaio completo.

O protocolo do grafo depende de adaptadores confiáveis declararem corretamente uma falha anterior ao efeito. Exceção genérica ou resultado incerto mantém o bloqueio após a intenção. A recuperação terminal da planilha exige o recibo novo. A reconciliação continua sujeita à janela de troca concorrente de caminhos documentada no relatório anterior. Não há comprovação de isolamento de avaliação, orçamento universal ou prontidão de produção nesta rodada.
