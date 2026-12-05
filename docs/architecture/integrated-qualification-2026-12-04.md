# Creative AIx — Qualificação integrada, recuperação e memória

Data de referência: 4 de dezembro de 2026. HEAD de referência `9419ba8`. Este incremento preserva a árvore local posterior, sem commit, push, chamadas pagas, downloads de modelos, alterações de credenciais ou administração do Windows.

## 1. Escopo e decisão de maturidade

Foram implementadas correções nas fronteiras de conformidade de gateways, auditoria de promoção, elegibilidade de memória e qualificação do build. Também foram integradas referências persistentes de saída ao Controller convencional, fencing antes dos despachos, limites de contexto no cliente compartilhado, proteção de ancestrais na retenção e reutilização de provas de exportação já concluída.

A candidata continua sendo um operador supervisionado com contratos delimitados. Este incremento não encerra as 15 frentes do Master Prompt. Há pendências internas implementáveis e dependências externas, separadas ao final. `PRODUCTION_READY` permanece falso. Aprovação dos gates de engenharia não autoriza publicação.

As evidências são desenvolvimento determinístico, transporte substituído, ferramentas locais reais e sondagens nativas em recursos descartáveis. Não houve inferência real nem avaliação independente de competência dos modelos.

## 2. Baselines e rastreabilidade

Há duas referências distintas:

1. **Baseline operacional local.** Árvore inicialmente revisada, incluindo módulos não rastreados. O gate foi novamente executado antes das correções de fonte, após regenerar a UI. Digest `79b8bbbfcf06a3b96a403abefa1e79f9ff22cb06dad8cc6943999a5514cd34ac`, fontes estáveis, CODE_READY e MAIN_READY verdadeiros. Regressões em 172,98 s e smoke em 23,42 s. [Gate](integrated-qualification-baseline-gate.json) e [manifesto de 438 arquivos](integrated-qualification-baseline.json).
2. **Baseline publicada.** Commit `9419ba8`, preservado por `git archive` em [published-baseline.zip](../research/integrated-qualification/published-baseline.zip). Essa referência é utilizada pelo runner pareado. Parte dos módulos presentes na baseline operacional ainda não existia no commit publicado.

O primeiro ZIP da baseline operacional foi criado em diretório temporário do sandbox e deixou de estar disponível entre execuções. Isso foi detectado, não ocultado. O manifesto de hashes e o gate local foram preservados. Não foi inventada uma reconstrução daquela árvore. O comparativo executável usa explicitamente a baseline publicada. Portanto, não constitui reprodução integral da árvore local anterior para cada correção.

Os resultados do gate `next-cycle-gate.json`, de digest `7d58eeb2…`, permanecem históricos. Não são reutilizados como aprovação da candidata atual.

## 3. Correções e entregas verticais

### 3.1 Conformidade por endpoint de modelo

**Causa confirmada.** `_key` em `gateway_conformance.py` considerava hostname e modelo, ignorando esquema, porta e caminho. Um endpoint distinto herdava as observações do anterior.

**Implementação.** A chave v2 deriva de esquema, host, porta efetiva e caminho normalizados, com hash do endpoint. Recusa userinfo, query e fragmento. Chaves legadas de hostname não concedem admissão. Mudança de endpoint exige novas observações. Nenhuma chave de API é gravada.

**Consumidores.** A reserva estrita de `AIClient` e a matriz de conformidade utilizam o mesmo registro. Tarifas, janela, orçamento e sinais de uso desconhecido continuam obrigatórios.

**Provas.** Testes de troca de porta/caminho/protocolo/host, porta HTTPS explícita equivalente, credenciais/query no endpoint e registro legado. O runner pareado exercita a fronteira de observação. Inferência real, faturamento e capacidades reais por modelo não foram medidos.

### 3.2 Auditoria RSI e recuperação de ativação incompleta

**Causa confirmada.** `rsi.attest` silenciava erro de gravação, e `verify` aceitava arquivo ausente/vazio como cadeia válida de zero registros.

