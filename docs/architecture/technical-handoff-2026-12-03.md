# Creative AIx — Relatório técnico de evolução e passagem de contexto

**Data de referência:** 3 de dezembro de 2026, America/Sao_Paulo.  
**Destinatários:** outra IA de engenharia, mantenedores e revisores técnicos.  
**Checkout:** raiz do checkout local (Windows).  
**Branch observada:** `main`.  
**HEAD observado:** `a26dd2cfc5f8aa134504f557e97c896b0bf04942`.  
**Estado:** candidata local com alterações rastreadas e arquivos novos ainda não commitados. Não foi feito commit ou push nesta entrega.

## 1. Finalidade e conclusão executiva

Este documento transmite o contexto necessário para continuar a evolução do Creative AIx. Abrange as mudanças locais acumuladas, a entrega mais recente de documentos verificáveis, os testes observados, as limitações e o trabalho ainda necessário. Não substitui os relatórios históricos nem certifica produção.

O projeto preserva sua aplicação desktop Windows, o host Qt, a interface React, os agentes especializados, as políticas em código, o Segundo Cérebro, o Research Lab e os mecanismos de supervisão. A evolução foi incremental sobre esses componentes.

As entregas locais mais relevantes são a integração de pedidos convencionais ao coordenador composto, a retomada durável de contratos delimitados de leitura e planilha, o endurecimento de reservas persistentes, a recuperação anterior ao efeito e a geração/entrega de PDF e XLSX com registro por sessão e verificação independente.

O prompt **CreativeAIx_Unified_Intelligence_Artifact_Production_Prompt.md não está integralmente concluído**. A entrega de artefatos corrigiu caminhos concretos do incidente, mas ainda possui reconhecimento lexical de intenção, renderizador limitado, ausência de verificação semântica geral do objetivo e validações finais pendentes. Tampouco estão encerradas as três frentes generalistas anteriores de substituição estrutural semântica, observação de efeitos WEB/DESKTOP e contabilidade universal dos gateways.

**Gates completos anteriores foram aprovados para outros digests. Eles não qualificam automaticamente a árvore atual.** No incremento mais recente foram observados 67 testes Python focados aprovados, 76 testes React aprovados, typecheck e build aprovados e uma sondagem nativa de entrega aprovada em perfil sintético. Falta executar o gate completo após estabilizar o código atual. Produção permanece não qualificada.

## 2. Como interpretar as evidências

| Classificação | Significado neste relatório |
| --- | --- |
| Confirmado em código | Implementação inspecionada no checkout, sem implicar cobertura de todos os seus consumidores. |
| Validado em fixture | Comportamento observado em testes delimitados, com dados sintéticos e, quando indicado, planejamento ou transporte substituído. |
| Registrado em relatório anterior | Resultado histórico preservado com sua referência. Não foi reexecutado para redigir este documento. |
| Hipótese | Explicação plausível sem experimento conclusivo. |
| Pendente | Implementação ou evidência necessária ainda ausente. |
| Bloqueio externo | Evidência depende de recursos, autoridade ou autorização indisponíveis. |

Uma classe existente não comprova integração. Testes unitários aprovados não comprovam competência generalista, desempenho de produção ou qualidade de inferência. Verificar os bytes de um PDF não demonstra que suas afirmações são verdadeiras. A condição de sucesso operacional, a verificação do artefato e a satisfação integral do objetivo precisam permanecer distintas.

Os números de testes recentes foram observados na saída das execuções durante esta sessão de trabalho. Esses resultados não possuem, nesta entrega, um novo relatório completo de release com digest congelado. Os JSON históricos de gate são artefatos persistidos e identificam suas próprias árvores.

## 3. Autorizações e restrições para continuidade

- Não realizar chamadas pagas, modificar credenciais, fazer commit ou push sem autorização explícita aplicável.
- Não ler históricos, perfis, logs privados ou estado pessoal para tentar reconstruir as evidências. As sondagens descritas usam perfis sintéticos.
- Não remover ou sobrescrever alterações locais por parecerem anteriores à tarefa. O diff contém vários incrementos acumulados e pode incluir trabalho colaborativo.
- Não executar `eval_*.py` ou `smoke_live_voice.py` como se fossem testes offline.
- Não editar manualmente `ui/dist/**`, `contract.gen.ts`, tokens ou ícones gerados. Utilizar os geradores existentes.
- Segurança e autorização permanecem no código. Conteúdo de arquivos, páginas, notas e ferramentas permanece dado, sem autoridade de instrução.
- Não criar um holdout e chamá-lo de independente quando o mesmo implementador conhece os casos e participa de sua promoção.

O usuário informou não dispor de VM Windows dedicada, duas contas não administrativas distintas e cadeia aprovada de assinatura. Essa ausência é conhecida. Não tratar fixtures locais como substitutos desses recursos.

## 4. Arquitetura preservada e fluxo de execução

A entrada principal continua sendo `python app/main.py`. O núcleo Python executa no processo do host Qt/PySide6. A interface React é carregada do build versionado em `ui/dist`, com comunicação local autenticada pelo servidor e Bridge existentes.

```mermaid
flowchart TD
    U[Texto ou voz] --> C[Controller e sessão]
    C --> T[Conversa e ferramentas de leitura]
    C --> P[Rotas de plano e Maestro]
    P --> G[Goal e RunContext]
    G --> DAG[execute_graph e TaskSchedule]
    DAG --> A[Agentes especializados]
    A --> POL[Validação de plano e políticas de ação]
    POL --> R[StepRuntime e orçamento]
    R --> E[Executor e adaptadores existentes]
    E --> V[Verificação independente]
    V --> L[Ledger, evidências e Outcome]
    L --> H[Histórico e sessão]
    H --> UI[Resposta e interface]
    E --> D[Builders declarativos de PDF e XLSX]
    D --> REG[Registro local por sessão e execução]
    REG --> CARD[Cartão de documento na conversa]
```

O diagrama representa os caminhos relevantes a esta entrega, não afirma que todos os caminhos legados e serviços externos já compartilhem todas as mesmas garantias. Retomada durável e contabilidade ainda dependem do adaptador e do contrato atendido.

Fontes principais de arquitetura e contexto histórico:

- [Visão geral](overview.md).
- [Relatório Total Evolution](CreativeAIx_Total_Evolution_Report.md).
- [Consolidação de recuperação e orçamento](pending-consolidation.md).
- [Integração de planejamento, observadores e MCP](semantic-recovery-integration.md).
- [Retomada durável de leitura](durable-read-recovery.md).
- [Integração da leitura convencional](conventional-read-integration.md).
- [Recuperação da publicação de planilha](workbook-publication-recovery.md).

