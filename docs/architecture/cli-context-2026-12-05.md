# CLI: contexto persistente e leituras compostas

Incremento do handoff de 05/12/2026. Preserva o checkout anterior. Sem commit, push, chamadas pagas ou instalações.

## Contratos implementados

- `core/cli_context.py` recupera referências das seis tarefas mais recentes da mesma sessão, entre os últimos 300 journals do ledger explícito. Só tarefas que registraram conclusão completa entram no contexto.
- A conclusão é persistida sob o lease do grafo. Os recibos incluem identidade do arquivo, hash, tarefa e nó. O conteúdo dos arquivos não é copiado para o contexto persistente.
- `Leia o último arquivo` e `Leia o arquivo anterior` resolvem uma referência única. `Leia o arquivo do resultado TAREFA:NÓ` seleciona um resultado entre as seis tarefas disponíveis. Alvos ambíguos, alterados ou de outra sessão são recusados antes da execução.
- A resolução produz um pedido explícito que passa novamente pelas políticas do executor. Resultados anteriores não concedem autorização genérica para outras ações.
- `Leia "CAMINHO_A" e "CAMINHO_B"` compila um lote offline de até cinco arquivos TXT locais no contrato já existente. Cada arquivo citado libera somente seu próprio caminho nas políticas FILE.
- O JSON final contém `outputs`: texto das leituras completas verificado pelo host, com nó, sessão e classificação `trust=data`. O filtro compartilhado de saída mascara conteúdo sensível.
- Planejamento com modelos, quando explicitamente autorizado, recebe metadados revalidados dos resultados anteriores. Essa integração não foi exercitada com inferência paga.

## Uso

```powershell
.venv/Scripts/python.exe app/scripts/harness_cli.py --interactive --session exemplo --ledger C:/Trabalho/checkpoints
# No terminal:
# Leia o arquivo "C:/Trabalho/entrada.txt"
# Leia o último arquivo
# Leia "C:/Trabalho/entrada.txt" e "C:/Trabalho/segunda.txt"
# Leia o arquivo do resultado cli-ID:2
# /retomar cli-ID
# /sair
```

Também funciona entre processos separados com `--goal`, conservando `--ledger` e `--session`.

## Verificação

`app/tests/test_cli_context.py`: oito regressões. Cobrem terminal real com dois turnos, reinício, retomada, isolamento entre sessões, fonte alterada, leitura composta, referência ambígua, escopo restrito e exclusão de tarefas parcialmente executadas.

O teste em subprocesso usa dados descartáveis, sem acessar contas ou histórico pessoal. Resultado focado: 8/8 aprovados. As cinco regressões anteriores de `test_cli_goal.py` também passaram antes do gate integrado.

Evidências integradas desta candidata: `docs/research/cli-context-2026-12-05-gate.json` e `docs/research/cli-context-2026-12-05-ui/result.json`. Consultar os resultados efetivamente produzidos; este texto não substitui os gates.

Typecheck, 77 testes React e build passaram. A captura Qt final passou com 10 imagens, núcleo conectado, nenhuma tela ausente e console vazio; as telas de conversa e configurações foram inspecionadas visualmente.

Gate integrado concluído: `CODE_READY True`, `MAIN_READY True`, zero exclusões pendentes do vault e fontes estáveis. Dependências, compilação, regressões Python completas (239,38 s), smoke, vault, carimbo do build, contrato da UI e whitespace passaram. `production_ready` continua falso pelos requisitos externos já descritos no handoff.

O sandbox travou até um `asyncio.run(asyncio.sleep(0))` mínimo. O mesmo diagnóstico passou fora do sandbox. O gate inicial foi interrompido e repetido nesse ambiente. Duas capturas iniciais falharam pelo timeout do servidor. A primeira tentativa fora do sandbox iniciou uma busca automática do modelo Whisper no perfil vazio; foi interrompida e o perfil temporário, incluindo eventual cache parcial, foi removido. A captura final usou perfil descartável novo, configuração offline em memória, `HF_HUB_OFFLINE=1` e `TRANSFORMERS_OFFLINE=1`.

## Limites e sequência pendente

A CLI ganhou memória de referências verificáveis, não conversa aberta completa. Não reidrata conteúdo para o planejador, não resolve referências arbitrárias nem placeholders entre efeitos durante um pedido. As leituras mantêm o limite de 5.000 caracteres por arquivo e exigem leitura completa para sucesso.

O identificador de sessão separa contexto no runtime; não equivale a autenticação entre usuários do sistema operacional. Journals antigos sem o evento de conclusão não são importados automaticamente. Metadados locais não são atestados externos de independência.

Continuam pendentes: verificadores específicos das 20 ações do inventário, recuperação de múltiplos efeitos dentro de um nó, contexto conversacional geral, corpus representativo de 250 tarefas com custódia externa e qualificação do pacote final em ambiente de produção. Assinatura aprovada, contas distintas e VM dedicada continuam dependências externas do handoff.