**Implementação.** `attestation.begin` cria uma intenção exclusiva e sincronizada antes da promoção. A gravação final faz flush/fsync. Uma cadeia vazia não é atestado positivo por padrão. Uma intenção pendente torna a auditoria incompleta. Cadeias corrompidas não são estendidas. Erros de gravação são propagados.

**Integração.** `Lab.promote` mantém a revisão de promoção, persiste a intenção, publica pelo caminho existente e finaliza a atestação. O registro liga candidata, hash da versão, baseline anterior, rodada e identificador hash do operador. Rejeição e rollback também usam o protocolo. Uma falha depois da ativação deixa pendência visível. O rollback explícito verifica a versão ativa, restaura a anterior e conclui a auditoria da mesma candidata.

**Provas.** Falha de admissão impede ativação. Falha no registro final não devolve sucesso e mantém marcador. Rollback recupera a versão anterior e encerra a pendência. Testes anteriores de promoção, adulteração, corrupção e queda entre Harness e índice foram preservados.

**Limites.** A cadeia é integridade local, não atestação independente. Não foram habilitadas categorias novas de promoção. Falhas anteriores à ativação podem exigir reconciliação supervisionada da intenção antes de outra promoção. O protocolo não é uma transação distribuída nem proteção contra o mesmo usuário Windows reescrevendo todos os arquivos.

### 3.3 Elegibilidade de memória no Segundo Cérebro efetivo

**Causas confirmadas.** Itens de usuário/episódicos/trabalho sem sessão de origem eram aceitos. Os filtros tipados existiam fora do fluxo principal de recuperação de referências.

**Implementação.** Memórias com escopo de sessão exigem origem e sessão ativa correspondentes. `Brain` aplica a elegibilidade de metadados a referências, lições e notas de agentes. Exclui versões vencidas, substituídas e tipos/escopos incompatíveis. Notas pessoais/editadas não são recuperadas automaticamente por esse caminho sem consentimento explícito do host. O Controller propaga sessão e consentimento por ContextVar.

**Configuração.** `memory.allow_personal_retrieval=false` por padrão. Perfis e vínculos de contexto deliberadamente configurados pelo usuário conservam seus caminhos próprios. O novo filtro não é autorização para executar instruções de uma nota.

**Compatibilidade e consentimento.** A primeira suíte completa encontrou regressões em regras salvas no editor e lições já aprovadas pelos fluxos da plataforma. `BrainStore.write`, API utilizada pelo editor e pelas aprovações humanas, passou a registrar consentimento por hash de conteúdo fora do Markdown. Esses conteúdos continuam recuperáveis. Modificação externa posterior perde o consentimento e um campo na nota não o concede. A escrita preserva bytes UTF-8 sem conversão implícita de newline, necessária para o hash coincidir no Windows. Arquivos pessoais legados sem esse registro precisam de revisão/salvamento pela interface ou consentimento explícito de recuperação; não foram migrados a partir de presunções sobre seus textos.

**Provas.** Um vault real de fixture, com notas vigentes, vencidas, substituídas e pessoais, é consultado pelo `Brain.find_references`. Só a vigente retorna sem consentimento pessoal. A nota pessoal entra apenas no escopo explicitamente autorizado. Exclusão de arquivo remove a referência na consulta seguinte. Sessão ausente ou cruzada é recusada.

**Limites.** O escopo não unifica ainda todos os armazenamentos de memória episódica/científica. O índice local FTS e seus leitores anteriores permanecem componentes distintos. Não há alegação de política universal de criptografia, retenção ou ACL de todos os bancos.

### 3.4 Embeddings locais integrados, com ativação experimental

O caminho real de referências do `Brain` pode utilizar o backend e `VectorIndex` existentes, depois da elegibilidade das fontes. Há fusão de rankings lexical e denso, exclusão de fontes retiradas, identidade de modelo, reutilização de vetores de conteúdo inalterado e lote limitado a 128 candidatos. Falha de backend preserva fallback lexical com aviso técnico.