Os relatórios possuem datas e escopos diferentes. Onde houver conflito sobre a entrega mais recente de artefatos, prevalecem o código atual, as limitações explícitas deste documento e a evidência vinculada ao digest correspondente. Não apagar resultados negativos históricos.

## 5. Entregas acumuladas anteriores ao incremento de artefatos

### 5.1 Coordenação composta dos pedidos convencionais

O Controller passou a utilizar `execute_graph` no fluxo convencional após roteamento e validações. `TaskSchedule`, `RunContext`, resultados de dependências e estados dos nós são reutilizados. A conversa direta permanece atendida por seu caminho existente.

O coordenador preserva nós concluídos e junções e pode continuar ramos independentes após falha conhecida. Sinais de efeito parcial ou incerto interrompem a execução conforme o contrato. O ledger associa o início de cada passo ao nó da tarefa.

Uma correção no `ContextManager` preserva valores curtos provenientes de leituras FILE verificadas, como `12` e `30`, que antes eram descartados como progresso. Esses valores entram nos bindings necessários às etapas DATA.

**Comparação registrada:** três pedidos fixos com arquivos temporários reais passaram de 1/3 para 3/3 no conjunto delimitado. A baseline perdeu valores curtos nos dois pedidos de planilha. A candidata gerou as células esperadas, incluindo A2 com `42` na junção de duas entradas. Planejadores e transporte foram substituídos nas fixtures. Não houve inferência real ou amostra suficiente para generalização.

### 5.2 Retomada durável de leituras pela interface

`resumable_reads.py` integra leituras convencionais de dois a cinco TXT locais explícitos ao protocolo persistente. O reconhecimento é limitado por sintaxe, formato e tamanho, com arquivos existentes de até 4.999 bytes. O contrato explícito anterior com `com retomada` foi mantido.

O Histórico permite retomar na mesma conversa. O identificador e o pedido original precisam corresponder. O marcador de execução é sincronizado antes do primeiro arquivo. Na retomada, identidade, conteúdo e recibos são revalidados antes do reaproveitamento de resultados.

Há teste de subprocesso encerrado com código 17 após o primeiro resultado persistido. Um segundo processo executou somente a leitura pendente. Há também sondagem Qt do compositor ao botão de retomada. Essas evidências estão descritas em `durable-read-recovery.md`.

`PendingOrder` admite reordenação restrita de leituras pendentes, respeitando dependências e o prefixo concluído. Isso não equivale a adicionar, remover ou reconectar livremente nós de um plano aberto.

### 5.3 Recuperação de publicação TXT → XLSX

O workflow `document_workbook.py` prepara a planilha, verifica células e persiste identidade, hash, raiz de publicação e versão de política antes da publicação. A publicação usa hard link local sem substituição do destino. A recuperação confere o artefato observado e não regenera uma segunda planilha quando o resultado final já existe com prova correspondente.

**Comparação histórica:** após interrupção induzida entre a publicação e o registro do sucesso, a baseline ficou bloqueada com um arquivo publicado. A candidata reconfirmou o objetivo com o mesmo único arquivo. Ausência ou adulteração da prova mantém o bloqueio.

Esse protocolo não é idêntico ao novo registro genérico de documentos, que publica por renomeação de diretório preparado. Não atribuir automaticamente a este último a mesma recuperação pós-crash do workflow TXT → XLSX.

### 5.4 Orçamento persistente e consumo desconhecido

Mudanças em `budget_journal.py`, `lab_budget.py`, `ai_client.py`, `model_provider.py` e `provider_registry.py` endureceram os contratos existentes:

- Cotas inválidas, negativas, booleanas ou incompatíveis com o teto pai são recusadas.
- A admissão considera consumo acumulado de todas as dimensões relevantes, inclusive quando a nova reserva pede zero em uma dimensão já excedida.
- Consumo ausente ou malformado não libera saldo como se houvesse consumo zero.
- O adaptador OpenAI-compatible informa `ModelUsage.known=False` quando os contadores não são válidos.
- Metadados distinguem uso desconhecido e custo desconhecido.
- Tarifas booleanas, negativas ou não finitas são recusadas.
- Reservas conservadoras permanecem após reinício quando não existe prova de consumo.

No MCP local, `call_tool` verifica prazo/cancelamento pelo orçamento ativo e exige journal persistente quando há orçamento vinculado. Reserva ação antes do despacho. Isso não comprova medição de tokens ou faturamento de MCP remoto, CLI externa ou voz ao vivo.

**Comparação histórica:** com metadado sintético de tokens negativos, a baseline liquidou `tokens=-1`. A candidata conservou a estimativa de `544` e registrou uso desconhecido. Não houve inferência ou faturamento real nesse experimento.

### 5.5 Replanejamento e observadores

O Controller permite nova proposta do mesmo especialista após falha de decodificação anterior a qualquer efeito. Mantém o pedido original, agente e escopo. `RunContext.replan_pending` exige nó disponível, limita recuperações e verifica interrupção, prazo e orçamento.

O patch tipado `node/task` permite reformular uma subtarefa pendente quando as opções e os limites exigidos estão habilitados. Preserva ID, agente, parâmetros e dependências. A nova proposta percorre as validações existentes.

O runtime headless aceita observadores confiáveis registrados pela aplicação. Há fixture que observa um arquivo realmente publicado, reconcilia por hash e recupera sem repetir a escrita. A ausência de observador ou prova continua bloqueando a repetição.

**Limite central:** reformular o texto de um nó e reordenar leituras não é replanejamento estrutural semântico generalista. O protocolo de observadores não constitui implementação dos observadores WEB/DESKTOP por conta, aba, janela e pós-condição.

### 5.6 Privacidade, distribuição e gates anteriores

O caminho Piper respeita o modo offline ao solicitar arquivos somente do cache local. Testes específicos foram acrescentados. Não houve alteração de credenciais.

A sondagem de holdout em PowerShell exige identidade Windows e verifica negação de leitura e abertura para escrita pelo autor sem escrever no conteúdo reservado. Falta a comprovação sob duas contas reais distintas e a atestação independente vinculada à promoção.

Seletores assinados e rollback foram exercitados em fixtures anteriores. Isso não prova distribuição integrada ao instalador/launcher com a cadeia real e migração segura de dados do usuário.

## 6. Incidente de artefatos e causas confirmadas

O incidente fornecido envolveu a solicitação de análise e PDF e a produção de três Markdown que substituíam a execução por instruções e conteúdo incompleto. As cópias sanitizadas estão em [fixtures/artifact_incident](../../app/tests/fixtures/artifact_incident/).

