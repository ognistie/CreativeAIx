# Planejamento, observadores de efeitos e orçamento MCP

O incremento altera os contratos existentes de Controller, RunContext, execute_graph e MCP local. Preserva as alterações locais anteriores e as restrições de chamadas pagas e publicação.

## Implementação e consumidores

| Contrato | Consumidor e comportamento | Evidência |
|---|---|---|
| Novo plano semântico antes do efeito | O Controller solicita outro plano ao mesmo especialista quando a primeira resposta apresenta falha de decodificação e nenhum passo. Mantém pedido, agente e parâmetros. A resposta percorre novamente a validação normal de passos, políticas e cobertura | `test_semantic_replanning_uses_same_agent_before_effect` usa o Controller e confirma a segunda chamada com o mesmo payload |
| Limites do replanejamento | RunContext verifica disponibilidade do nó, cancelamento, prazo, orçamento e limite de duas recuperações. Falha de política ou plano com passos não entra nesse caminho | Guardas de `replan_pending`, execução no escopo de orçamento existente do Controller |
| Observação de efeito incerto | Stage permite registrar observador confiável. open_graph reconcilia predecessores, reserva uma ação, observa o estado externo e exige recibo aceito pelo reconciliador antes de registrar o resultado. A operação original permanece sem novo despacho | `test_registered_observer_recovers_effect_without_repeating_write` publica arquivo real, interrompe após o efeito e recupera por hash. Uma adulteração posterior é rejeitada |
| Ausência de observador | Intenção sem recibo continua bloqueando repetição | `test_uncertain_write_never_repeats_after_restart` |
| Orçamento MCP local | `mcp_server.call_tool` verifica cancelamento e prazo, exige journal quando existe orçamento estrito, reserva ação antes do trabalho e confere o prazo ao retornar | `test_mcp_reserves_shared_actions_before_dispatch_and_after_restart` reabre SQLite e confirma um único despacho |
| Tarifas externas | provider_registry recusa valores booleanos, infinitos e NaN no preço configurado | Validação determinística antes de consumir a tarifa |

## Escopo comprovado e limites

O replanejamento semântico cobre falhas de formato antes de qualquer efeito, com transporte substituído no teste. A substituição estrutural arbitrária de subtarefas a partir de evidências semânticas permanece fora desse contrato. A proposta continua limitada ao mesmo especialista e é sujeita às políticas existentes. A segunda proposta não comprova por si só melhoria de competência.

O incremento seguinte adiciona um patch de subtarefa com os campos `node` e `task`. Quando `execution.model_replan` está ativo, com orçamento monetário, prazo e egress permitido, o Maestro pode propor outra formulação para o nó pendente após falha de decodificação. O Controller valida ID e forma, conserva agente, parâmetros, dependências e pedido original e entrega a formulação ao mesmo especialista. A proposta de passos continua atravessando a validação anterior ao despacho. O teste `test_pending_subtask_replacement_preserves_original_request` percorreu o Controller com proposta simulada e passou. Este patch altera a formulação do nó. Ele não adiciona, remove ou reconecta nós do DAG e não habilita observadores WEB/DESKTOP ou gateways sem contrato de consumo verificável.

O gate posterior ao patch aprovou `CODE_READY` e `MAIN_READY`, com regressões em 275,34 s e smoke em 23,88 s. Dependências, compilação, vault e whitespace passaram. A evidência dessa árvore está em [subtask-patch-gate.json](subtask-patch-gate.json). Esse resultado de engenharia não encerra as três frentes generalistas solicitadas.

O protocolo de observadores é reutilizável por domínio. A integração de recuperação de efeito foi demonstrada no runtime headless com arquivo real. WEB, DESKTOP, CLIs e MCP externo precisam de observadores específicos de identidade, recurso e pós-condição antes de serem habilitados para retomada. O observador é código confiável registrado pela aplicação, sem execução de código proposto pelo modelo.

O orçamento MCP cobre o servidor local de leitura já utilizado por Chat e Lab. CLIs, MCP remoto e provedores sem teto verificável continuam recusados sob orçamento estrito. O incremento não lhes atribui consumo fictício, tarifa zero ou suporte contábil universal. Inferência real e validação de faturamento permanecem dependentes de autorização e contratos dos gateways.

## Validação

Dois testes focados de Controller e observação passaram. A suíte de integração de runtime composto, MCP e integridade de objetivo passou 23 testes. Os artefatos utilizados são fixtures de engenharia, sem chamadas pagas ou acesso a contas pessoais.

O gate final com fontes congeladas aprovou `CODE_READY` e `MAIN_READY`. Regressões em 273,64 s, smoke em 20,42 s, dependências, compilação, vault e whitespace aprovados. O MCP integra agora o digest de fontes e a compilação explícita. O [resultado sanitizado](semantic-recovery-gate.json) registra estabilidade das fontes e `PRODUCTION_READY=false`. A execução anterior passou testes, mas perdeu validade por alteração do próprio gate durante a rodada. A repetição que havia sido bloqueada pelo limite da revisão automática foi concluída nesta retomada.

```powershell
$env:PYTHONPATH = 'app'
.venv/Scripts/python.exe -m unittest app.tests.test_task_ledger.ControllerIntegration.test_semantic_replanning_uses_same_agent_before_effect app.tests.test_composed_runtime app.tests.test_mcp_server app.tests.test_goal_integrity -q
.venv/Scripts/python.exe app/scripts/check_release.py
```
