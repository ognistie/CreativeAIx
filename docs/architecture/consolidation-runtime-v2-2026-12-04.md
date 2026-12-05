# Creative AIx — Consolidação do runtime, memória e distribuição

Data de referência: 04/12/2026. Base Git: `9419ba8990c968ade4a1393941ca6638c8066baa`, branch `main`. Trabalho local anterior preservado. Este relatório descreve o incremento posterior a `runtime-completion-2026-12-04.md`.

## 1. Escopo e restrições

Foram lidos o prompt anexado, AGENTS.md, overview, relatórios e inventário. As pendências foram confrontadas com chamadores e persistência atuais. Não houve commit/push, administração de contas, alteração de credenciais reais, inferência paga ou leitura de histórico pessoal.

O usuário autorizou expressamente instalar Playwright e baixar Chromium de teste. Foram instalados Playwright 1.65.3 e greenlet 3.5.6; o instalador oficial forneceu Chromium/Chrome for Testing 159.0.8154.6, revisão Playwright 1255, e auxiliares necessários. `pip check` aprovou a instalação. Versões opcionais registradas em `app/requirements-browser.txt`. Referência operacional: [documentação oficial](https://playwright.dev/python/docs/intro).

Não se declara conclusão integral de capacidades generalistas, de todos os efeitos ou de produção. Existe implementação e evidência nos contratos descritos abaixo; os limites restantes estão identificados por seção.

## 2. Baseline e preservação

- `docs/research/consolidation-v2/baseline.zip` e `baseline.json`: 598 arquivos de fontes/fixtures da árvore inicial, incluindo trabalho não versionado. Não é um instalador nem inclui dependências, `ui/dist` ou estado privado.
- `candidate.zip`/`candidate.json`: snapshot intermediário. Não deve ser usado como a última candidata.
- `candidate-final.zip`/`candidate-final.json`: outro snapshot intermediário, anterior aos últimos ajustes de MCP e da dependência opcional. O fechamento registra separadamente o snapshot efetivamente validado.
- `integration-mutation-gate.json`: gate cujas verificações passaram, mas que corretamente reprovou por alteração de fontes durante a integração. Não é aprovação de publicação.
- A baseline excluiu a pasta de estado `app/memory`; a candidata incluiu explicitamente apenas seus dois módulos Python já versionados. Diferença no número de arquivos do snapshot não equivale a número de novos arquivos Git.

O digest do gate passou a ter definição `source_digest_schema=2`: inclui fontes Python de memória, scripts PowerShell e fontes React além do escopo anterior. Digests antigos de definição diferente não são comparáveis diretamente.

## 3. Execução e coordenação

Skill `multi-agent-router` aplicada com análise serial inicial e dois trabalhadores em conjuntos de escrita disjuntos:

1. Memória: Brain/BrainStore, fronteira compartilhada, Session, LearnedPlans e leitor ScientificMemory.
2. RSI: reconciliação de decisões; depois reutilizado para distribuição autenticada, com outro conjunto de arquivos.
3. Agente principal: grafo durável, CLI, contexto, observadores, exportação, atestado independente, integração dos dados gerenciados, revisão e gates.

Responsável final pela integração: agente principal. Os testes dos trabalhadores não substituem os gates integrados. As primeiras entregas vieram por notificação; posteriormente o coordenador retornou `not_found` para os identificadores. Os arquivos presentes foram revisados e revalidados localmente; não se inferiu sucesso apenas do estado de despacho.

Ganho de tempo e custo agregado da coordenação não foram medidos. Zero chamadas pagas da plataforma não significa custo zero da execução computacional ou dos agentes hospedados.

## 4. Replanejamento estrutural durável

Arquivos principais: `app/core/composed_runtime.py`, `app/core/headless.py` e `app/tests/test_durable_graph_patch.py`.

`GraphCheckpoint` agora aceita versões estruturais após `UnavailableBeforeEffect`. A admissão exige:

- Grafo, política, escopo, agentes e estratégias compatíveis.
- Falha comprovadamente anterior ao efeito; efeito incerto não habilita patch.
- Preservação dos resultados concluídos.
- Validação pelo `GraphPatch` existente.
- Contratos de recibo e reconciliação para os novos estágios.
- Persistência do patch antes de executá-lo.
- Orçamento global persistente e limites de patches.
- Recusa de patch que apenas renomeia a tarefa e mantém a mesma estratégia declarada.

Na retomada, os eventos são revalidados, o grafo aprovado é reconstruído e os nós já concluídos são reconciliados. Não se volta automaticamente à estratégia substituída.

A CLI é um consumidor efetivo: a fábrica de estágios valida o passo alternativo e o mesmo executor aplica a política. `--adaptive` habilita proposta por objetivo pelos componentes existentes, somente com autorização e orçamento de modelos. Não houve chamada real a modelo para validar essa proposta.

O Controller convencional conserva seu protocolo `graph_plan`/fencing existente. Não foi reescrito para substituir toda a coordenação desktop pelo novo protocolo. `StageOutcome.FAILED` genérico não passa a ser tratado como prova de ausência de efeito.

## 5. Comparação controlada

Runner: `app/scripts/compare_durable_recovery.py`, com adaptação de compatibilidade em `docs/research/consolidation-v2/paired_supported_runtime.py`. Protocolos registrados antes das execuções. Mesmos casos, interpretador e condições; leitura UTF-8 e criação de XLSX reais, com indisponibilidade de adaptador injetada.

| Medida | Baseline preservada | Candidata |
| --- | ---: | ---: |
| Sucessos com pós-condição verificada | 0/4 | 4/4 |
| Controle de cancelamento seguro | Sim | Sim |
| Trabalho concluído repetido | Não | Não |
| Chamadas a modelos | 0 | 0 |

O protocolo v1 passou ao código antigo uma opção que ele não suportava e a baseline recusou antes da leitura. Para evitar comparar apenas essa recusa, o protocolo v2 usou a API suportada da baseline, sem patch estrutural, e a candidata com sua adaptação habilitada. Na v2, ambas executaram uma leitura por caso positivo: a baseline então parou em `UnavailableBeforeEffect`; a candidata preservou a leitura e produziu o XLSX verificado.

Resultados de fechamento: `recovery-baseline-v2.json` e `recovery-candidate-v2.json`; a v1 foi preservada. Mediana de parede nos quatro positivos: baseline 56,91 ms até falhar, candidata 96,65 ms para concluir. Isso não é ganho de latência; compara falha rápida com conclusão verificada. São cinco casos conhecidos de desenvolvimento, quatro positivos e um controle. Não são holdout, inferência real, estimativa de competência geral ou uma amostra suficiente para p95 de produto.

## 6. Observadores e recuperação nativa

`EffectObserver` ganhou observação de `uia_type`: campo único, não sensível, com identidade RuntimeId/processo e valor exato. Permanecem as observações condicionais de navegação, nova aba, campo web e ausência de janela.

O Controller registra o contrato de ações do nó e atribui cursor de observação ao RunContext. Para alvos nativos suportados, a identidade é gravada de forma durável antes do despacho. Texto esperado de edição é persistido como hash.

`conventional_resume.reconcile_observations` observa o recurso atual, sob lease, conferindo sessão, política e operador. Só completa automaticamente o registro de um nó que comprovadamente continha um único passo. Não repete efeitos. Não afirma autoria de envio, salvamento ou atendimento integral ao objetivo.

Entrada supervisionada:

```powershell
.venv/Scripts/python.exe app/scripts/harness_cli.py --ledger CAMINHO_EXPLICITO --session SESSAO --reconcile-observed ID --operator OPERADOR
```

Em nós com várias ações ou prova insuficiente, a tarefa continua bloqueada. A recuperação nativa implementada não é reconciliação universal de serviços WEB após reinício.

### Navegador real

`probe_effect_observers.py` exercitou Chromium headless real, `AutomationEngine`, `RunContext`, autorização e verificadores. HTTP de fixture foi interceptado no processo; as demais requisições foram recusadas. O ledger e o registro de ações foram redirecionados a arquivos descartáveis.

`native-browser-authorized.json`: digitação e navegação verificadas pelo runtime; aba nova e identidade de página conferidas; janela própria oculta e reconciliação nativa aprovadas. Isso não valida contas pessoais, aplicativos externos arbitrários ou efeitos remotos.

O inventário agora distingue explicitamente **20 ações sem verificador independente implementado** e **5 observadores condicionais do host**. A redução não deve ser apresentada como 26 ações universalmente qualificadas.

## 7. Reversão de projetos e publicações

`verification.revert_contract` captura a versão anterior fora do handler. O verificador de `revert_project` reconfere manifesto, conteúdo restaurado e ausência dos arquivos criados pela edição. Alegação de reversão sem restaurar os bytes é recusada.

A revisão com o handler real encontrou que ele declarava apenas conclusão operacional (`verified=false`). O RunContext agora inicia a prova a partir do contrato anterior capturado pelo host, sem depender dessa declaração. Há teste específico com `FileActions._revert_project`, além do caso adversarial de alegação falsa.

`artifact_export` deixou de reconciliar publicações pela simples existência de conteúdo idêntico. O fluxo grava recibo de criação exclusiva antes de escrever no arquivo. A retomada exige a identidade desse arquivo, da pasta e seu hash. Um arquivo alheio ou substituído, mesmo com bytes iguais, não é atribuído à operação.

Foram acrescentadas conferências de origem e destino durante a cópia. Publicações legadas incertas sem recibo de criação exigem revisão supervisionada; não são migradas por presunção. Não se afirma eliminação universal de corridas de filesystem contra outro processo com os mesmos privilégios.

## 8. Resultados e contexto recuperados

`ContextManager.restore_output(..., rehydrate=True)`, ligado à retomada do Controller, reabre fontes cuja identidade e hash foram revalidados. Reconstrói texto limitado e dados JSON completos, com proveniência, sessão, classificação como dado e indicação de truncamento.

O texto dos arquivos não é duplicado no ledger. A reconstrução aplica o filtro compartilhado antes de retornar contexto para prompts. JSON truncado não é anunciado como resultado estruturado completo. Fontes alteradas bloqueiam a restauração.

Isso amplia a recuperação de resultados materializados; não reconstrói texto arbitrário não materializado, estado transitório de aplicativo ou respostas remotas sem contrato de recurso verificável.

## 9. Segundo Cérebro e MCP

`memory_retrieval.py` centraliza elegibilidade e saída para prompts. Os consumidores integrados incluem guias, referências, lições, notas vinculadas, FTS/BM25, Session, LearnedPlans e ScientificMemory.

- Sessão explícita ausente ou cruzada não recebe acesso por fallback.
- Validade, substituição e consentimento são conferidos antes de ranking/limite.
- Alterar os bytes de uma nota invalida seu recibo.
- Texto é mascarado na saída para prompts sem reescrever a auditoria original.
- Planos aprendidos conservam os critérios anteriores de evidência; sucesso declarado não ensina.
- O FTS de recuperação usa apenas o corpus elegível; o índice do editor não define o ranking do agente.

Foi confirmado e corrigido um bypass adicional em `app/mcp_server.py`: `brain_search`/`brain_read` usavam métodos do editor. Agora usam `search_memory`/`read_memory`, com testes sobre BrainStore real para notas vencidas e pessoais sem consentimento.

As ferramentas MCP de histórico continuam sendo operações explícitas de leitura com sua política existente, não recuperação automática de memória. Não foi criada autenticação independente por identidade de conversa em todos os transportes MCP.

O benchmark FTS registra custo de reconstrução por consulta em 100 e 300 notas sintéticas. Os tempos variaram sob concorrência de testes; não são p95 de produto nem comprovam vantagem de latência. Embeddings reais e utilidade final com modelos continuam sem validação autorizada.

## 10. RSI e decisões interrompidas

`Lab.reconciliation_status`, `Lab.reconcile` e `rsi.reconcile` são entradas supervisionadas para concluir, cancelar ou reverter uma decisão pendente.

- Concluir confirma efeito já existente; não executa promoção pendente.
- Cancelar exige ausência comprovada de efeito.
- Reverter restaura a versão anterior.
- Política, versões, configuração efetiva e avaliação são vinculadas à intenção.
- Decisão e operador são persistidos; a auditoria propaga falhas.
- Evidência consumida não se torna autorização de nova promoção.
- Intenções legadas sem provas e cadeias corrompidas permanecem bloqueadas.

Foram testadas quedas antes da ativação, depois da ativação e durante registros intermediários. A cadeia continua sendo integridade local, não prova de independência de usuários do SO.

## 11. Atestado independente autenticado

`independent_evaluation.py` e `scripts/verify_evaluation.ps1` verificam RSA-PSS com chave pública e pin definidos pelo operador. Não criam ou guardam chave privada de produção.

O contrato liga versões, rodada, conjunto local, corpus reservado distinto, protocolo, revisão do runtime, identidades, prazo, melhoria e ausência de regressões/efeitos não autorizados. Um JSON autodeclarado ou assinatura de outra autoridade não concede aprovação.

`Lab.promotion_check(require_improvement=True)` usa essa admissão para promoção científica. O digest aprovado acompanha a intenção, o registro de promoção e a auditoria. Conclusão de decisão pendente não aceita atestado alterado. Cancelar/reverter uma operação já admitida não executa nova promoção.

Os testes usam assinaturas criptográficas reais com chaves efêmeras em memória. As identidades e inferências desses testes são fixtures. Autoridade real, custódia do corpus e execução em duas contas continuam requisitos externos não comprovados.

## 12. Distribuição autenticada integrada

`AuthenticatedDistribution` usa o seletor RSA-PSS existente com pacote/SBOM vinculados, sequência monotônica, extração limitada, rejeição de caminhos inseguros, exclusão mútua, backup, migrações declarativas, health check e rollback pareado de código/dados.

`export_sbom.py` inventaria arquivos finais e prepara ZIP/manifesto para assinatura externa. Esse inventário não equivale a descoberta completa de dependências de todo binário.

`setup.ps1` ganhou ramo explícito de pacote assinado, sem pip/npm/download nesse ramo. `install_release.ps1`, `launch_release.ps1` e `launch_installed.ps1` fazem a inicialização autenticada. `install_shortcuts.py` pode produzir o atalho para esse caminho. O modo de desenvolvimento anterior permanece disponível.

`runtime_paths.py` e a inicialização de `main.py` ligam estado mutável à geração selecionada: ledger, sessões, configurações, histórico, workflows, autorização, observabilidade, voz, artefatos gerenciados e perfil web. O checkout sem ambiente de distribuição preserva os caminhos anteriores.

O teste do setup/launcher usa pacote assinado descartável contendo módulos reais de runtime e comprova gravação do Task Ledger na geração ativa. Não cria atalhos pessoais. Os ensaios de distribuição incluem adulteração, downgrade, migração, health failure, interrupções, exclusão mútua e rollback de dados.

Não houve importação do perfil real do usuário, migração de credenciais ou entrega de instalador final assinado por certificado aprovado. O primeiro ingresso de dados pessoais exige procedimento e autorização próprios.

## 13. CLI por objetivo

`harness_cli.py --goal` usa leitura determinística para o contrato explícito e Maestro/agentes existentes para planejamento autorizado. O plano passa pelas políticas antes de executar. O orçamento pode ser ligado ao journal antes do planejamento e é reaproveitado no executor.

```powershell
# Sem inferência: leitura explícita local
.venv/Scripts/python.exe app/scripts/harness_cli.py --goal 'Leia o arquivo "C:/Trabalho/entrada.txt"' --session minha-sessao --ledger C:/Trabalho/checkpoints

# Retomar o pedido persistido, conservando sessão e limites
.venv/Scripts/python.exe app/scripts/harness_cli.py --resume ID --session minha-sessao --ledger C:/Trabalho/checkpoints
```

`--allow-models --budget-usd VALOR` é uma autorização explícita futura de inferência; esses flags não foram usados com modelos reais nesta intervenção. `--adaptive` exige essa autorização e permite replanejar somente após prova pré-efeito.

Progresso de bibliotecas vai para stderr; stdout conserva resultados JSON. A saída diferencia pós-condições dos passos de atendimento integral ao objetivo. Uso de modelo relatado é do processo atual; admissão persistente continua global à tarefa. Custos sem liquidação conhecida não são inventados como zero.

Limites: CLI ainda restringe execução a ferramentas headless FILE/CODE/DATA e recusa planos que dependam de placeholders ainda não materializados. Não substitui toda a conversa desktop, voz ou pilotos gráficos.

## 14. Matriz do pedido

| Seção | Estado após o incremento | Limite restante |
| --- | --- | --- |
| 3.1 Verificadores | Parcial | Reversão integrada; 5 observadores condicionais; 20 ações sem verificador específico |
| 3.2 Recuperação WEB/DESKTOP | Parcial | Reconciliação supervisionada nativa de nós de um passo; falta cobertura universal de efeitos remotos e nós compostos |
| 3.3 Arquivos/exportação | Concluído e validado no contrato descrito | Corridas universais e exportações legadas sem recibo não são consideradas resolvidas |
| 3.4 GraphPatch/checkpoints | Concluído e validado no runtime durável/CLI | Desktop preserva seu protocolo convencional; falha genérica não ganha replay |
| 3.5 Contexto entre domínios | Parcial | Resultados materializados reidratados; saídas remotas/transitórias ainda exigem contratos próprios |
| 3.6 Memória unificada | Integrada e validada nos leitores enumerados | Sem DLP universal, ACL por conversa em todo MCP ou avaliação de embeddings reais |
| 3.7 RSI interrompido | Concluído e validado no protocolo local | Intenções legadas sem prova e auditoria corrompida exigem tratamento supervisionado específico |
| 3.8 CLI conversacional | Parcial | Entrada NL e adaptação integradas; não cobre toda conversa, placeholders dinâmicos, voz e GUI |
| 3.9 Distribuição | Implementada e validada com pacotes descartáveis | Assinatura aprovada, perfil real e pacote final de produção não qualificados |
| 3.10 Corpus/ciência | Parcial | Comparação reproduzível executada; corpus representativo de 250 tarefas e inferência real não concluídos |
| 3.11 Independência | Integração autenticada implementada e testada | Duas contas/custódia/autoridade reais e ensaio independente permanecem externos |

O corpus de desenvolvimento existente e as fixtures não foram renomeados como holdout. Não se produziram centenas de variantes de um template para declarar artificialmente concluídas 250 tarefas independentes.

## 15. Riscos residuais e continuidade

1. Implementar pós-condições específicas dos efeitos ainda sem verificador; não há oráculo genérico confiável para cliques arbitrários.
2. Ampliar recuperação de nós com múltiplos efeitos, sem repetir prefixos já executados.
3. Estender o contrato de resultados remotos e o fluxo CLI com observação entre planejamentos.
4. Curar corpus representativo e avaliar modelos sob autorização, com conjuntos reservados de custódia distinta.
5. Qualificar distribuição final, dependências nativas, perfil inicial e rollback com dados representativos consentidos.
6. Medir latência/custo representativos e utilidade da memória; resultados de suíte não substituem essas medidas.
7. Validar áudio humano, interrupção e pilotos em aplicativos/contas de teste; Chromium de fixture não cobre esses cenários.
8. Empacotar ou configurar por bootstrap confiável as dependências externas do produto. O Chromium baixado no cache do desenvolvedor não equivale a um navegador incluído no pacote assinado; o perfil gerenciado tem caminhos próprios.

As restrições de infraestrutura não justificam considerar dívida de implementação concluída. Os mecanismos que continuam conservadoramente bloqueados não são falhas escondidas, mas também não constituem capacidades entregues.

## 16. Reprodução e evidências finais

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
.venv/Scripts/python.exe app/scripts/compare_durable_recovery.py --source-root . --output COMPARACAO_NOVA.json
.venv/Scripts/python.exe app/scripts/qualify_runtime.py --native --output DIRETORIO_NOVO
```

Usar diretório novo para não sobrescrever evidências. Não executar testes nativos Qt concorrendo com a regressão completa. Manter fontes congeladas. Não usar os exemplos para autorizar modelos pagos ou publicação.

Os resultados finais, contagem, digest e snapshot aprovado são registrados no fechamento abaixo, após o término dos gates. Os relatórios de integração reprovados permanecem preservados.

## 17. Fechamento verificado

Evidências de aceitação: [qualificação local](../research/consolidation-v2/acceptance/qualification.json), [gate de engenharia](../research/consolidation-v2/acceptance/gate.json) e [resumo](../research/consolidation-v2/completion-summary.json).

| Verificação | Resultado observado |
| --- | --- |
| Suíte Python completa | **1262 testes aprovados**, 235,108 s informados pelo unittest |
| CODE_READY / MAIN_READY | **True / True** |
| Fontes estáveis durante a qualificação | **True** |
| Qualificação local completa | **True**, todos os sete grupos executados passaram |
| Typecheck React | Aprovado |
| Testes React | **77 aprovados**, 13 arquivos |
| Build da interface | Gerado pelo comando oficial; carimbo e contrato aprovados |
| Chromium real / observadores | Aprovado, inclusive navegação e digitação pelo runtime |
| CLI / retomada | Aprovado, criação real e ausência de repetição na retomada |
| Assinatura / slots / rollback | Aprovado em fixtures, com RSA-PSS e chaves efêmeras |
| Qt / retomada convencional | Aprovado; 10 capturas, console vazio |
| Qt / artefato | Aprovado; 11 capturas, console vazio; auditoria semântica corretamente parcial |
| Produção / avaliação independente reais | **Não aprovadas** |

Digest do gate, definição 2: `2335d93dc6ef69596c10fde0ef12b2dc91b834c527f710e481ab2c7af0b4962e`.

Fontes aprovadas preservadas em [acceptance-sources.zip](../research/consolidation-v2/acceptance-sources.zip), com [627 hashes de arquivos](../research/consolidation-v2/acceptance-sources.json). Todos foram reconferidos após o gate e permanecem iguais. Esse é o snapshot de fechamento; os snapshots intermediários não são a entrega final. O build versionado é verificado separadamente pelo carimbo, não incluído nesse ZIP de fontes.

A captura `acceptance/native-artifacts/artifact-card.png` foi inspecionada visualmente: identidade preservada e cartão do PDF utilizável. A sonda intercepta a abertura externa para conferir o alvo; não afirma ter testado um visualizador PDF pessoal.

O endpoint local Ollama `127.0.0.1:11434` não respondeu no prazo de dois segundos na verificação autorizada de recursos locais. Isso não prova ausência de instalação, mas não forneceu uma alternativa pronta de inferência gratuita. Nenhum serviço/modelo foi iniciado ou baixado nessa verificação.

Foram preservados os gates de integração com `source_unchanged=false`; não foram promovidos a aprovação. A última execução tem fontes estáveis e todos os checks aprovados. O resumo também conserva avisos reais dos testes: um `ResourceWarning` de arquivo não fechado e a depreciação de `Image.getdata` no Pillow. Eles não reprovaram a suíte, mas não foram ocultados como maturidade de produção resolvida.

O conjunto passou de 1154 para 1262 testes Python. O acréscimo de cobertura não é usado como medida de inteligência. A evidência funcional de recuperação é o experimento pareado v2, com os limites e a latência explicitados na seção 5.

Não houve commit/push. O checkout continua com alterações locais anteriores e deste incremento. A matriz da seção 14, inclusive seus estados parciais, continua válida: aprovação dos gates não transforma as 20 ações sem verificador específico, o corpus representativo ainda incompleto ou os requisitos externos em capacidades concluídas.