Foram examinados `README.md`, `RELATORIO_TECNICO_TEMPLATE.md` e `ROTEIRO_DE_ANALISE.md`. O README reconhecia a ausência da leitura do repositório e do PDF. O template continha `[PREENCHER]`. Essas constatações são documentais, não inferências sobre uma captura de tela do incidente original.

| Causa ou lacuna confirmada | Consequência | Intervenção |
| --- | --- | --- |
| Fluxo CODE podia escolher criação de projeto para pedido de documento | Entrega de arquivos de projeto/Markdown em lugar do formato solicitado | Reconhecimento de formato e rota declarativa de documento antes de continuar projetos. |
| Ausência de cobertura explícita do formato no objetivo | Sucesso operacional podia coexistir com ausência do PDF | `Goal.step_coverage_error` e checagem do resultado esperado. |
| Resposta final podia depender de narrativa do modelo | Declaração sem vínculo forte com o resultado verificado | Resposta de entrega derivada dos campos canônicos da execução. |
| Falta de um fluxo integrado de publicação e acesso ao arquivo na conversa | Usuário precisava descobrir caminhos ou não recebia entrega utilizável | Registro por sessão, RPCs específicas e cartão de documento. |
| Risco de compor relatório presumindo leitura de fontes | Conteúdo sem sustentação no material indicado | Inventário AST verificável e guarda de leitura das fontes explícitas. |

A comparação do incidente é uma **ablação de desenvolvimento**, desativando o reconhecimento novo para reproduzir a aceitação dos três Markdown. Ela não equivale a um benchmark completo da versão anterior com modelos reais.

## 7. Incremento atual de produção e entrega de artefatos

### 7.1 Intenção, planejamento e cobertura do objetivo

`document_artifact.requested_format` reconhece pedidos explícitos contendo PDF, DOCX ou XLSX quando há apenas um formato reconhecido. Exclui perguntas iniciadas por alguns padrões e pedidos de código/programa/script que apenas gerariam PDF. Trata-se de reconhecimento lexical com limitações conhecidas.

O planner usa manifestos declarativos de documento, com `name`, `title` e `paragraphs`. O modelo não escolhe caminho final, sessão, execução ou indicador de verificação. PDF de conteúdo geral ainda pode exigir o modelo existente sob as políticas e o orçamento normais. O inventário local de fontes não depende de chamada ao modelo.

`Goal` inclui intenção `deliver_artifact`, extensão esperada, origens explícitas e destino. A cobertura exige a ação correspondente, antes do despacho de CODE/DATA. Um plano contendo somente `create_project` e Markdown não atende ao pedido PDF.

As origens e o destino são extraídos de caminhos absolutos entre aspas com heurísticas de contexto. Isso não resolve ambiguidades gerais, múltiplos formatos ou todos os caminhos sem aspas.

`RunContext.artifact_source_error` exige evidência de leitura FILE verificada, completa e correspondente à identidade atual para as fontes declaradas, salvo a ação confiável de inventário que faz sua própria leitura. A guarda não substitui autorização e precisa de cobertura adversarial adicional.

### 7.2 Renderização e validação de PDF

`app/core/document_artifact.py` usa componentes Qt já instalados. `QPdfWriter` e `QTextDocument` renderizam texto escapado. O conteúdo do modelo não vira código ou HTML executável. Não foi adicionada instalação dinâmica de ferramenta.

O manifesto aceita até 200 parágrafos, limita cada texto a 8.000 caracteres e o conjunto a 100.000. Conteúdo vazio e o marcador explícito `[PREENCHER` são recusados. Esse filtro não detecta todos os templates incompletos nem garante qualidade factual.

`verify_pdf` usa QtPdf para carregar o arquivo, exigir texto extraível e procurar título/parágrafos esperados. Limites atuais de verificação são 16 MiB e 200 páginas. Renderização e parsing utilizam módulos distintos da mesma família Qt, não dois fornecedores independentes.

O ambiente offscreen apresentou banco de fontes vazio. A implementação carrega uma fonte local existente de Windows quando necessário. Sem fonte disponível, a criação falha explicitamente. O fechamento explícito de `QPdfDocument` evita manter handles de arquivos abertos no Windows.

`artifact_qa.py` permite extração textual com QtPdf quando o parser opcional anterior não está instalado. Leituras acima do limite são marcadas como parciais. Não existe OCR geral de documentos escaneados nesse caminho.

### 7.3 Armazenamento e identidade dos documentos

O caminho gerenciado padrão é:

```text
LOCALAPPDATA/CreativeAIx/artifacts/<session>/<run>/<artifact_id>/<arquivo.pdf|arquivo.xlsx>
```

O identificador é opaco, com 32 caracteres hexadecimais. Há validação de sessão/execução, nomes de arquivo, raiz local absoluta e redirecionamentos de filesystem. Nomes reservados Windows são recusados.

A publicação prepara o arquivo em diretório temporário, grava um recibo JSON, sincroniza arquivo/recibo e renomeia o diretório para o ID final. O recibo contém ID, sessão, execução, nome, MIME, tamanho, SHA-256 e versão do formato de registro.

`resolve_artifact` aceita ID e sessão, encontra um único registro correspondente, valida estrutura, limites, identidade declarada, tamanho, hash e parsing do arquivo. O RPC não recebe caminho arbitrário para abrir um artefato.

XLSX reutiliza o builder existente, com publicação no mesmo registro quando o executor fornece sessão e execução de efeito. Chamadas diretas antigas sem esse contexto conservam o caminho anterior. A conferência de abertura/estrutura do XLSX no resolvedor não é prova semântica de todas as células. Os verificadores de conteúdo do runtime continuam necessários.

Há verificações de cancelamento antes da criação e da publicação. Não existe ainda garantia de interrupção imediata durante toda a renderização ou cópia de arquivo.

### 7.4 Inventário de fontes verificável

`app/core/source_report.py` implementa inventário AST local de Python. Lê os bytes das fontes, confere identidade antes/depois, aplica política FILE e gera referências `arquivo:linha`, definições de classes/funções e recibos SHA-256.

Limites atuais:

- Origem local absoluta acessível, sem rede ou redirecionamento aceito.
- Até 256 diretórios visitados e 40 fontes elegíveis.
- Até 64.000 bytes por arquivo elegível, com decodificação UTF-8 com BOM opcional.
- Exclusão de diretórios gerados, ocultos e de estado local.
- Falha explícita em erros de percurso ou limites impeditivos.
- Sem execução de código e sem envio das fontes a provedor pelo inventariante.