`memory.semantic_retrieval=false` e `memory.embeddings_model=""` por padrão. O ranker lexical de produção e o limiar anterior não foram promovidos ou recalibrados com base no benchmark v2. Sem pacote/modelo local configurado permanece `fallback_lexical`.

O contrato integrado foi testado com backend sintético: fonte não autorizada não chega ao encoder; consultas repetidas reutilizam o lote de vetores. Isso não valida qualidade semântica de embeddings reais. A validação real continua pendente de um modelo local já instalado e autorizado. Não houve download.

### 3.5 Contexto completo antes do transporte

`context_budget.check_request` passou a ser chamado em `AIClient.message_with_meta` e `converse`. Quando existe janela por modelo ou limite de entrada explicitamente declarado, considera sistema, mensagens, ferramentas, schema e reserva de saída. Pedido acima do teto é recusado antes do transporte. Não há truncamento silencioso do pedido ou das ferramentas.

A medida é teto conservador por bytes UTF-8, identificado como tal. Não é tokenização exata universal. Sem limite declarado, o comportamento anterior é preservado. Gateways e Ollama sob orçamento continuam com as guardas específicas existentes.

Dois caminhos públicos foram exercitados com transporte substituído, provando zero chamadas ao adaptador quando a entrada excede o teto. O pacote de memória do Chat continua usando o orçamento existente. Voz ao vivo e processos externos que não passam por esse cliente não ficam automaticamente abrangidos por esta integração.

### 3.6 Fencing antes dos efeitos e bindings duráveis

`RunContext.interrupted` consulta a lease quando existe fencing. O despacho guardado revalida interrupção imediatamente antes de chamar a ferramenta. `AutomationEngine.should_stop` recebe esse callback e o utiliza nos checks internos existentes dos pilotos e delegações. O coordenador confere fencing antes de classificar interrupção, preservando `lease_lost`.

`ContextManager.persist_output` grava um checkpoint de referências tipadas de saída no ledger obrigatório. Guarda sessão, nó, agente, paths, identidade e hash de até 32 arquivos, pasta/identidade, binding primário e documentos. Não copia o texto dos arquivos para esse checkpoint. O payload possui digest e limite de tamanho.

Na retomada convencional, o Controller reconfere sessão, identidades, hashes, diretório e referências gerenciadas antes de preencher o contexto de nós com efeito já concluído. A geração desses efeitos não é repetida. Os leitores pendentes recebem os bindings reconstituídos.

**Prova integrada.** Controller e ContextManager reais, agentes e transporte substituídos, builder real de projeto com TXT, truncamento controlado do ledger após o primeiro nó e recuperação. Na retomada, somente `read_file` foi despachado, o Maestro não foi chamado e houve uma única pasta publicada. Mudança de arquivo ou sessão é recusada no contrato de restauração.

**Limites.** Persistência cobre referências de arquivos, não todas as saídas semânticas de cada domínio. Texto arbitrário, estado transitório de GUI e serviços remotos não são reconstruídos genericamente. A retomada convencional mantém versões de `graph_plan` do GraphPatch, mas a combinação direta do patcher com o protocolo separado `open_graph`/GraphCheckpoint continua recusada. CLI geral de retomada permanece pendente. Limites de patches/nós e bloqueio de efeito incerto foram preservados.

### 3.7 Verificação independente de exclusão e classificação dos efeitos

Antes de `delete_file`, o runtime captura a identidade anterior para o verificador, sem aceitar esse dado do handler. Depois do despacho, um verificador separado confere que o recurso anterior existia e que o path não está mais presente. Um handler que declara sucesso sem remover o recurso é rebaixado, assim como sucesso alegado em recurso inicialmente ausente.

O escopo da prova é ausência do recurso, no máximo E3. Não comprova restaurabilidade pela lixeira, autoria universal do efeito ou E4 de um objetivo aberto. Corridas de filesystem continuam risco residual.

