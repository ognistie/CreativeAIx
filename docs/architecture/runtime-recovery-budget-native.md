# Creative AIx — Recuperação, orçamento e validação nativa

O incremento parte de `5685089` com as alterações locais preservadas do relatório anterior, que registrava digest `65aa6c275ee297bff4759642d86245ffef12ea0d6f75cd9a1fff95df10e6b672`.

| Frente | Baseline | Implementação e evidência |
| --- | --- | --- |
| Replanejamento | O Controller encerrava a subtarefa quando o agente falhava ao decodificar o plano. | O runtime distingue falha de decodificação de recusa. Em pedidos explícitos de leitura, consegue construir um passo local FILE ou WEB com o recurso original, passar pelo validador e entrar na fronteira de autorização normal. O teste FILE usa um arquivo temporário real pelo Controller. O teste WEB usa um despacho simulado e exige E2. |
| Orçamento | O orçamento de modelos era mantido em memória. A reserva do fluxo documento → planilha era específica daquele fluxo. | O desktop registra ações antes do despacho em SQLite. O orçamento configurado da Anthropic usa a mesma execução, incluindo limites de geração, tokens e custo. Cada agente pode ter subteto em `execution.per_agent_quota` com campos `actions`, `calls`, `tokens` e `micros`. O CLI de leitura com ID conserva débitos ao retomar. |
| Memória | A busca FTS5 e a ordenação das referências no prompt eram separadas. | Referências e lições consultam um ranking FTS5 compartilhado em cada contexto de agente. A pontuação complementa a correspondência lexical após a elegibilidade. `ContextPacket` agrupa os blocos, registra fontes e aplica um limite de caracteres. |
| Windows nativo | O script podia salvar capturas mesmo sem conectar ao núcleo ou encontrar o botão da tela. | O script confirma que o núcleo abriu, exige cada destino de navegação e usa o renderizador QtWebEngine real em uma cópia isolada, sem perfil pessoal. Foram obtidas 10 imagens, com zero rotas ausentes e zero mensagens de console. |

## Fluxo

```mermaid
flowchart LR
  V[Vault Obsidian] --> I[BrainStore e FTS5]
  I --> C[ContextPacket do agente]
  C --> P[Planejamento da subtarefa]
  P -->|falha de decodificação admitida| R[Alternativa local com o mesmo objetivo]
  P --> G[Validador, autorização e StepRuntime]
  R --> G
  G --> Q[Reserva SQLite antes do despacho]
  Q --> E[Execução e verificação]
  E --> L[Task Ledger]
```

`budget_journal.py` usa transações SQLite serializadas. A reserva sem recibo continua ocupando a estimativa, a liquidação é idempotente e o custo desconhecido retém a estimativa com marca própria. O teto monetário configurado aplica-se às gerações cobertas pelo orçamento da Anthropic. A contagem de tokens da Anthropic é uma operação de preparação separada. O CLI de leitura aplica prazo por invocação e débito cumulativo de ações. Ele utiliza o lease e a validação de checkpoint preexistentes.

A validação nativa usa um usuário sintético e comandos de navegação dentro do Qt. As primeiras tentativas encontraram dependências ausentes na cópia temporária. O script passou após incluir os módulos Python versionados necessários e fornecer o nome de usuário sintético. O perfil e as capturas são descartados ao encerrar.

## Reproduzir

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
.venv/Scripts/python.exe -m unittest app.tests.test_persistent_budget app.tests.test_goal_integrity app.tests.test_vault_curation app.tests.test_task_ledger
.venv/Scripts/python.exe app/scripts/check_native_isolated.py
.venv/Scripts/python.exe app/scripts/check_release.py
```

## Pendências e riscos

- O replanejamento cobre falha de decodificação em leituras explícitas. Substituição generalista de subgrafos pendentes, reutilização de resultados compostos entre sessões e reconciliação multidomínio continuam em aberto.
- Reservas persistentes cobrem ações do StepRuntime e geração Anthropic quando o orçamento de modelos está configurado. Outras rotas de provedor, processos externos, voz em tempo real, cotas de delegação e migração do workflow documento → planilha para o mesmo registro de orçamento continuam pendentes. A política de retenção do banco precisa acompanhar o ciclo de vida do ledger.
- A memória preserva as restrições existentes de fonte, escopo e elegibilidade. Faltam seleção conjunta com turnos da conversa, orçamento exato de tokens por provedor, busca semântica local e uma comparação pareada em corpus independente.
- O smoke executou o desktop real fora da tela. Continuam pendentes a validação de UIA, foco e identidade em aplicativos e contas descartáveis, testes nativos de voz e visão, profiling, inferência real e certificação de produção.
- O escopo desta rodada não incluiu inferência paga, alterações de credenciais, commit ou push.

## Resultado do gate

O gate completo aprovou `CODE_READY` e `MAIN_READY` fora do sandbox, com o digest estável `7f3be962ba51851a5495c96b2ff7b8d3bf9a8ce4d0f54ce34153838d8f14fef8`. `PRODUCTION_READY=False`.
A interface também passou no typecheck, nos 75 testes e na conferência do build. Em 100 reservas SQLite sequenciais em diretório temporário, a mediana foi de 5,49 ms e o p95 de 6,48 ms. A medição cobre a transação local e não estima a latência total do agente.

Em um exemplo controlado de recuperação, dois playbooks DATA empataram na cobertura lexical para “planilha inventário”. O resultado que descrevia colunas de SKU e saldo passou da segunda para a primeira posição com o ranking FTS5. O teste de curadoria também confirma que uma nota não verificada permanece excluída mesmo quando aparece no índice.
