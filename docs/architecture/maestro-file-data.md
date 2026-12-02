# Maestro · Documento para planilha

## Capacidade entregue

O Desktop e a CLI executam o mesmo objetivo determinístico: ler um documento de texto indicado pela pessoa, contar linhas e palavras, criar uma planilha Excel e conferir o resultado. O domínio validado é um arquivo local UTF-8 de até 4.999 bytes. A tabela final tem uma aba `Resumo` e as colunas `Linhas` e `Palavras`. O destino normal do builder continua sendo a pasta de artefatos em Documentos/AI Farm Agent.

No Desktop, digite `/planilha-documento "C:\dados\nota.txt"`. A revisão de plano configurada continua valendo. Pular qualquer subtarefa impede a escrita. A interface apresenta o identificador do checkpoint e devolve o caminho do artefato. Para retomar na mesma conversa, acrescente `--retomar doc-...`. O comando é exclusivamente digitado.

Na CLI, use `.\.venv\Scripts\python.exe app/scripts/document_workbook.py "C:\dados\nota.txt"`. Para retomar, repita o comando com `--retomar doc-...`. O identificador é emitido antes da extração. Retomadas requerem o mesmo canal/escopo, arquivo e registro. Uma tarefa concluída recusa nova publicação pelo mesmo identificador.

## Caminho de execução e recuperação

`app/core/document_workbook.py` coordena o grafo FILE → DATA com RunContext, TaskSchedule, StepRuntime, os verificadores existentes e o TaskLedger. O Controller adapta o comando e chama esse núcleo depois da revisão do plano. A CLI chama o mesmo núcleo. O planejamento delimita os dois passos; a ação de DATA depende de FILE. A extração usa o leitor FILE real, e a publicação usa o builder DATA real. A conferência valida as células contra o manifesto e as contagens contra o documento. Um resultado divergente depois da publicação exige inspeção.

O journal grava a vinculação do objetivo, a identidade e o hash da origem, as contagens e a intenção de publicação. O lease exclusivo é mantido durante a operação. Após interrupção no checkpoint FILE, uma instância nova confere escopo, identidade e conteúdo antes de reutilizar as contagens. A origem é relida para validação. O teste proíbe chamar novamente o handler de extração. Uma intenção de publicação sem resultado confirmado bloqueia a retomada automática. Cada processo deve respeitar o mesmo journal. Um novo pedido sem o identificador inicia outra tarefa.

## Baseline

HEAD publicado `5685089b0e1fd50a1bb105435fd1757ea682a01c`. A baseline operacional já incluía os incrementos locais de Lab, reconexão, E0–E4, aprendizado e índice de conversas descritos em [Capability Completion](capability-completion.md). Digest anterior `c328233a75e967b9ccdd488a88315452a763c52868e8690494ede0a353c0c7cb`. Python 3.11.9, Node 24.21.0, Windows. Configurações e locks preservados.

O primeiro snapshot foi criado antes das edições. O diretório temporário do sandbox deixou de estar disponível para outros processos. Foi preservada uma reconstrução integral dos arquivos do projeto em `app/reports/engineering-baselines/c328233a.zip` (local, ignorado pelo Git). O digest de fontes da reconstrução coincidiu com o digest publicado no relatório anterior, e o ZIP passou pela verificação de CRC. SHA-256 do arquivo: `be2eda4461c76c347f009a87d3f8e9629c601546fc2eb7ad72d23e373787997d`. O digest do gate cobre as fontes e configurações selecionadas pelo script. Não representa equivalência de todo o estado da máquina.

## Evidência

| Cenário | Baseline operacional | Resultado da candidata |
| --- | --- | --- |
| Mesmo pedido no Desktop e na CLI | CLI retomava um lote FILE de leitura. Não existia o objetivo compartilhado de criação da planilha. | Controller real com dependências de UI simuladas e CLI real usaram o mesmo coordenador e gravaram arquivos XLSX em pastas temporárias. |
| Interrupção após a leitura | Sem retomada de FILE para DATA. | Interrupção no checkpoint, novo TaskLedger, extração proibida pelo teste e finalização com os valores esperados. |
| Origem alterada durante a pausa | Sem contrato composto. | Retomada recusada antes de criar a planilha. |
| Falha de disco antes do efeito | Sem contrato composto. | A escrita de `document_publish_intent` lançou `LedgerUnavailable`. Foram observados zero XLSX. Com o armazenamento disponível, a retomada deu E4 e exatamente um XLSX. |
| Queda após escrita do XLSX | Sem contrato composto. | Criação real seguida de exceção antes de registrar conclusão. A retomada foi recusada e restou exatamente um XLSX. |
| Reinício do processo | Sem caminho composto. | Em três subprocessos Windows, o primeiro encerrou com código 23 depois do checkpoint, o segundo concluiu com código 0 e o terceiro recusou repetição com código 1. A única planilha continha 2 linhas e 3 palavras para a entrada sintética. |

Os testes de regressão ficam em `app/tests/test_document_workbook.py` e `ControllerChatTests.test_explicit_document_workbook_runs_offline`. Reprodução a partir da raiz:

```powershell
$env:PYTHONPATH='app'
.\.venv\Scripts\python.exe -m unittest tests.test_document_workbook tests.test_chat_agent.ControllerChatTests.test_explicit_document_workbook_runs_offline
.\.venv\Scripts\python.exe app/scripts/check_release.py --code-only
```

## Estado dos gates