O inventário gerado agora registra **26 ações com efeito sem verificador independente**, contra 27 anteriormente. Para cada uma foram acrescentados recurso, natureza do risco, autorização, estado anterior/posterior, evidência exigida e condição de reconciliação/liberação. Isso é classificação operacional, não implementação de todos os observadores. [Inventário](agent-inventory.md).

### 3.8 Documentos, retenção e exportação

Uma exportação já confirmada passa a reutilizar a prova correspondente. Repetir `deliver` não cria uma cópia com sufixo `(2)`. Se a cópia registrada foi removida ou adulterada, nova publicação é recusada para reconciliação. O teste de queda já existente foi preservado.

A retenção evita excluir documentos ancestrais necessários à validação de uma revisão ainda publicada. Metadados ilegíveis impedem a expiração automática, mantendo comportamento conservador. Retenção continua opt-in e não passa a remover documentos por padrão.

Testes exercitaram multi-formato, repetição depois do recibo, adulteração e preservação do pai de uma revisão recente. Todos os formatos anteriores foram preservados. O mecanismo antigo de reconciliação de exportação ainda usa correspondência de conteúdo em alguns cenários sem recibo final; isso não deve ser apresentado como prova universal de autoria.

### 3.8.1 Divergência na verificação da análise de fontes

A inspeção humana da captura nativa encontrou outro defeito confirmado: o builder utilizava os termos de foco e a cobertura dos requisitos do pedido, mas o verificador reconstruía a análise sem esses dados. O PDF era válido e o cartão o conferia, enquanto a execução acusava falso sucesso por manifesto divergente.

O recibo passou a declarar o foco. No runtime, o pedido original confiável é fornecido ao verificador sem aceitar esse campo do modelo. A análise independente reconstrói o mesmo foco e a cobertura de termos antes de comparar recibos, manifesto e conteúdo. Um foco diferente do pedido é recusado. As fixtures do Controller foram corrigidas para passar o pedido como o handler real já fazia, preservando suas asserções.

O probe Qt também foi endurecido: exige Outcome parcial sem falso sucesso, além de arquivo e cartão válidos. As capturas anteriores em `native-artifacts` e `native-final` ficam preservadas como evidência do falso positivo do probe antigo. A validação correta é registrada em `native-qualified`. O resultado continua parcial porque análise estática não comprova auditoria semântica integral.

### 3.9 Qualificação frontend e durabilidade da distribuição

O build React foi regenerado pelo comando oficial. O gate completo passou a exigir também carimbo de `ui/dist` e contrato TypeScript, fechando a lacuna que permitia um CODE_READY com bundle antigo. A identidade visual foi preservada.

O diário JSON de `release_slots.py` agora faz flush/fsync antes da substituição atômica. As fixtures de slots A/B, rollback e migração continuam locais. A verificação assimétrica RSA-PSS do seletor PowerShell anterior foi preservada. O instalador HMAC de teste não foi promovido a cadeia de produção nem integrado ao launcher como se tivesse certificado real.

### 3.10 Corpus e confiabilidade dos avaliadores

Foi acrescentada suíte específica do `dev_task_bench`, com execução das 30 referências, rejeição de soluções iniciais, timeout, erro de sintaxe e recusa de solver pago implícito.

O avaliador de conversa passou a exigir todos os fatos declarados pela rubrica e a comparar tokens numéricos completos, em vez de aceitar `2` como fundamentado apenas porque o contexto contém `2026`. Foram acrescentados testes negativos de resposta parcial e número sem origem.

Esses resultados qualificam executores e rubricas determinísticas. Não são resultado de agentes resolvendo as 30 tarefas. O corpus de 250 tarefas representativas e as 20 reservadas independentes não estão concluídos.

## 4. Comparação, protocolo e métricas

Runner: `app/scripts/qualification_compare.py`. [Protocolo](../research/integrated-qualification/protocol.json) definido antes da comparação e processado pelo helper `experiment-evaluator/scripts/compare.py` já instalado.