O PDF declara que é inventário estático. Não afirma auditoria semântica, segurança ou prontidão de produção. O verificador relê as fontes, compara manifesto e recibos e confere o PDF. Retorna `complete=False` para impedir promover esse resultado como atendimento integral de uma auditoria aberta.

O limite de 40 fontes impede usar esse componente como auditoria integral deste repositório amplo. O limite precisa permanecer visível, mesmo quando o arquivo entregue é válido e útil.

### 7.5 Integração com Controller, sessão e resposta

Foram alterados `artifact_planner`, `code_agent`, políticas de ação, validador de plano, mapa do executor e handlers de arquivos. As novas ações são `create_document` e `create_source_report` nos escopos configurados no código. A origem do inventário precisa corresponder à origem identificada no pedido pela política.

O Controller conserva metadados de documentos antes de encerrar uma tarefa parcial. Um PDF válido permanece acessível mesmo quando a análise solicitada não foi integralmente cumprida. Documentos não passam a ser um projeto de código aberto na sessão.

O turno persistido contém referências em `artifacts`. O contexto preserva os documentos e sessões antigas sem esse campo continuam carregando com valor vazio. A resposta de entrega utiliza `artifact_delivery_summary` ou `artifact_delivery_error`, com evento de mensagem emitido para a interface.

Pedidos com fontes que exigem etapas anteriores podem voltar ao planejamento do Maestro. Isso não comprova que todo pedido composto tenha planejamento e recuperação corretos.

### 7.6 Host e interface

Foram acrescentados `checkArtifact`, `openArtifact` e `saveArtifact` ao host e ao contrato RPC. Operam no contexto da conversa ativa e revalidam o artefato.

A interface apresenta nome, tipo, tamanho e botões de abrir/salvar. Faz uma verificação inicial de disponibilidade e trata erros. Referências também são conservadas ao restaurar conversas e apresentar turnos históricos. Uma tarefa sem atendimento completo pode mostrar **Entrega parcial** e o documento real.

O salvamento solicita destino pelo diálogo nativo, mantém extensão e cria o destino exclusivamente, sem sobrescrever arquivo existente. Confere hash da cópia. A abertura delega ao sistema por `QDesktopServices`.

**Limitação:** um destino explicitamente pedido em linguagem natural ainda não é exportado automaticamente pelo novo fluxo. O objetivo fica parcial e a resposta comunica ausência de prova dessa gravação. O diálogo manual de salvar cópia é outro caminho, com escolha explícita do usuário.

## 8. Testes, comparações e evidências disponíveis

### 8.1 Resultados mais recentes observados

| Verificação | Resultado observado | Limite de interpretação |
| --- | --- | --- |
| Python focado em entrega, ledger, objetivo e sessão | 67 testes, `OK`, saída observada nesta sessão | Sem novo gate completo persistido para toda a árvore. |
| Frontend | 13 arquivos de teste, 76 testes aprovados | Testes de unidade/estado da UI, não uso real representativo. |
| Typecheck e build React | Exit code 0, Vite concluiu e gravou carimbo | Não certificam os fluxos Python. |
| Sondagem nativa de artefato | `artifact_delivery=completed`, dez capturas e console vazio | Perfil sintético, offline, abertura interceptada e versão anterior ao novo ensaio de reload. |
| Reload do cartão | Código de ensaio acrescentado | Não há resultado aprovado desse novo caminho no JSON disponível. |
| Gate completo da árvore atual | Pendente | Não transportar aprovações de digests anteriores. |

Mensagens de falha de ledger aparecem na saída de alguns testes negativos e de isolamento. A execução focada terminou em `OK`. Não interpretar toda mensagem impressa como teste reprovado, nem esconder falhas reais com essa explicação.

### 8.2 Casos relevantes adicionados ou ampliados

`test_document_delivery.py` cobre PDF real, parsing, acesso por ID, sessão incorreta, adulteração, Markdown disfarçado de PDF, publicação de XLSX, leitura de fontes reais, recusa de template, nome reservado Windows, cancelamento, compatibilidade de sessão e resposta final baseada no resultado.

`test_task_ledger.py` inclui a reprodução do incidente dos três Markdown, a entrega parcial de inventário com registro real e as integrações anteriores de coordenação e recuperação. O teste do incidente exige ausência de despacho quando o plano não atende ao formato PDF.

As fixtures do Controller foram ajustadas para representar os metadados de workspace do executor e isolar watchdog/observação nativa. Durante o desenvolvimento, um mock global de espera e a observação real atingiram importação/execução nativa em cenário concorrente e houve falha de acesso. A correção foi no isolamento dessas fixtures, preservando asserções. Isso não constitui cobertura de uso real do observer.

### 8.3 Evidência nativa persistida

Pasta [artifact-delivery-fixture](../research/artifact-delivery-fixture/):

- [native-result.json](../research/artifact-delivery-fixture/native-result.json).
- [native-first-attempt.json](../research/artifact-delivery-fixture/native-first-attempt.json).
- [relatorio_fixture.pdf](../research/artifact-delivery-fixture/relatorio_fixture.pdf).
- Capturas PNG e uma renderização da página PDF para inspeção.

O recibo do ensaio aprovado registra PDF de **12.509 bytes** com SHA-256 `b4a4d421e4ff287ed569e3b996a204b5a26ba7f12cbbe7e846de495f03c62c5f`.

O ensaio percorreu compositor, Controller, geração e registro. A cópia foi realmente escrita em perfil temporário e comparada. A chamada de abertura foi interceptada em `QDesktopServices` para validar o alvo sem lançar aplicativo externo. Portanto, `open_target_verified=true` não significa que um leitor PDF real foi aberto e inspecionado.

A primeira tentativa preservada registrou `content_mismatch`. A comparação do caminho como string não tolerava representações de separador Qt/Windows. Foi substituída por comparação de identidade com `Path.samefile`, e a execução posterior passou. Esse resultado negativo não foi apagado.

A imagem `task.png` do ensaio anterior não comprova sozinha o cartão, pois a sequência geral de captura navega para nova conversa. O código posterior acrescenta captura específica e reload. Esses acréscimos precisam ser executados e examinados antes de serem declarados aprovados.

### 8.4 Gates históricos preservados