Digest estável da candidata `63cc1d2f8987941f23db5dfa913ae4fe06113ebe39e2837e032eb18de8093442`. Gate offline completo com dependências, compilação, regressões (173,41 s), smoke (18,14 s), vault e whitespace aprovados. `CODE_READY=True`, `MAIN_READY=True`, `PRODUCTION_READY=False`. Os cinco testes focados passaram, além do typecheck, dos 75 testes React e da conferência do build.

| Gate | Estado | Escopo demonstrado e pendência |
| --- | --- | --- |
| G0 | Parcial | Snapshot local, digest e ambiente registrados. Sem perfil de hardware ou inferência. |
| G1 | Parcial | Escopo, autorização de domínio, E3 e intenção antes da publicação. Sem isolamento de processos hostis com a mesma identidade. |
| G2 | Verificado para este objetivo | Dois canais, grafo, checkpoint, retomada, artefato e critérios finais exercitados. Demais fluxos seguem no Controller. Pendem replanejamento generalista, orçamento hierárquico persistente e integração com o Context Engine. |
| G3 | Parcial | FILE e DATA integrados no caminho determinístico. Sem avaliação representativa dos demais agentes. |
| G4 | Parcial | Entrada digitada, revisão e resposta pelo Controller. A GUI física e o canal de voz não foram operados. |
| G5 | Parcial | ConversationIndex anterior preservado. Faltam índice persistente do Segundo Cérebro, embeddings e corpus independente. |
| G6 | Parcial | Sem chamadas a modelos. Orçamento geral entre provedores e delegações continua pendente. |
| G7 | Bloqueado para certificação | Requer VM e contas de teste dedicadas para BrowserPilot e Desktop. |
| G8 | Parcial | Observatório preservado. Sem medição comparativa de desempenho nativo. |
| G9 | Parcial | Integridade do Lab e limiar E3 preservados. A rota fixa dispensa treino de novos planos. Faltam atestação independente, transação geral do Lab e revisão histórica de rotas. |
| G10 | Bloqueado para produção | Faltam instalação e migração em VM limpa, assinatura e validação supervisionada. |

Esta capacidade não seleciona documentos por busca aberta, não extrai campos arbitrários e não produz prova de competência de um modelo. A vinculação do journal protege contra uso acidental de outro objetivo ou sessão; ela não autentica arquivos locais contra adulteração por processos do mesmo usuário. Não houve alteração de credenciais, chamadas pagas, commit ou push.

## Incremento de 1 de dezembro de 2026

| Caminho | Diferença em relação à candidata anterior | Evidência |
| --- | --- | --- |
| FILE → DATA, Desktop e CLI | A admissão grava no ledger o limite do objetivo e cada reserva de ação antes de chamar o runtime, sob o lease da tarefa. O teto efetivo é o menor entre o limite inicial, o limite atual e quatro ações. FILE e DATA têm até duas reservas cada. Uma interrupção consome a tentativa. Um checkpoint antigo com leitura comprovada pode usar uma reserva DATA; um checkpoint antigo sem leitura confirmada é recusado. | `DocumentWorkbookTests.test_restarting_does_not_reset_child_reservations` interrompe duas leituras e verifica que a terceira tentativa nunca chama o leitor. `test_resume_cannot_enlarge_parent_action_limit` confirma que a retomada com limite maior continua sem poder criar o arquivo. |
| WEB, consulta de trecho literal | Se a primeira leitura não alcança o marcador pedido e não há replanejador de modelo configurado, o runtime pode ampliar a leitura para 12 mil caracteres na mesma URL e janela. O patch passa novamente pela política, pelo cancelamento e pelo limite de ações. | `ModelRecovery.test_literal_search_recovers_without_inference_on_same_resource` usa duas observações sintéticas e zero chamadas de modelo. Os testes de resposta inválida e orçamento insuficiente do replanejador com modelo continuam valendo. |
| Segundo Cérebro, contexto por agente | `Brain.find_references` passou a comparar também o trecho do procedimento que pode ser enviado ao agente. A contribuição do corpo exige pelo menos dois termos e cobertura de 75% da consulta. Termos antes encontrados apenas no corpo podem recuperar a referência. Os filtros de agente, curadoria e retirada continuam precedendo o ranking. | Na fixture de curadoria, DATA recupera o playbook pela consulta “conciliar recebíveis” e FILE recebe zero referências. O caminho usado é o de `Brain.context_for`. |

No checkout, `BrainStore.refresh_index/search` já mantém busca SQLite incremental com FTS5 quando disponível. O ranking de procedimentos usado no contexto do agente ainda percorre as origens elegíveis. O novo ranking não demonstra integração vetorial, recall geral ou isolamento nativo. A cópia da conferência independente também foi desvinculada do objeto entregue ao callback de revisão.

Os limites persistentes implementados aqui contam despachos FILE/DATA para este objetivo. Limites hierárquicos persistentes de tokens, dinheiro e delegações para os demais fluxos permanecem em aberto. O replanejamento WEB é uma troca de estratégia em uma etapa pendente. A alteração geral de grafos de subtarefas do Maestro permanece aberta. Continuam válidos os bloqueios dos demais gates da matriz acima.

Validação local do incremento: 32 testes focados aprovados; regressões Python do gate em 182,33 s e smoke em 20,53 s; 75 testes React, typecheck e carimbo do build aprovados. Digest de fontes estável `b0b93e3f3dc18f36214edd5087311a2aaa713423fdd34bc1efd2b6f81c6a747c`. `CODE_READY=True`, `MAIN_READY=True`, `PRODUCTION_READY=False`.