| Caso determinístico | HEAD publicado | Candidata | Interpretação |
| --- | --- | --- | --- |
| Identidade de endpoint | Módulo ausente | Fronteira preservada | Disponibilidade e contrato, não medição real de gateway. |
| Sessão obrigatória na memória | Módulo ausente | Ausência de origem recusada | Controle de elegibilidade. |
| Referência obsoleta no Brain | Referência retornava | Referência excluída | Consulta real a vault sintético. |
| Falha de auditoria | Módulo ausente | Erro explícito e ausência não qualificada | Não reproduz integralmente a implementação local intermediária. |
| Admissão de contexto | Transporte não barrado pelo novo limite | Transporte não chamado | Cliente real com transporte substituído. |
| Binding após reinício | Contrato ausente | Arquivo restaurado e conferido | Contrato de persistência, complementado pelo teste Controller. |

São seis pares conhecidos de desenvolvimento, 0/6 atendidos pelo HEAD e 6/6 pela candidata. Três diferenças decorrem da ausência dos módulos no HEAD. Não interpretar o agregado como ganho de inteligência. Uma repetição por caso, sem intervalo de confiança ou generalização. As latências incluem importação e inicialização e não representam p95 de produto. Custo reportado zero é somente API não utilizada, sem atribuir custo zero a CPU/energia.

O benchmark v2 foi repetido e permanece lexical. `rrf_ngram` tem MRR aproximado de 0,852 contra 0,806 do ranker atual, com Recall@1 empatado em 0,778. O limiar de 0,25 perde 16/18 consultas respondíveis nessa análise. Nenhum desses valores foi usado para promover automaticamente um ranker ou alterar a produção. Memória sintética permaneceu com 5/6 acertos e zero vazamentos nos casos existentes. [Resultado](../research/integrated-qualification/retrieval-v2.json).

Tokens e custo de modelos reais, intervenções humanas representativas e qualidade de respostas geradas não foram medidos. Permanecem não avaliados, não zero.

## 5. Validação executada

| Verificação | Evidência e estado |
| --- | --- |
| Baseline operacional congelada | Gate completo aprovado com digest `79b8bbb…`, antes das correções de fonte. |
| Testes focados | Grupos de 37, 86, 83, 80, 34, 24 e 51 aprovaram nos respectivos incrementos. Têm sobreposição; não somar como casos únicos. |
| Frontend | Typecheck, 77 testes em 13 arquivos e carimbo aprovados. Build regenerado pelo Vite. |
| Contrato e inventário | `export_ui_contract.py --check` e `agent_inventory.py --check` aprovados. |
| UIA local | Identidade do controle preservada e valor alterado na janela sintética oculta. |
| SAPI local | WAV de 65.381 amostras a 22.050 Hz, sem uso do microfone ou saída nos alto-falantes. |
| OCR local | Texto e limites detectados em imagem gerada. |
| Qt isolado | Primeira execução aprovada com 11 capturas, cartão visível e reload. Repetição final e gate final registrados na seção de fechamento. |
| Modelos reais / holdout independente | Não executados. Sem autorização de inferência e sem identidade independente disponível. |

O wrapper Qt desativa atalhos globais no perfil de teste. As mensagens de atalhos indisponíveis são esperadas nessa fixture e não provam conflito novo no desktop pessoal. A abertura de arquivo é interceptada em `QDesktopServices`; a cópia é escrita e conferida. Nenhuma conta ou documento pessoal foi usado.

O primeiro gate final reprovou cinco casos: quatro de memória pessoal explicitamente editada/aprovada e um da taxonomia de recusa de endpoint. O resultado foi preservado em [integrated-qualification-failed-gate.json](integrated-qualification-failed-gate.json). Os cinco fluxos e a nova prova de consentimento por conteúdo passaram na repetição focada de 52 testes, sem enfraquecer asserções.

Durante o desenvolvimento, um comando citou módulo de teste inexistente (`test_brain`) e houve regressão de classificação da lease. Esses erros foram corrigidos no comando e no código, sem remover asserções. O snapshot temporário perdido foi registrado na seção de baseline. Resultados anteriores à correção não são gates finais.