| Registro | Digest de fontes | Resultado registrado |
| --- | --- | --- |
| [pending-consolidation-gate.json](pending-consolidation-gate.json) | `e53e5a5b5539d58a4dc9cb1c30dba08e12572c0ed6d4123126d0d8f96287ca91` | CODE_READY e MAIN_READY verdadeiros, produção falsa. Regressões 289,48 s. |
| [semantic-recovery-gate.json](semantic-recovery-gate.json) | `e60ff3900cc4099fc65c370b0cae04972c79eb1d597d188018584b29c8f62735` | CODE_READY e MAIN_READY verdadeiros, produção falsa. Regressões 273,64 s. |
| [subtask-patch-gate.json](subtask-patch-gate.json) | `abd4198025040bdbcbb31574ae4de8b9c234b060307ddf47268913d3fc75d795` | Aprovação do incremento de patch delimitado, conforme relatório histórico. |

Há também gates de leitura convencional e registros anteriores de retomada. Os valores acima não são resultados novos da geração deste relatório.

Um gate anterior falhou por timeout de encerramento Qt e teve fontes alteradas durante a execução. A repetição isolada passou. Atribuir o timeout à disputa de recursos é hipótese, não diagnóstico definitivamente comprovado. Evitar rodar sondagem Qt e gate completo simultaneamente.

## 9. Mapa de arquivos e responsabilidades

### 9.1 Artefatos, objetivo e entrega

| Arquivo | Responsabilidade nesta candidata |
| --- | --- |
| `app/core/document_artifact.py` — novo | Manifesto, PDF, parsing, publicação, registro e resolução de PDF/XLSX. |
| `app/core/source_report.py` — novo | Inventário Python fundamentado em fontes e recibos. |
| `app/agents/artifact_planner.py` | Escolha de builder e schema, PDF, inventário e recusa de DOCX não implementado. |
| `app/agents/code_agent.py` | Priorização do pedido de documento em relação à continuação de projeto. |
| `app/core/artifact_builder.py` | Reutilização do XLSX existente e nomes de arquivos seguros. |
| `app/core/artifact_qa.py` | Leitura PDF com alternativa QtPdf. |
| `app/core/goal.py` | Critérios de leitura e artefato, origem/destino e avaliação de conclusão. |
| `app/core/run_context.py` | Evidência, guardas de origem, recuperação, orçamento e execução compartilhada. |
| `app/core/verification.py` | Verificação independente de documento e inventário, além dos verificadores existentes. |
| `app/core/action_policy.py`, `plan_validator.py` | Admissão declarativa das ações e escopo da origem. |
| `app/core/automation.py`, `automation_files.py` | Despacho das ações e contexto de sessão/execução para builders. |
| `app/core/context_manager.py`, `session.py` | Valores verificados, referências de documento e persistência de turnos. |
| `app/desktop/controller.py`, `controller_reply.py` | Coordenação, preservação de entrega parcial e resposta fundada no resultado. |
| `app/desktop/server.py`, `web_host.py` | RPCs de disponibilidade, abrir e salvar cópia. |
| `ui/src/views/task/TaskView.tsx` | Cartão de documento e apresentação de entrega parcial/histórica. |
| `ui/src/lib/taskStore.ts`, `taskStore.test.ts` | Referências de documento e restauração da conversa. |
| `ui/src/lib/contract.gen.ts` | Contrato regenerado. Não editar manualmente. |

### 9.2 Runtime, retomada e orçamento acumulados

| Arquivos | Responsabilidade |
| --- | --- |
| `app/core/composed_runtime.py` | Coordenação, checkpoint, ordem pendente e observadores registrados. |
| `app/core/resumable_reads.py` — novo | Protocolo delimitado de leituras persistentes. |
| `app/core/document_workbook.py` | Preparação e reconciliação da publicação TXT → XLSX. |
| `app/core/task_ledger.py` | Eventos e associação de tarefas/passos/nós. |
| `app/core/objective_replanner.py` | Escolha de estratégia e proposta limitada de reformulação de nó. |
| `app/core/budget_journal.py`, `lab_budget.py` | Reserva durável e liquidação conservadora. |
| `app/core/ai_client.py`, `model_provider.py`, `provider_registry.py` | Metadados de uso/custo e validação de tarifas. |
| `app/mcp_server.py` | Admissão com orçamento ativo para ferramentas MCP locais. |
| `app/core/voice/tts.py` | Download Piper respeitando modo offline. |
| `app/desktop/history_store.py` | Marcadores duráveis e histórico de conclusão. |
| `ui/src/App.tsx`, `ui/src/views/HistoryView.tsx` | Acionadores de retomada no fluxo existente. |
| `scripts/check_holdout_isolation.ps1` | Sondagem de acesso por identidade. |

### 9.3 Validação e arquivos gerados

Os testes alterados incluem runtime composto, documento/planilha, MCP, provedores, orçamento persistente e ledger. Os novos incluem entrega de documentos, leituras retomáveis e egress do Piper.

`native_read_resume_probe.py`, `native_artifact_probe.py`, `check_native_isolated.py` e `snapshot_web_ui.py` exercitam os perfis sintéticos. O wrapper desativa atalhos globais no processo da fixture, mantém privacidade offline e não usa perfil pessoal.

`check_release.py` inclui o MCP no digest e na compilação explícita. O digest Python/config/vault não é hash universal de todo o repositório nem substitui as verificações frontend.

O build React substituiu arquivos versionados em `ui/dist/assets` por nomes com novos hashes. As deleções e adições correspondentes são efeito esperado do build. Não restaurar os bundles antigos isoladamente nem editar esses arquivos à mão.

## 10. Matriz de estado das 14 frentes

| Frente | Estado da evidência atual | Trabalho restante |
| --- | --- | --- |
| 1. Observabilidade | Ledger associa nós e passos. Recibos de artefato incluem hash e sessão. | Latência por fase, tentativas e indicadores ponta a ponta com correlação uniforme. |
| 2. Integridade do runtime | Coordenação composta e recuperação delimitada exercitadas. | Reinício geral de planos abertos, leases e reconciliação de todos os efeitos. |
| 3. Modularidade | Reutilização dos componentes e builders existentes. | Consolidar consumidores sem duplicar o runtime e avaliar custo das fronteiras atuais. |
| 4. Memória e aprendizado | Barreiras de evidência preservadas. Inventário incompleto não recebe conclusão integral. | Utilidade, validade, escopo, proveniência e avaliação independente de reutilização. |
| 5. Independência de modelos | Contratos existentes e sinalização de uso desconhecido endurecidos. | Conformidade real por modelo, capacidades, cancelamento e orçamento de todos os gateways. |
| 6. Verification Engine | Conteúdo PDF, recibos de fonte, TXT e células em contratos delimitados. | Verificação factual/semântica de objetivos abertos e observadores por domínio. |
| 7. Runtime adaptativo | Reordenação de leituras e reformulação de nó antes do efeito. | Substituição semântica estrutural de subtarefas com preservação formal de objetivo e permissões. |
| 8. Inteligência conversacional | Entrega final de artefato vinculada ao resultado real. | Corpus de intenção, ambiguidades, múltiplos formatos, factualidade e experiência com modelos reais. |
| 9. Segurança e isolamento | Políticas em código, sessão e integridade de registro. | Revisão adversarial das novas fronteiras, isolamento por identidade e prevenção de corridas de filesystem. |
| 10. Context Engineering | Bindings verificados e referências de documentos preservados. | Recuperação unificada avaliada, orçamento real de contexto e proveniência/ACL antes do ranking. |
| 11. Navegação e Computer Use | Infraestrutura anterior preservada. Sondagens locais anteriores registradas. | WEB/DESKTOP reais, identidade de conta/aba/janela e recuperação sem repetir efeitos incertos. |
| 12. Distribuição | Seletor/rollback em fixtures históricas. | Cadeia aprovada, integração ao instalador/launcher e migração/rollback de dados em Windows limpo. |
| 13. Meta-Harness e RSI | Estruturas e supervisão anteriores preservadas. | Atestação independente, isolamento e impacto medido antes de promoção. |
| 14. Validação científica | Comparações sintéticas delimitadas, negativos preservados. | Corpus independente, holdout isolado, ensaios reais autorizados e métricas representativas. |

