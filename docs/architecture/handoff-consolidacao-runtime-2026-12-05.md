# Creative AIx — Handoff da consolidação do runtime

Data: 05/12/2026. Base Git observada: `9419ba8`. O checkout contém 197 entradas em `git status --short`, incluindo trabalho anterior. Os quatro arquivos das correções mais recentes aparecem como não rastreados. Preserve a árvore inteira ao transferir o trabalho. Um checkout limpo desse commit não reproduz a candidata.

## Escopo e estado

O pedido foi concluir cinco frentes: verificadores para 20 ações, recuperação de efeitos mais abrangente, CLI conversacional, corpus independente e qualificação real de produção. Houve uma entrega ampla de consolidação seguida de três correções locais. As cinco frentes continuam abertas. Este documento distingue os resultados da candidata congelada das alterações posteriores.

Leia primeiro o [guia da arquitetura](overview.md) e o [relatório completo de consolidação](consolidation-runtime-v2-2026-12-04.md). O relatório contém o mapa de arquivos, a matriz de aceitação, as decisões, os experimentos e as limitações. Siga o AGENTS.md do checkout e preserve as permissões existentes.

## O que já foi entregue

| Frente | Implementação e pontos de entrada |
| --- | --- |
| Replanejamento durável | `app/core/composed_runtime.py` persiste e reaplica patches de grafo no fluxo headless. Preserva etapas concluídas e exige prova de falha anterior ao efeito. O controller desktop ainda usa seu próprio contrato de retomada convencional. |
| Reconciliação de efeitos | `app/core/effect_observation.py` observa alvos browser e Windows. `app/core/conventional_resume.py` permite reconciliação supervisionada para ações nativas compatíveis em nós de uma única ação. |
| Artefatos e verificação | `app/core/artifact_export.py` registra a identidade da alocação antes da escrita e usa o recibo na reconciliação. `app/core/verification.py` verifica reversão de projeto por manifesto e conteúdo, integrado ao RunContext. |
| Contexto e memória | `app/core/context_manager.py` reidrata arquivos verificados com limites e proveniência. Brain, leitores de memória e MCP passaram a aplicar filtros de escopo e validade nos caminhos descritos no relatório anterior. |
| CLI | `app/scripts/harness_cli.py` e `app/core/headless.py` executam planos declarativos, pedidos explícitos offline e planejamento opcional sob orçamento. A retomada usa ledger e pedidos persistidos. |
| RSI e avaliação | Lab e RSI recuperam decisões interrompidas sob supervisão. `app/core/independent_evaluation.py` verifica atestação RSA-PSS vinculada à candidata e ao protocolo antes da promoção científica. |
| Distribuição | Slots autenticados, inventário de pacote, migração, verificação de saúde e rollback passaram em pacotes descartáveis com chaves efêmeras. Setup e launcher foram ligados ao caminho gerenciado. |

## Alterações posteriores aos gates completos

1. **Retomada da CLI.** `harness_cli.py` rejeita combinar `--resume` com plano JSON ou outro `--goal`. A retomada pelo pedido persistido verifica a sessão. `app/tests/test_cli_goal.py` ganhou uma regressão. Cinco testes da suíte passaram.
2. **Modo interativo offline.** `--interactive` aceita pedidos sequenciais na mesma sessão, `/retomar <id>` e `/sair`. Cada pedido passa pelo fluxo normal da CLI. A sessão identifica o escopo e ainda não fornece memória conversacional. Cinco testes da suíte passaram novamente e a saída via `/sair` foi verificada em subprocesso. O modo interativo ainda precisa de um teste de vários turnos com resultados reais.
3. **Falso positivo na reconciliação UIA.** `effect_observation.py` lê o valor inicial do campo e deixa de persistir um alvo de reconciliação se o texto esperado já estava presente. Essa decisão torna a recuperação conservadora em edições idempotentes. `app/tests/test_effect_observation.py` cobre o caso. Seis testes de observação passaram após a inclusão da regressão. Três testes de reconciliação passaram após a correção de código.

## Evidências e reprodução