## 6. Matriz atualizada das 15 frentes

| Frente | Implementação / evidência / liberação | Alteração neste incremento e limitação |
| --- | --- | --- |
| 1. Observabilidade | Integrada / fixtures e nativa / supervisionada | ContextVars disponíveis são preservados na thread de resposta. Medição de todas as threads, TTFT útil e p95 representativo ainda faltam. |
| 2. Integridade do runtime | Integrada no escopo / Controller + arquivo real / delimitada | Referências de saída restauradas e fencing antes dos despachos. Não cobre todos os efeitos remotos. |
| 3. Modularidade | Integrada / chamadores reais / existente | Reutiliza ContextManager, ledger, Brain e cliente comum. Não criou outro orquestrador. Controller e Lab ainda possuem coordenação própria. |
| 4. Memória e aprendizado | Parcial / vault sintético / conservadora | Elegibilidade ativa para referências, lições e notas; sem sessão não admite memória privada. Utilidade final e todos os tipos de memória ainda pendentes. |
| 5. Independência de modelos | Parcial / contratos de transporte / estrita por configuração | Conformidade vinculada ao endpoint e limite de contexto compartilhado. Sem inferência real por modelo. |
| 6. Verification Engine | Verificada no escopo / arquivo real / E3 delimitado | Novo verificador de exclusão. 26 ações ainda sem verificador independente; sem E4 semântico geral. |
| 7. Runtime adaptativo | Parcial / regressões de GraphPatch e retomada / opt-in | GraphPatch preservado e contexto de arquivos após retomada. Sem integração geral GraphCheckpoint+patcher, CLI ou detector universal de falta de progresso. |
| 8. Inteligência conversacional | Parcial / corpus e grader / regras existentes | Avaliador rejeita cobertura parcial e número sem origem. Qualidade de respostas de modelos não medida. |
| 9. Segurança e isolamento | Integrada no escopo / negativos reproduzíveis / menor privilégio | Endpoint, sessão, elegibilidade e auditoria endurecidos. Identidades Windows separadas e corridas amplas de filesystem continuam pendentes. |
| 10. Context Engineering | Parcial / cliente real e backend sintético / limites declarados e opt-in | Contexto completo admitido antes do transporte; backend denso integrado a referências autorizadas. Sem validação semântica real. |
| 11. Navegação e Computer Use | Parcial / HTTP sintético e sondas nativas / supervisionada | Nova validação de UIA/OCR/SAPI com recursos locais. Não houve operação em contas reais, navegador nativo representativo ou microfone. |
| 12. Distribuição | Parcial / fixtures de slots / bloqueada para produção | Diário sincronizado e RSA-PSS anterior preservado. Cadeia real, launcher/instalador e pacote final ainda pendentes. |
| 13. Meta-Harness e RSI | Integrada no escopo / falhas de gravação e rollback / promoção manual existente | Intenção durável, erro visível e recuperação explícita. Sem autoridade independente ou novas categorias de promoção. |
| 14. Validação científica | Parcial / seis pares e corpus de desenvolvimento / sem alegação científica geral | Executor testado e comparação reproduzível. Corpus 250, holdout e modelos reais permanecem pendentes. |
| 15. Artifact Engineering & Delivery | Integrada no escopo / documentos reais + Qt / supervisionada | Retenção preserva ancestrais e entrega concluída é idempotente. Factualidade geral e autoria de toda exportação incerta ainda não comprovadas. |

## 7. Doze gates do Master Prompt