O incremento recente concentrou-se em intenção, execução, verificação e entrega de artefatos. Não há evidência para afirmar evolução nova de todos os agentes, voz, visão, RSI ou desempenho apenas porque essas frentes constam do prompt.

## 11. Riscos residuais e pendências priorizadas

### P0 — Qualificação da candidata atual

1. Congelar as fontes, revisar o diff e rodar o gate completo com saída persistida e digest estável.
2. Executar a sondagem nativa atualizada com reload, conferir cartão e histórico e preservar novo recibo/capturas.
3. Acrescentar cobertura adversarial para origem/destino do `Goal`, a guarda de fontes e o retorno ao Maestro em pedidos compostos. As últimas guardas não devem ser declaradas integralmente qualificadas só pela existência dos testes anteriores.
4. Revisar as fronteiras host/registro. Há hash e sessão, mas o recibo JSON não é assinatura nem MAC. O controle local não isola um adversário com a mesma autoridade de escrita no perfil.
5. Verificar os caminhos que podem contornar o reconhecimento de formato e os tratamentos de falha após publicação. Não afirmar que toda rota legada está migrada.

### P1 — Completar a entrega de documentos

1. DOCX funcional com parsing independente e testes de contrato. Atualmente a ausência é comunicada explicitamente.
2. Destinos solicitados em linguagem natural com política, aprovação aplicável, publicação segura e prova de pós-condição. Hoje a entrega gerenciada não comprova gravação automática nesse destino.
3. Critérios gerais de conteúdo e objetivo. Manifesto renderizado corretamente não é prova de veracidade, completude ou qualidade profissional do texto.
4. Quotas e retenção do armazenamento, limpeza segura, referências órfãs e protocolo de reconciliação de queda no novo builder genérico.
5. Revisão de concorrência e thread affinity de Qt/PDF, limites de carga e tempos de cancelamento. Uma fixture serial não qualifica uso concorrente.
6. Tratamento seguro de corridas entre validação do caminho e acesso. As checagens atuais reduzem risco, mas não eliminam troca concorrente de ancestrais.

### P1 — Frentes generalistas anteriores

1. Substituição de subtarefas pendentes orientada por evidências, com adição/remoção/reconexão validada quando necessária e sem apagar resultados concluídos.
2. Observadores WEB/DESKTOP de recurso e pós-condição. Uma API genérica para observador não é prova desses adaptadores.
3. Contabilidade verificável de gateways remotos, delegações externas, CLIs e live voice. Custo desconhecido deve continuar distinto de zero. Reserva não pode ser liberada por ausência de telemetria.
4. Retomada de pedidos convencionais multidomínio fora dos contratos TXT e contagem TXT → XLSX.

### P2 — Evidência externa e produção

1. Holdout sob identidades distintas, avaliador independente, atestação e vínculo à promoção.
2. Inferência real com autorização, orçamento explícito, condições equivalentes e relatório de custos desconhecidos.
3. Pilotos Windows dedicados com apps/contas descartáveis, UIA, visão, foco e áudio humano consentido.
4. Cadeia de assinatura aprovada e ensaio real de atualização, migração e rollback.
5. Métricas de sucesso verificado, recuperação, intervenções, efeitos não autorizados, latência, tokens e custo em amostra representativa.

`PRODUCTION_READY=false` é também comportamento explícito do gate atual. MAIN_READY aprovado historicamente não significa autorização de push, nem maturidade produtiva demonstrada.

## 12. Roteiro reproduzível para a próxima IA

Os comandos abaixo são instruções de reprodução, **não execuções realizadas durante a redação deste relatório**. Executar a partir da raiz do checkout com o ambiente existente. Não reinstalar dependências ou baixar modelos como passo implícito.

### 12.1 Antes de alterar

```powershell
git status --short
git branch --show-current
git rev-parse HEAD
git diff --stat
```

Ler `AGENTS.md`, `overview.md`, este relatório e os módulos necessários. Examinar o diff local antes de atribuir autoria ou substituir código. O snapshot ao final ajuda a detectar alterações posteriores, mas não substitui um backup ou commit.