A candidata congelada anterior passou em 1.262 testes Python, 77 testes React, typecheck, build, CODE_READY e MAIN_READY. Chromium real foi testado em perfil descartável com HTML local e bloqueio do tráfego externo da fixture. Qt validou retomada e entrega de artefato. A comparação pareada de recuperação obteve 0/4 na baseline e 4/4 na candidata em casos sintéticos de falha anterior ao efeito, com controle de cancelamento seguro. Esse experimento mede o mecanismo de recuperação em condições controladas.

- [Qualificação local anterior](../research/consolidation-v2/acceptance/qualification.json)
- [Gate da candidata congelada](../research/consolidation-v2/acceptance/gate.json)
- [Manifesto de 627 arquivos do snapshot anterior](../research/consolidation-v2/acceptance-sources.json)
- [Inventário gerado de agentes e ações](agent-inventory.md)

Os resultados acima pertencem ao digest `2335d93dc6ef69596c10fde0ef12b2dc91b834c527f710e481ab2c7af0b4962e`. O checkout posterior recebeu apenas as verificações focadas indicadas nesta entrega. Rode os gates completos novamente antes de usar a aprovação como evidência da versão atual.

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
.venv/Scripts/python.exe -m unittest discover -s app/tests -p test_cli_goal.py
.venv/Scripts/python.exe -m unittest discover -s app/tests -p test_effect_observation.py
.venv/Scripts/python.exe -m unittest discover -s app/tests -p test_observed_reconciliation.py
.venv/Scripts/python.exe app/scripts/qualify_runtime.py --native --output DIRETORIO_NOVO
```

## Trabalho restante e critérios de conclusão

| Frente | O que falta e evidência exigida |
| --- | --- |
| 20 ações sem verificador específico | Partir do inventário gerado. Integrar pós-condições por ação aos caminhos reais. Para cliques, atalhos e delegações, identificar o recurso e o resultado esperado. Cobrir alvo errado, ausência de mudança e estado desconhecido. Atualizar a contagem só quando houver evidência do host fora do handler. |
| Recuperação de múltiplos efeitos | Persistir progresso e recibos de cada efeito dentro de um nó. Recuperar somente o trecho pendente. Cobrir interrupção antes, durante e depois do efeito, preservação do prefixo concluído, cancelamento e duas tentativas concorrentes. Efeitos remotos sem uma consulta confiável permanecem sob revisão. |
| CLI conversacional | Persistir contexto por sessão e resolver referências a resultados prévios com proveniência. Testar pedidos compostos, isolamento entre sessões, retomada e resposta útil no terminal. A qualidade de planejamento aberto exige execução com modelo disponível e autorizado. |
| Corpus independente | Completar o corpus representativo de 250 tarefas planejado. Separar desenvolvimento e holdout por custódia real. Demonstrar acesso do avaliador e bloqueio do autor com identidades distintas. Vincular o atestado autenticado à versão, ao protocolo e aos resultados observados. Fixtures e testes de assinatura permanecem evidências de engenharia. |
| Qualificação real de produção | Validar o pacote final com assinatura aprovada. Exercitar instalação, migração e rollback com dados representativos. Executar ensaios ponta a ponta de voz, interrupção, visão, foco, pilotos e contas de teste. Registrar o ambiente e medir funcionalidade, latência, recuperação e falhas. |

As três primeiras frentes admitem trabalho imediato no checkout. O protocolo e as verificações locais do corpus e da distribuição também podem avançar. O usuário informou que ainda não dispõe de VM Windows dedicada, duas contas não administrativas separadas ou cadeia de assinatura de distribuição aprovada. Use ambiente descartável para os ensaios locais e mantenha a qualificação externa separada.

## Restrições para continuidade

O usuário autorizou Playwright e Chromium de teste. Use perfil descartável, sem contas pessoais. Continuam fora do escopo chamadas pagas, novas instalações ou downloads sem autorização, alterações de credenciais, mudanças administrativas, commit e push. Evite ler logs ou histórico pessoais sem permissão. O trabalho registrado aqui não gerou commit ou push.