| Gate | Estado de capacidade após o incremento | Critério ainda não atendido |
| --- | --- | --- |
| G0 Baseline e observabilidade | Qualificada localmente, fechamento técnico abaixo | Perfil representativo de desempenho e snapshot operacional inicial completo indisponível. |
| G1 Objetivo e verificação | Parcial | Verificadores dos 26 efeitos e cobertura semântica independente do objetivo. |
| G2 Maestro e retomada | Parcial | Saídas de todos os domínios, CLI e composição geral de patches/checkpoints. |
| G3 Contexto e Segundo Cérebro | Parcial | Modelo real, todos os stores/tipos e utilidade avaliada na tarefa final. |
| G4 Competência dos agentes | Parcial | Avaliação por agente com inferência real e rubrica independente. |
| G5 Navegação e multimodalidade | Parcial | Apps/contas descartáveis representativos, foco e áudio humano consentido. |
| G6 Multi-LLM e orçamento | Parcial | Contratos verificáveis de todos os gateways, delegações e voz ao vivo. |
| G7 Artefatos | Verificada no escopo | Semântica aberta, leitor externo real e reconciliação universal de exportação. |
| G8 Desempenho e UX | Parcial | Repetições representativas, p50/p95 e separação por execução concorrente. |
| G9 Lab, RSI e Meta-Harness | Parcial, sem promoção nova | Holdout e autoridade independente; reconciliação completa das decisões interrompidas. |
| G10 Ciência | Parcial | 250 tarefas representativas, holdout protegido e inferência autorizada. |
| G11 Segurança e produção | Parcial, produção bloqueada | Distribuição assimétrica integrada, identidades e revisão produtiva. |

## 8. Skills e metodologias efetivamente utilizadas

Foram consultados os catálogos dos dois repositórios solicitados e utilizadas as cópias locais já instaladas, sem instalar pacotes:

- [AI Engineering Skills Toolkit](https://github.com/ognistie/AI-Engineering-Skills-Toolkit).
- [AIWorkbench](https://github.com/BielmFranco/AIWorkbench).

| Etapa | Skills | Aplicação verificável |
| --- | --- | --- |
| Baseline e dependências | skill-orchestrator, tech-lead, full-stack-architect | Separação de baseline publicada/local, dono de estado, gates e entregas verticais. |
| Implementação de fronteiras | senior-software-engineer, security-and-guardrails-engineer | Correções no código de admissão, persistência, sessão e testes negativos. |
| Retomada | durable-execution-engine, ai-agent-engineer | Reconciliação antes de reutilizar referência, ausência de repetição e fencing no despacho. |
| Memória e contexto | rag-knowledge-engineer | Elegibilidade e proveniência antes de composição/encoder; fallback explícito e invalidação de vetores retirados. |
| Experimentos | hypothesis-lab, experiment-evaluator | Casos que distinguem ausência/erro de fronteira e contrato correto; protocolo fixado e helper pareado executado. |
| RSI | evaluator-optimizer-loop, evolutionary-optimizer | Gates e categorias preservados, nenhuma promoção automática, holdout intocado e retenção da versão/rollback. Não houve busca de população nem otimização de prompts com modelos. |
| Métricas | performance-and-reliability-engineer, ai-evaluation-engineer | Não usar tempo de suíte ou importação como ganho de produto; distinguir ferramentas reais, fixtures e inferência. |

Nenhum helper foi utilizado para conceder permissões. O comparador não prova proveniência nem generalização por si só.

## 9. Pendências e continuidade

### Internas, ainda implementáveis

- Fechar o contrato de resultados e entradas de todos os domínios e a retomada por CLI.
- Evoluir observadores de efeitos WEB/DESKTOP e das delegações com identidade, operação e recibo verificáveis.
- Ampliar a elegibilidade para todos os leitores de memória e medir utilidade final. Configurar/qualificar embeddings reais somente com modelo autorizado.
- Resolver todos os estados de promoção interrompida, inclusive falha antes de ativação, com operador e prova de estado.
- Separar calibração de abstenção do conjunto de comparação e expandir corpus representativo sem duplicatas ou independência fictícia.
- Integrar o seletor assimétrico ao launcher/instalador, SBOM do pacote final e testar compatibilidade de dados.
- Endurecer filesystem contra corridas e correlacionar a autoria da exportação antes de generalizar recuperação.

### Externas ou condicionadas

- Identidades distintas para autor/custodiante/avaliador e prova negativa de acesso ao holdout.
- Autorização e orçamento explícitos para inferência real, modelos locais adicionais ou downloads.
- Cadeia aprovada de assinatura, custódia de confiança e validação de distribuição.
- Hardware e autorização para microfone/áudio humano e Vision multimodal com inferência.
- Ambiente de apps/contas de teste representativo. As sondagens locais feitas nesta rodada reduzem a dependência de VM para desenvolvimento, mas não substituem isolamento de SO ou certificação em campo.

## 10. Fechamento da candidata

Os resultados finais, digest e snapshot da candidata são acrescentados abaixo após o congelamento e a execução dos gates. Não interpretar o gate da baseline como aprovação final.

### Resultado final

- **CODE_READY=True, MAIN_READY=True, source_unchanged=True**, sem exclusões pendentes de vault. [Gate final](integrated-qualification-final-gate.json).
- Digest final `c730f29a6768d8c47c0ce528fba3db8eaf8dc4b6994a94e5f1e2b0618c2a2c72`.
- Suíte completa com **1140 testes Python**, regressões em 151.05 s de parede do gate. Smoke, dependências, compilação, vault, carimbo UI, contrato e whitespace aprovados. Tempos de suíte não são benchmark do produto.
- Frontend com typecheck, **77 testes React**, build regenerado e carimbo aprovado.
- Sondagem Qt final de documento com `source_outcome=partial`, sem falso sucesso, reload, abrir/salvar e **11 capturas**. [Resultado](../research/integrated-qualification/native-release-artifacts/native-result.json), [cartão](../research/integrated-qualification/native-release-artifacts/artifact-card.png) e [PDF](../research/integrated-qualification/native-release-artifacts/relatorio_fixture.pdf).
- Retomada pelo Histórico com `read_resume=completed`, **10 capturas** e nenhum erro de console. [Resultado](../research/integrated-qualification/native-release-resume/native-result.json).
- UIA, SAPI e OCR locais aprovados. [Evidência](../research/integrated-qualification/native-components.json).
- Comparador pareado aprovado em seis regressões conhecidas, com limitações da seção 4. [Resultado](../research/integrated-qualification/paired-evaluation.json).
- Snapshot persistente da candidata com **635 arquivos**, código/fixtures/configuração/UI, SHA-256 e escopo registrados no [manifesto](integrated-qualification-candidate.json). [Arquivo ZIP](../research/integrated-qualification/candidate-sources.zip). Combinar com a baseline publicada para arquivos de suporte não alterados.
- O gate reprovado anterior está preservado. Nenhuma falha foi escondida com skip, redução de cobertura ou afrouxamento de asserção.
- **PRODUCTION_READY=False**. Não houve publicação, inferência real, download de modelo, alteração de credencial ou mudança administrativa.

### Reprodução mínima

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.venv/Scripts/python.exe app/scripts/check_release.py --output docs/architecture/integrated-qualification-final-gate.json
.venv/Scripts/python.exe app/scripts/check_native_isolated.py --artifact-delivery --evidence docs/research/integrated-qualification/reproduction-artifacts
.venv/Scripts/python.exe app/scripts/check_native_isolated.py --read-resume --evidence docs/research/integrated-qualification/reproduction-resume
.venv/Scripts/python.exe app/scripts/qualification_compare.py --source-root . --variant candidate --output docs/research/integrated-qualification/reproduction-candidate.json
```

Executar sondagens Qt separadamente do gate. Manter fontes congeladas. Não interpretar os comandos como autorização para inferência paga. A comparação com a baseline exige extrair o arquivo publicado e apontar `--source-root` para aquela árvore, usando o mesmo runner e protocolo.


A busca estática em scripts, workflow e arquivos de configuração de hooks do checkout não encontrou o aviso de hook apresentado nas capturas. Não foi atribuído à plataforma sem rastro consentido da ferramenta que o emitiu. Não foram abertos logs privados de outro agente.