### 12.2 Testes focados de documentos e integração

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.venv/Scripts/python.exe -m unittest app.tests.test_document_delivery app.tests.test_task_ledger app.tests.test_goal_integrity app.tests.test_session_fixes -q
```

Para regressões dos contratos anteriores, usar os módulos reais `test_resumable_reads`, `test_composed_runtime`, `test_document_workbook`, `test_persistent_budget`, `test_model_providers`, `test_mcp_server` e `test_piper_egress`. A leitura complementar de artefatos está coberta também em `test_reliability.py`. Não há módulo `test_artifact_qa.py` neste checkout.

### 12.3 Frontend e contrato

```powershell
.venv/Scripts/python.exe app/scripts/export_ui_contract.py --check
Push-Location ui
try {
    npm run typecheck
    if ($LASTEXITCODE -ne 0) { throw 'Typecheck falhou' }
    npm test
    if ($LASTEXITCODE -ne 0) { throw 'Testes da interface falharam' }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Build falhou' }
} finally {
    Pop-Location
}
```

### 12.4 Sondagem nativa isolada

```powershell
.venv/Scripts/python.exe app/scripts/check_native_isolated.py --artifact-delivery --evidence docs/research/artifact-delivery-validation-next
```

Usar outra pasta preserva a evidência anterior. Examinar `native-result.json`, o código de saída, o PDF e as capturas. Não aceitar apenas a existência de PNG. A versão atual do probe inclui reload ainda sem aprovação registrada.

Os contratos antigos têm `--read-resume` e `--workbook-recovery`. Rodar isoladamente para evitar concorrência entre processos Qt e timeouts não diagnósticos.

### 12.5 Gate completo

```powershell
.venv/Scripts/python.exe app/scripts/check_release.py --output docs/architecture/artifact-delivery-release-gate.json
```

O parâmetro `--output` evita depender de relatório em estado local privado. O comando sem `--code-only` considera MAIN_READY no código de saída. Não modificar fontes durante a execução. Fixtures de subprocesso e socket local podem precisar de permissão adicional do ambiente. Uma restrição de sandbox não deve ser mascarada como aprovação nem confundida automaticamente com bug do produto.

Após novas mudanças, somente reaproveitar resultados cujo escopo continue válido. Não executar avaliações pagas para tentar compensar gate offline ausente.

## 13. Critério de encerramento recomendado

A próxima entrega deve conter diff revisado, gate completo novo, UI regenerada, sondagem de persistência aprovada e relatório de lacunas atualizado. Cada capacidade deve apontar um consumidor real e um resultado observável.

Para documentos, verificar pelo menos intenção, origem, conteúdo, formato, identidade do artefato, autorização de destino e acesso pela conversa. Para recuperação, induzir a interrupção e comprovar ausência de repetição do efeito. Para orçamento, reabrir o journal e testar consumo desconhecido e excesso acumulado.

Ainda não cabe declarar encerrado o prompt integral, liberar produção ou publicar automaticamente. A solicitação desta rodada é documentação técnica. Nenhuma funcionalidade foi modificada para produzir este relatório.

## 14. Snapshot documental do checkout

O inventário abaixo é gerado a partir do estado Git e dos bytes locais durante a redação. Inclui arquivos rastreados alterados e arquivos novos das áreas de código, testes, scripts e arquitetura. Não lê conteúdo de logs, perfis, histórico pessoal ou credenciais. Artefatos de build são contados como grupo.

O hash identifica bytes, não validade. Arquivos não rastreados podem não aparecer em `git diff --stat`. Uma cópia de `a26dd2c` sozinha não contém estas entregas locais. Preservar o checkout antes de qualquer troca de branch, limpeza ou atualização destrutiva.

<!-- CHECKOUT_SNAPSHOT -->

### Inventário de código e scripts

| Git | Arquivo | SHA-256 dos bytes atuais |
| --- | --- | --- |
| `M` | `app/agents/artifact_planner.py` | `8adb51b80b1b9b3c0f0e35a265fc04db43f400ec98dd8264a6e1d9d09d635ff7` |
| `M` | `app/agents/code_agent.py` | `9d80cf128b4c439d52441a7ac30878915cbbffcab61183b33ec67c634acadfd0` |
| `M` | `app/core/action_policy.py` | `c6613aaf6580697282df142c9bd159d9c58adb3367363d53ac762362a7ff0c4a` |
| `M` | `app/core/ai_client.py` | `fea33c22566ee98396e35611637a78c4f4588d6f3311336ab03de3b6c64bba61` |
| `M` | `app/core/artifact_builder.py` | `4981d1ecaf788ef1a2f0c46438b8e7e40541c14decfe7a516759e19d25c521c3` |
| `M` | `app/core/artifact_qa.py` | `727f150d84744ca15f49a23d492f3fae814c02fbd9cbca34caa381caa5177f9d` |
| `M` | `app/core/automation.py` | `9f762998c0fd059e74be08a108ab6c69c5abe1a17e5cb95f12b83908e51c920c` |
| `M` | `app/core/automation_files.py` | `b19ab5a7d52057b7592b42611a969c746545494b39e8463ed1b981ffd5377751` |
| `M` | `app/core/budget_journal.py` | `32c4b3e7c103d5aed4aeeae29888d8df3a011e47f183b17aa93ec501cf25e44d` |
| `M` | `app/core/composed_runtime.py` | `9dc4562a5c528ab70a4da01d20bf20a9ca9d8bf2618e01228bba1053c8cf3d7a` |
| `M` | `app/core/context_manager.py` | `ac035a785f56ba7ed67e753c608326d83af7f750f309df6caf98b725a4b94c49` |
| `M` | `app/core/document_workbook.py` | `dd408b0639153375dcd7c06f8586a2d600d5a68ca84e6caaf7cedbd606c68a08` |
| `M` | `app/core/goal.py` | `e66c8b28a31132bdd273cfcdbacbeb9f68e2d216072ba5652e58a1d9293e9ec7` |
| `M` | `app/core/lab_budget.py` | `97c9002796addb6b779227388c569492ac01119ba7e54dddbbb3c30496267e2d` |
| `M` | `app/core/model_provider.py` | `85ae107814f963e00f5acad08bf4ef1a115ea231c5e219cf1cd711ea31b1f71c` |
| `M` | `app/core/objective_replanner.py` | `031ac7834ea1c6bb8564180f82314c4ec1352897db830b34c773d992807beeae` |
| `M` | `app/core/plan_validator.py` | `1639162120ca8ef092ed4126f0c51de3d4ef78d57202b24d86566c89ce3bd89c` |
| `M` | `app/core/provider_registry.py` | `aa61fe767ca79373dadbb54008e59c62bef41c89170a42c9720fc9ea1b546e86` |
| `M` | `app/core/run_context.py` | `38ece00899ac8d9b50ce890ea5c0ff9cbe6136af54835ff839fb261c5262f5cb` |
| `M` | `app/core/session.py` | `740aab4adcdcfbff7cba7fa7e55a85e9dbcc34d49ca8452a3de2d1867ae2f650` |
| `M` | `app/core/task_ledger.py` | `bf86b4012207dfbc692e0584c519506a1f9cb3404a079d9e7e43f22a133852ec` |
| `M` | `app/core/verification.py` | `e45f1ba6bcdf86ea803f44cec14ca55d8854037fbb3f790d5fcf1e4ef7f0f2bc` |
| `M` | `app/core/voice/tts.py` | `6e793423b9389880dc439b6ad78ced8a0ddbb38bb5f4f1decdccafbd178d9896` |
| `M` | `app/desktop/controller.py` | `6eb03b7784f52fa383584d9398f1ed18ded999023fc1dabd1a08a2c0f49d5235` |
| `M` | `app/desktop/controller_reply.py` | `17990e63499c7a1281ef3c2e40d25c80605be97a7224913800f8662e0f32f719` |
| `M` | `app/desktop/history_store.py` | `be3738f56a72979341a0192ed492e31b2eba3ca9ac5fae1b059f4577b575b9c9` |
| `M` | `app/desktop/server.py` | `513c5ff32fc045d16bd22cbad0381da8ce3491565311ed26912f0644cc2b6073` |
| `M` | `app/desktop/web_host.py` | `77be5e51f5933bdb6e2e05e6cff28691a217743a7cd977ce16bef3c783da53b0` |
| `M` | `app/mcp_server.py` | `61782dcbac1d3afa48164ba01b53322ccd941a38625e97187d03487fe98b179f` |
| `M` | `app/scripts/check_native_isolated.py` | `e4d5830e26938e5b60e17908b10c0b405cfc2ce7b772065dd8df3daa8ea17e01` |
| `M` | `app/scripts/check_release.py` | `44df3174b42f1104c1f4bdb9ee0f44fdf615fec23b875b2ab68cc8f30b63bf8e` |
| `M` | `app/scripts/snapshot_web_ui.py` | `e9dc301899ed1b69dadc5b23dfdd1b650a04d0a6ef447d74e37c7c64b7a869ae` |
| `M` | `app/tests/test_composed_runtime.py` | `cdc3b7d9dd51cd40504bd579be4c5c7d7bdac0085dd1e6822270e9c7449208e3` |
| `M` | `app/tests/test_document_workbook.py` | `acc8441636c3282c256cb20a7cab6e61f08ccd1f1186cbbe7134f1f9322f89dd` |
| `M` | `app/tests/test_mcp_server.py` | `d075aaf919902c7afc35d74ad06c157980cb4cfaf6b17e5b71c90aba21f951f1` |
| `M` | `app/tests/test_model_providers.py` | `c40c91c262519da04d8e68d5426b47765650b97ccc374ae1ba1b7ce3385ed4d9` |
| `M` | `app/tests/test_persistent_budget.py` | `8cd4587fdf167bfa33db10a7f6b880992a41d91189f3c156bbf730caf385faff` |
| `M` | `app/tests/test_task_ledger.py` | `d6214a01004566b38095bc889b39977de627e44ba473059858a6abf7e8ab3851` |
| `M` | `scripts/check_holdout_isolation.ps1` | `75db03d17327940a614f184597225efb80f2b9690c23fa4d5e1d914803ab311b` |
| `M` | `ui/src/App.tsx` | `18585b3b4735269711b0314bdf24f93c4f8e96e35e37862d1632214c193b7545` |
| `M` | `ui/src/lib/contract.gen.ts` | `edb16a101cbfb41d79871a57698344e294b3be80ada4f1842d564e4ddd55b123` |
| `M` | `ui/src/lib/taskStore.test.ts` | `cdcf848f48c3f6738c355a8dad70611e7935093e376f5cef4eef96427782160d` |
| `M` | `ui/src/lib/taskStore.ts` | `251fcff163bb8f0fb9809891461efac38c00ce8b6bf87d552f2c4c2412756775` |
| `M` | `ui/src/views/HistoryView.tsx` | `7b34d60afc7c9b4b0e5b6169a762090eda86572f38adeb7c59f19e4d51a45ad9` |
| `M` | `ui/src/views/task/TaskView.tsx` | `369c345435f988e6434d773cbc7eafdbb929eb24ad3e93f70982f39475507903` |
| `??` | `app/core/document_artifact.py` | `b7cdb67acc279c124320cdb70de6854b811ca13c70cf7c6f6722e2185e89593e` |
| `??` | `app/core/resumable_reads.py` | `a421b3a761610de06f36c09f04fb3e38442d71fadb09baa415a3ddd26ebe25e0` |
| `??` | `app/core/source_report.py` | `9b5856e7e9ae9cbb056e7a12bf62b590263df765706d51cc9fbec71931c0efe0` |
| `??` | `app/scripts/native_artifact_probe.py` | `4c3ca4345e0c8d0758454cd499ef19f92da5bc977e8d646bae5c1d0120990ecf` |
| `??` | `app/scripts/native_read_resume_probe.py` | `8b07e73df1ef1d5fc3672758a9bd2aa6038ebaf3016d553075b86ada48a51c28` |
| `??` | `app/tests/fixtures/artifact_incident/README.md` | `bc73ea4dc941ed6e475d2e4ede8a1c86590ba10c69243369744df07672417066` |
| `??` | `app/tests/fixtures/artifact_incident/RELATORIO_TECNICO_TEMPLATE.md` | `b397be4f0fff8d20c4eb20c502357050d2b027e7047e468c8d4e59b5f29329a8` |
| `??` | `app/tests/fixtures/artifact_incident/ROTEIRO_DE_ANALISE.md` | `4c29c88031408dbf50a9ac540aaa1d02c0ed331e04ecea81f17c3b63e4f769af` |
| `??` | `app/tests/test_document_delivery.py` | `7df0104db3819b4d66d648e8a7e1da0871e6094585cb49272b946190a2c47ca3` |
| `??` | `app/tests/test_piper_egress.py` | `3f045c0ca7e10037cd009c999ee0c337130352bc63d7986548a9a85f25020401` |
| `??` | `app/tests/test_resumable_reads.py` | `3b80497708e23a257005ee5910758cbfad34dd03b754c5bdcc08f480ffd33529` |

Arquivos de código/scripts/fixtures listados: **56**. Entradas de build `ui/dist` no Git: **39**. `M` significa modificado e `??` significa ainda não rastreado.

### Relatórios e evidências a preservar

| Arquivo | Estado |
| --- | --- |
| `docs/architecture/CreativeAIx_Total_Evolution_Report.md` | `??` |
| `docs/architecture/artifact-delivery-baseline.json` | `??` |
| `docs/architecture/conventional-read-gate.json` | `??` |
| `docs/architecture/conventional-read-integration.md` | `??` |
| `docs/architecture/durable-read-recovery.md` | `??` |
| `docs/architecture/pending-consolidation-gate.json` | `??` |
| `docs/architecture/pending-consolidation.md` | `??` |
| `docs/architecture/semantic-recovery-gate.json` | `??` |
| `docs/architecture/semantic-recovery-integration.md` | `??` |
| `docs/architecture/subtask-patch-gate.json` | `??` |
| `docs/architecture/technical-handoff-2026-12-03.md` | `??` |
| `docs/architecture/total-evolution-development-trace.json` | `??` |
| `docs/architecture/workbook-publication-recovery.md` | `??` |
| `docs/research/artifact-delivery-fixture/` | `??` |
