# Creative AIx · Evolução a partir de 5685089

Baseline `5685089b0e1fd50a1bb105435fd1757ea682a01c`, checkout inicialmente limpo. A [CI da baseline](https://github.com/ognistie/CreativeAIx/actions/runs/46057803269) passou. A candidata está na árvore de trabalho local. Ambiente Windows 10.0.26200, Python 3.11.9, Node 24.21.0. Build web gerado pelos comandos do projeto. Configuração e locks preservados.

Digest das fontes no escopo do gate: `9f6d40dafcbae86d736a6886f72c1451fcac1662f9aa68124582590eb17d30a6`. Blob Git do carimbo da UI: `0dcb26559375e207aeb0c2af7c64a21e290cca7b`. O sandbox não disponibilizou CPU/RAM via CIM. Nenhum perfil de hardware foi inferido.

## Incrementos verificados

| Caso | Baseline | Candidata e evidência |
| --- | --- | --- |
| Disco falha ao registrar promoção | Fixture injetou falha em `promotions/`. A promoção levantou erro com instruções novas já ativas e rollback indisponível. | `core/lab.py:Lab.promote` registra a versão de retorno primeiro. `test_promotion_requires_persisted_rollback_before_activation` confirma que a versão anterior permanece ativa. Se o índice secundário falhar após ativação, `test_rollback_after_activation_and_failed_versions_write` comprova retorno com nova instância do Lab. |
| Origem experimental forjada | O caminho de desenvolvimento confiava em `origin="real"` e em projeções JSON editáveis. | `Lab.run` aceita projeções somente do planejador oficial. `Lab.development_results` consome resultados observados, limitados a 50 rodadas na instância em uso, com chamadas positivas e somente casos de desenvolvimento. `test_research_proposes_tests_and_never_publishes` rejeita rótulo e projeção histórica, aceita fixture na fronteira oficial e verifica que reabrir o Lab não restaura autoridade. |
| WebSocket perde o término | `answerSnapshot` devolvia somente deltas. Se histórico e término fossem perdidos, o reducer permanecia ocupado. | `BridgeCore.answerSnapshot`, `Controller`, `stores.ts` e `taskStore.ts` reconciliam resposta, duração, artefatos, métricas e término para a execução solicitada. Fixtures de Bridge/RPC e reducer cobrem execução errada, reset, ausência de streaming, cancelamento e término recebido sem histórico. |
| Projeto com conteúdo divergente | A segunda conferência de CODE só checava existência dos arquivos reportados. | `core/verification.py:independent_check` confere hashes a partir do manifesto efetivo e limita a leitura ao destino esperado. `test_project_checks_effective_content_and_does_not_open_reported_paths` usa os builders reais em pasta temporária, detecta alteração após criação/edição e impede aprendizado de falso sucesso. A evidência cobre conteúdo gravado. A qualidade funcional do programa requer testes próprios. |

O rollback exige que a candidata ainda esteja ativa e que a configuração efetiva de modelo permaneça compatível. Com falha após ativação e antes de atualizar o índice, aguarde a recuperação do armazenamento, confirme a versão ativa e solicite rollback pelo Lab. A publicação interrompida consome o comprovante após gravar o registro de retorno. Para tentar nova promoção, execute nova avaliação aprovada. Registros históricos continuam consultáveis no Lab. Diagnósticos automáticos são voláteis até existir atestação persistente independente. A reconexão exige que a janela ainda conheça o identificador da execução. Reload integral, reconstrução de progresso intermediário e recuperação de aprovações ficam pendentes.

Na comparação pareada, carreguei os módulos da baseline com `git show 5685089:<arquivo>` e exercitei as mesmas fixtures da candidata. Lab, substituição ativa após falha de gravação `True → False` e diagnóstico produzido só pelo rótulo `True → False`. Bridge, snapshot terminal sem streaming `ok: false → ok: true`. CODE, arquivo íntegro `True → True` e conteúdo adulterado `True → False`. Cada par é um cenário determinístico, sem inferência estatística.

No fluxo de publicação, `BridgeCore.labPublish` delega a `labPromote`, e `labRollback` requer confirmação e a identidade da versão ativa. A primitiva interna `Lab.publish` é usada por promoção, rollback e testes. A verificação do arquivo de projeto mostrou correspondência de bytes com o manifesto. Ela ainda não cobre comportamento do programa, toda a árvore do projeto ou substituição concorrente do namespace por outro processo com os mesmos privilégios.

## Matriz de auditoria

O [inventário da baseline](master-engineering-validation.md) registra a evidência histórica. Onde a rodada não produziu comparação nova, vale apenas o escopo ali demonstrado.

| Achado | Estado | Evidência e lacuna |
| --- | --- | --- |
| A01 | VERIFIED | `RunContext.execute_step` entrega parâmetros efetivos ao verificador. Cobertura de pilotos continua parcial. |
| A02 | PARTIAL | `Lab.promotion_check` vincula comprovante em memória a digest. Projeção de desenvolvimento endurecida e rollback testado. Falta emissor isolado e persistente. |
| A03 | BLOCKED | `AIClient._local` preserva bloqueio sob orçamento estrito. Reserva confiável no provedor alternativo ainda ausente. |
| A04 | PARTIAL | Métricas da baseline distinguem custo desconhecido. Falta reconciliação com provedor e relato de uso ausente em falhas faturáveis. |
| A05 | PARTIAL | Recuperação lexical e conceitual opt-in em `context_engine.py`. Sem comparação de embedding multilíngue. |
| A06 | VERIFIED | Fixture preexistente cobre retry do texto e histórico. |
| A07 | PARTIAL | Estado terminal recuperado nas fixtures. Reload e desempenho nativo pendentes. Redução histórica de payload de 93,4% foi medida em fixture. |
| A08 | PARTIAL | Fast paths em Controller e Maestro. Falta corpus pareado de intenção. |
| A09 | PARTIAL | Limites de BrowserPilot preservados. Objetivo livre ainda exige verificação independente de `done`. |
| A10 | PARTIAL | Checks de UIA existentes. Falta identidade nativa de aba, conta e controle. |
| A11 | PARTIAL | `ChatAgent.tools` condiciona pesquisa ao modelo. Falta pesquisa independente de provedor. |
| A12 | PARTIAL | RunContext, TaskSchedule e CLI headless delimitada. Controller ainda coordena o ciclo completo. |
| A13 | PARTIAL | Reservas e recuperação delimitadas. Falta orçamento filho e retomada de delegações. |
| A14 | BLOCKED | Isolamento por SO, revogação de credenciais e identidade nativa ainda sem comprovação. |
| A15 | BLOCKED | Sem avaliador sob identidade separada e corpus reservado independente de 20 casos. |
| A16 | PARTIAL | RSI de instruções mantém promoção manual por ganho. Rollback endurecido; sem novas categorias autorizadas. |
| A17 | PARTIAL | Observatório e replay preservados. Sem perfil nativo de GPU, CPU e RAM nesta rodada. |
| A18 | BLOCKED | Gate local existente. Produção exige VM, distribuição verificável e evidências de instalação, migração e beta. |

| Gate | Estado | Critério ainda pendente |
| --- | --- | --- |
| G0 | PARTIAL | HEAD, versões e evidências de regressão registrados. Falta snapshot de ambiente e profiling comparável. |
| G1 | PARTIAL | Integridade do Lab e verificação de conteúdo CODE fortalecidas. Falta cobertura universal de efeitos, privacidade e verificação E0–E4 ponta a ponta. |
| G2 | PARTIAL | Falta runtime compartilhado completo e retomada composta validada em dois canais. |
| G3 | PARTIAL | Sem avaliação cega de competência dos agentes nesta rodada. |
| G4 | PARTIAL | Reconexão terminal testada offline. Reload, voz nativa e avaliação cega continuam pendentes. |
| G5 | PARTIAL | Sem índice semântico validado ou ablações de memória/contexto. |
| G6 | BLOCKED | Sem autorização para inferência paga e sem confirmação de reserva estrita nos provedores alternativos. |
| G7 | BLOCKED | Sem VM/contas dedicadas e sem testes nativos de identidade e efeito. |
| G8 | PARTIAL | Deltas e contrato preservados. Faltam p50/p95 nativos de interface e runtime. |
| G9 | PARTIAL | Corrigidas duas fronteiras do Lab. Falta avaliador separado e corpus protegido. |
| G10 | BLOCKED | Produção permanece falsa. Faltam instalação e recuperação nativas, assinatura e beta consentido. |

## Critérios para agentes e liberação

| Superfície | Evidência ainda necessária para ampliar o escopo |
| --- | --- |
| Maestro, Chat | Corpus PT-BR de intenção e follow-ups com avaliação cega, custo e chamadas por tarefa. |
| FILE, DATA | Recuperação composta com checkpoints e verificação de identidade, conteúdo, fórmulas, totais e escopo. |
| CODE, ExtCode, subagentes | Contratos de delegação, orçamento e cancelamento em ambiente isolado, com diff e reconciliação. |
| WEB, DESKTOP, Vision | Conta/aba/janela/recurso estáveis, resultados verificados e zero efeitos indevidos em corpus nativo dedicado. |
| MEMORY, Lab/RSI | Holdout protegido, evidência independente, purga e validade de origem antes de ampliar promoção. |
| Voz | Corpus humano consentido, interrupção, latência e execução confirmada. |

L1 mantém uso experimental de conversa/leitura, sem certificação de produção nesta rodada. L2 mantém supervisão em ambiente dedicado. L3 e L4 dependem de recuperação composta e isolamento. L5 permanece experimental até avaliação independente. Nenhum destes níveis foi promovido.

## Reprodução

```powershell
$env:PYTHONPATH='app'
.\.venv\Scripts\python.exe -m unittest tests.test_lab tests.test_rsi_lab tests.test_bridge_contract tests.test_independent_verification
.\.venv\Scripts\python.exe app/scripts/export_ui_contract.py --check
.\.venv\Scripts\python.exe app/scripts/export_theme_tokens.py --check
.\.venv\Scripts\python.exe app/scripts/check_release.py --code-only --output "$env:TEMP/creativeaix-5685089-candidate.json"
Push-Location ui
npm run typecheck
npm test
npm run build
npm run build:check
Pop-Location
git diff --check
```

50 testes focados Python e 75 testes React aprovados. A baseline local tinha 74 testes React, apesar de o documento de entrada citar 76 em uma rodada anterior. Typecheck, build, carimbo e contratos gerados aprovados. A primeira suíte completa perdeu validade por mudança de fontes durante a execução. A segunda mostrou um teste de segregação que admitia o rótulo `real` sem a fronteira oficial. A fixture passou após exercitar a mesma fronteira por transporte simulado, com a projeção restrita ao caso de desenvolvimento.

Na candidata final, a suíte Python passou com 864 casos descobertos e 191,56 s de execução no gate. O smoke offline passou em 23,19 s. Dependências instaladas, compilação, vault e whitespace passaram. O digest de fontes permaneceu idêntico durante o gate. Resultado local: `CODE_READY=True`, `MAIN_READY=True`, `PRODUCTION_READY=False`, zero exclusões pendentes no vault. A candidata não foi enviada à CI remota.

Auditoria local do ambiente Python com `pip-audit==2.10.1 --path .venv/Lib/site-packages --timeout 15 --progress-spinner off` retornou “No known vulnerabilities found”. A ferramenta foi instalada em pasta temporária. A consulta cobre as vulnerabilidades conhecidas reportadas pelo serviço para as dependências Python instaladas. Dependências web, binários empacotados e vulnerabilidades inéditas ficam fora desse resultado.

As comparações medem integridade funcional em condições determinísticas. Consumo de API na rodada foi zero. Custo por sucesso, latência de inferência e ganho de competência permanecem sem medição. A prioridade seguinte é fechar a verificação por domínio e demonstrar retomada composta offline. A validação nativa e científica requer ambientes independentes.
