# Retomada de publicação de planilha

A revisão de referência é `a26dd2c`. Este incremento preserva as mudanças locais anteriores e amplia a retomada durável do Maestro para um pedido composto FILE → DATA.

## Uso

Na conversa, digite `Crie uma planilha de contagens do arquivo "C:\Teste\nota.txt" com retomada`. O contrato é restrito a um TXT local explícito de até 4.999 bytes. O resultado contém as contagens de linhas e palavras.

Se a execução for interrompida, abra o pedido no Histórico e selecione **Conferir ou retomar planilha nesta conversa**. O servidor vincula o identificador à conversa e ao caminho literal, revalida a leitura original, aplica a política atual e preserva as reservas de ação. A entrada concluída esconde o acionador de retomada.

## Evidência e recuperação

| Arquivo | Alteração |
|---|---|
| [document_workbook.py](../../app/core/document_workbook.py) | O workflow prepara a planilha isoladamente, confere os valores e persiste identidade do arquivo, hash, raiz de publicação e versão da política antes da publicação. A publicação usa um hard link local sem substituição de destino. A retomada aceita o artefato apenas após conferir identidade, bytes e células. |
| [run_context.py](../../app/core/run_context.py) e [goal.py](../../app/core/goal.py) | A evidência reconfirmada pelo runtime pode encerrar o objetivo no nível E4. |
| [controller.py](../../app/desktop/controller.py) e [HistoryView.tsx](../../ui/src/views/HistoryView.tsx) | O Controller grava o marcador durável. O Histórico reenvia pelo fluxo de tarefa existente. |
| [test_document_workbook.py](../../app/tests/test_document_workbook.py) e [native_read_resume_probe.py](../../app/scripts/native_read_resume_probe.py) | Fixtures de interrupção, recuperação, ausência e alteração de artefato. O ensaio Qt percorre compositor, Controller e Histórico. |

A comparação isolou a implementação do workflow. A baseline carregou esse módulo de `a26dd2c`, com as mesmas dependências da candidata. Nos dois casos, um processo encerrou com código 17 logo após criar o arquivo final e antes de registrar sucesso. Outro processo reabriu o ledger com o mesmo pedido e sessão, com o gerador desabilitado para detectar uma segunda execução.

| Variante | Resultado da retomada | Arquivos publicados |
|---|---|---:|
| Baseline | Bloqueada | 1 |
| Candidata | Objetivo verificado, E4 | 1 |

O ensaio estabelece a diferença nesse incidente simulado. A suíte fixa reproduz a recuperação e os casos negativos com `test_lost_result_reconciles_exact_artifact_without_republishing`, `test_intent_without_observed_artifact_never_republishes` e `test_altered_artifact_blocks_reconciliation`. O comando `python app/scripts/check_native_isolated.py --workbook-recovery` exercita o fluxo Qt com arquivos e perfil descartáveis.

Na execução do Qt, o compositor enviou o pedido, o Histórico exibiu o acionador e o clique levou a uma conclusão E4 com uma publicação no ledger. O ensaio registrou `workbook_recovery=completed`, dez capturas válidas e nenhum erro de console React. A interface passou typecheck, 75 testes e build com carimbo. O ensaio de retomada de leitura anterior também passou na repetição isolada. A primeira tentativa registrou a conclusão funcional e excedeu o prazo de saída do processo Qt.

O gate offline aprovou `CODE_READY` e `MAIN_READY`, com regressões em 308,20 s e smoke em 23,78 s. Digest `d8d17fc18a91afdad1c083e88897fedd9255db7be79008fc88af4cf53c3266d2`. `PRODUCTION_READY` segue falso.

## Limites e pendências

- A publicação depende de suporte a hard links no volume local. Se faltar correspondência comprovável, a tarefa fica bloqueada para revisão. Um encerramento nessa janela pode deixar a pasta de preparação no disco. A reconciliação observa o artefato e deixa essa pasta para inspeção.
- A política e a proveniência são rechecadas. A troca concorrente de um ancestral entre a última checagem e uma operação do sistema de arquivos permanece risco residual. Checkpoints de versões anteriores sem o novo recibo continuam exigindo revisão.
- A recuperação cobre este contrato FILE → DATA. Pedidos arbitrários ainda precisam de recibos e verificadores próprios. O replanejamento estrutural aberto, os tetos verificáveis para todas as delegações e provedores, a atestação independente do holdout e a cadeia de distribuição de produção seguem pendentes.
