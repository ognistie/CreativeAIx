# Creative AIx — Replanejamento e retomada pela interface

A [retomada de publicação de planilha](workbook-publication-recovery.md) complementa este relatório com o fluxo composto FILE → DATA e a reconciliação de um artefato publicado após interrupção.

O incremento preserva a candidata da rodada Total Evolution. A revisão Git permanece em `a26dd2c`, com as alterações locais anteriores preservadas.

## Como usar

Digite na conversa `Leia integralmente "C:\Teste\primeiro.txt" e "C:\Teste\segundo.txt"`. Pedidos convencionais com dois a cinco TXT locais explícitos passam pelo mesmo protocolo durável. O sufixo `com retomada` continua aceito para o contrato explícito anterior, incluindo uma única leitura. Leituras convencionais de outros formatos, caminhos relativos e arquivos conhecidos acima de 4.999 bytes seguem pelo roteamento anterior. A revisão de plano configurada continua válida. Simulação e aprovação parcial não iniciam a leitura durável.

Se a execução interromper, abra a entrada no Histórico e escolha **Retomar leitura nesta conversa**. O comando equivalente é `/retomar-leitura <identificador> <pedido original>`. O servidor exige a mesma conversa e o mesmo pedido. O indicador de retomada é sincronizado ao disco antes de ler o primeiro arquivo, em registro separado do histórico concluído. Uma entrada terminal substitui esse indicador na consulta. Despachos passados permanecem no ledger, que guarda identidade e hash, sem guardar o texto dos arquivos neste checkpoint.

## Garantias testadas

| Frente | Implementação | Evidência |
| --- | --- | --- |
| Patch estrutural | `PendingOrder` admite apenas permutações dos nós de um grafo de leitura. Valida dependências e preserva o prefixo concluído. O runtime recalcula a ordem dos pendentes pelos tamanhos observados dos alvos aprovados e persiste a decisão. | Com o nó 2 concluído, a ordem passou de `[2, 1, 3]` para `[2, 3, 1]` após mudança em um arquivo pendente. O teste despachou apenas 3 e 1. Patch que cruza dependência ou inclui efeito é rejeitado. |
| Retomada | Controller, Histórico e protocolo de grafos usam o mesmo token. A retomada reconcilia os recibos de leitura, mantém a ordem de apresentação dos resultados e respeita o orçamento original. | Testes com ledger reaberto em outra instância recusam troca de sessão, mudança em conteúdo conferido e cota esgotada. O Controller conclui a leitura após disponibilizar um arquivo pendente e não repete o despacho concluído. |
| Provedores e delegações | Um gateway compatível cujo uso não chega no streaming registra `usage_known=false`. Quando é remoto, mesmo com tarifa configurada, o custo fica desconhecido. Liquidação sob orçamento estrito mantém as reservas quando falta prova de uso. | Fixture de transporte sem usage e teste que reabre SQLite com a reserva intacta. Delegações e gateways sem teto verificável continuam recusados em modo estrito. |
| Holdout | A sondagem NTFS do autor exige que leitura e abertura para escrita sejam negadas. Ela verifica a identidade Windows e não grava o arquivo ao testar a capacidade de escrita. | Provisão de ACL e leitura pelo avaliador passaram em pasta temporária com SID autor sintético. A negação sob uma segunda conta real ainda exige uma sessão dedicada. |
| Produção | Build React, smoke Qt offline, API de acessibilidade nativa, SAPI para WAV, OCR de fixture e seletor de releases assinado. | O Qt abriu e capturou dez telas sem erros de console. UIA, SAPI e OCR passaram. O smoke de slots recusou adulteração e exercitou rollback. São testes locais de desenvolvimento e pré-produção. |

## Limites

O patch atua na ordem de despacho de leituras aprovadas. O plano, recursos, dependências e conjunto de ferramentas permanecem fixos. Alteração semântica de nós ou retomada de efeitos em pedidos arbitrários permanece em aberto. Arquivos de rede e reparse points são recusados. Troca concorrente de recurso entre a última observação e o acesso continua um risco residual de filesystem. Só há conclusão E4 quando todo o lote de leitura tem cobertura independente neste protocolo.

A contabilidade integral de gateways e delegações ainda precisa de contrato verificável de tokens, duração, uso e custo. Provedores cujo uso é desconhecido não liberam saldo reservado. A cota absoluta configurada no grafo é persistida. O ajuste de ordem não concede autorização, troca de arquivo nem novos despachos.

A qualificação de produção ainda depende de dois usuários não administrativos para o holdout, avaliador e atestação independentes, ambiente Windows limpo com apps e contas de teste e cadeia de assinatura de distribuição aprovada. Nenhuma fixture local substitui essas evidências. `PRODUCTION_READY` continua falso.

## Reprodução

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
$env:HF_HUB_OFFLINE = "1"
.venv/Scripts/python.exe -m unittest app.tests.test_resumable_reads app.tests.test_composed_runtime app.tests.test_model_providers app.tests.test_persistent_budget
.venv/Scripts/python.exe app/scripts/check_native_isolated.py --read-resume
.venv/Scripts/python.exe app/scripts/check_native_components.py
.venv/Scripts/python.exe app/scripts/check_release.py
```

Sem chamadas pagas, alterações de credenciais, commit ou push.

## Validação da interface de retomada

O smoke `--read-resume` executou a interface QtWebEngine real fora da tela. Ele enviou o pedido no compositor, aguardou o registro interrompido, disponibilizou o arquivo pendente e clicou no botão do Histórico. O ledger registrou resultados apenas para os nós 2 e 1, nessa ordem, e o histórico apontou objetivo verificado. A execução usou perfil sintético, modo offline e arquivos temporários. O resultado foi `read_resume=completed` com dez capturas válidas e sem erros de console.

Um ensaio separado forçou a saída de um subprocesso com código 17 logo após a sincronização do primeiro `graph_result`. Um segundo processo abriu os mesmos arquivos, ledger e sessão sintética. O único despacho observado na retomada foi `um.txt`, que ainda estava pendente. A conclusão registrou `goal_verified=true`. Isso complementa o ensaio do botão no Qt. A queda foi induzida no processo de teste, fora de qualquer sessão pessoal.

## Gate final

Gate final com digest estável `2eabec150b5960540a618f66084c499a0d141217ae7224393eafc688f410637c`. CODE_READY e MAIN_READY aprovados. A descoberta listou 909 casos Python sem erro de carga e o gate aprovou as regressões. O frontend passou no typecheck, nos 75 testes, no build e no carimbo. PRODUCTION_READY permanece falso.
