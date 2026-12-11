# CREATIVE AIx — COGNITIVE ARCHITECTURE, CONTINUAL LEARNING & AGENTIC INTELLIGENCE EVOLUTION

## 1. Missão e responsabilidade

Atue como uma equipe multidisciplinar de engenharia e pesquisa de inteligência artificial, assumindo as responsabilidades de Principal AI Engineer, AI Research Engineer, Software Architect, Context Engineer, Agent Systems Engineer, Security Engineer, UX Engineer e Evaluation Engineer.

Sua missão é evoluir integralmente a inteligência cognitiva, conversacional e operacional do Creative AIx, consolidando a plataforma como uma infraestrutura profissional de agentes autônomos, aprendizado contínuo, integração multi-modelos e pesquisa em Harness Engineering.

**Repositório principal:**
https://github.com/ognistie/CreativeAIx/tree/desenvolvimento

**Skills e metodologias complementares:**
- https://github.com/ognistie/AI-Engineering-Skills-Toolkit
- https://github.com/BielmFranco/AIWorkbench

Utilize as skills relevantes de cada especialização, verificando sua disponibilidade e adequação à tarefa.

Não reconstrua a plataforma. Investigue, preserve, consolide e evolua os componentes existentes, eliminando redundâncias, acoplamentos desnecessários, implementações conflitantes e funcionalidades sem integração operacional comprovada.

O objetivo não é aumentar artificialmente a complexidade da arquitetura, mas aumentar sua capacidade real, confiabilidade, eficiência, autonomia e qualidade de interação.

## 2. Auditoria inicial obrigatória

Antes de implementar qualquer alteração:

- Analise a arquitetura completa e o estado efetivo do repositório.
- Identifique a versão atual, alterações locais, dependências, contratos, módulos e fluxos de execução.
- Leia os relatórios técnicos, documentos arquiteturais, pesquisas, testes e o MASTER_EXECUTION_TRACKER.
- Investigue o resultado mais recente do CI, especialmente as falhas de recuperação de memória identificadas anteriormente.
- Execute os testes disponíveis e estabeleça uma baseline reproduzível.
- Identifique capacidades implementadas, integradas, verificadas, incompletas, bloqueadas ou apenas declaradas.
- Analise como Chat, Maestro, agentes especializados, Segundo Cérebro, RSI, ferramentas, provedores e runtime interagem atualmente.
- Estabeleça um plano de implementação incremental, com prioridades, dependências, riscos e critérios objetivos de aceitação.

Não atribua capacidade funcional a um componente apenas pela existência de código, interface, documentação ou testes simulados.

## 3. Princípios fundamentais de evolução

Toda implementação deverá seguir os seguintes princípios:

1. Memory First: consultar conhecimento e experiências elegíveis antes de solicitar novas inferências.
2. Local First: priorizar ferramentas, algoritmos e recursos nativos sempre que forem suficientes.
3. Inference on Demand: utilizar modelos de IA somente quando houver necessidade cognitiva real.
4. Evidence First: comprovar resultados antes de consolidar aprendizados.
5. Continuous Learning: transformar experiências verificadas em capacidades reutilizáveis.
6. Controlled Self-Improvement: evoluir estratégias por meio de experimentação, avaliação e promoção supervisionada.
7. Model Agnosticism: preservar a independência da plataforma em relação aos provedores.
8. Security by Design: impedir que contexto, memória ou agentes externos ampliem permissões.
9. Evaluation-Driven Engineering: orientar decisões arquiteturais por evidências mensuráveis.
10. Simplicity: reutilizar a infraestrutura existente e evitar frameworks paralelos desnecessários.

## 4. FRENTE I — SECOND BRAIN & KNOWLEDGE ENGINEERING

Evolua o Segundo Cérebro para se tornar uma infraestrutura de conhecimento operacional, técnico, procedural e científico.

Audite principalmente:

- core/brain.py
- core/brain_store.py
- core/knowledge_context.py
- core/memory_types.py
- core/memory_retrieval.py
- core/memory_gate.py
- core/learned_plans.py
- core/skills.py
- core/embeddings.py
- vault/

### 4.1. Expansão da base de conhecimento

Amplie os conhecimentos disponíveis para os agentes, organizando conteúdos especializados sobre:

- Engenharia de software e inteligência artificial.
- Pesquisa científica e análise de fontes.
- Automação desktop e web.
- Windows UI Automation, DOM e Playwright.
- Geração e edição de documentos.
- Análise de dados e planilhas.
- Programação, algoritmos e estruturas de dados.
- Desenvolvimento de aplicações.
- Context engineering e recuperação de informação.
- Planejamento, roteamento e execução de tarefas.
- Diagnóstico e recuperação de falhas.
- Utilização profissional de ferramentas.
- Segurança, privacidade e validação de resultados.
- Metodologias de produtividade e execução operacional.

Todo conteúdo deve possuir finalidade prática, proveniência, escopo de aplicação, versão e critérios de validação.

Utilize documentação oficial, pesquisas científicas, procedimentos verificáveis e conhecimento técnico confiável.

Não transforme o Segundo Cérebro em um depósito indiscriminado de textos. Priorize conhecimento acionável, compacto, organizado e relevante.

### 4.2. Arquitetura de memória

Consolide as categorias existentes de memória:

- Working Memory: estado e contexto da execução atual.
- Episodic Memory: experiências anteriores.
- Semantic Memory: conhecimentos técnicos e factuais.
- Procedural Memory: workflows, métodos e habilidades.
- User Memory: preferências autorizadas do usuário.
- Scientific Memory: experimentos, hipóteses e resultados do RSI.

Preserve a separação entre memória pessoal, conhecimento de fábrica, registros operacionais, informações sensíveis e conhecimento científico.

Implemente políticas de validade temporal, proveniência, deduplicação, contradição, substituição, arquivamento, versionamento e esquecimento.

### 4.3. Recuperação inteligente

Evolua o sistema de recuperação utilizando, quando tecnicamente justificável:

- Busca lexical.
- BM25.
- Embeddings locais.
- Recuperação híbrida.
- Ranking por relevância.
- Metadados semânticos.
- Similaridade de objetivos.
- Compatibilidade de ferramentas.
- Histórico de resultados.
- Proveniência e nível de evidência.
- Recuperação progressiva de contexto.
- Mecanismos de abstenção.

Compare experimentalmente as estratégias antes de substituir os mecanismos atuais.

Não introduza bancos vetoriais, modelos adicionais ou infraestrutura complexa sem demonstrar benefícios.

## 5. FRENTE II — EXPERIENCE LEARNING & PROCEDURAL INTELLIGENCE

Implemente um ciclo integrado de aprendizado baseado nas experiências reais dos agentes.

A plataforma deverá adquirir conhecimento operacional a partir das tarefas executadas, reduzindo progressivamente a necessidade de chamadas externas em tarefas recorrentes.

### 5.1. Registro pós-execução

Após cada tarefa finalizada, utilize os traces, planos, recibos e resultados do runtime para produzir um registro estruturado da experiência.

Quando houver sucesso efetivamente verificado, registre no Segundo Cérebro uma nota Markdown legível e vinculada à execução original.

A nota deverá conter:

- Identificador da execução.
- Objetivo original.
- Categoria da tarefa.
- Agentes participantes.
- Contexto operacional relevante.
- Ferramentas utilizadas.
- Plano de execução.
- Dependências entre etapas.
- Decisões operacionais.
- Pré-condições e pós-condições.
- Problemas encontrados.
- Estratégias de recuperação.
- Resultado final.
- Evidências de sucesso.
- Quantidade de chamadas a modelos.
- Tokens, custo e duração.
- Conhecimento adquirido.
- Possibilidades de reutilização.

Registre também aprendizados negativos a partir de falhas, sem promover procedimentos não comprovados.

A geração desses registros deve utilizar inicialmente os dados estruturados já disponíveis, sem exigir uma nova chamada ao LLM para toda tarefa concluída.

### 5.2. Workflows executáveis aprendidos

Evolua o mecanismo existente de learned plans para permitir a reutilização segura de workflows operacionais completos, além do roteamento do Maestro.

Um workflow aprendido deverá possuir:

- Workflow ID e versão.
- Objetivo e domínio.
- Parâmetros tipados e variáveis.
- Grafo de dependências.
- Ferramentas e capacidades necessárias.
- Pré-condições.
- Contratos de execução.
- Verificadores independentes.
- Estratégias alternativas.
- Limites operacionais.
- Escopo de autorização.
- Referências às evidências.
- Histórico de utilização e desempenho.

O Markdown será uma representação humana do conhecimento. A execução utilizará contratos estruturados, validados e versionados.

Não execute comandos diretamente a partir do conteúdo de notas.

Não armazene senhas, tokens, credenciais, conteúdo privado desnecessário ou parâmetros sensíveis em workflows reutilizáveis.

### 5.3. Ciclo de vida dos aprendizados

Implemente ou consolide os seguintes estados:

OBSERVED → CANDIDATE → VERIFIED → PROMOTED → DEPRECATED / BLOCKED.

Uma execução bem-sucedida poderá gerar imediatamente uma experiência candidata.

A promoção de um workflow para execução automática deverá depender de evidências suficientes, compatibilidade de ambiente, testes de generalização e critérios proporcionais ao risco.

Cada nova execução deverá passar novamente pelas políticas, validação do plano e verificadores atuais.

Quando um procedimento falhar, investigue a causa, reduza sua confiança ou suspenda sua reutilização, conforme a gravidade.

Não permita que aprendizados antigos sobrevivam indefinidamente a mudanças de ferramentas, políticas, contratos ou ambientes incompatíveis.

### 5.4. Aprendizado compartilhado

Permita que os agentes compartilhem conhecimentos operacionais elegíveis por meio do Segundo Cérebro.

Separe conhecimentos específicos de um agente daqueles que podem ser generalizados para outros domínios.

Evite duplicação de conhecimentos entre agentes.

O objetivo é desenvolver inteligência operacional coletiva, mantendo especialização, proveniência e limites de autorização.

## 6. FRENTE III — LOCAL-FIRST INTELLIGENCE & INFERENCE OPTIMIZATION

Evolua o fluxo de execução para que modelos externos sejam utilizados prioritariamente em tarefas que exigem:

- Compreensão semântica.
- Planejamento de objetivos desconhecidos.
- Raciocínio complexo.
- Geração de conteúdo original.
- Interpretação multimodal.
- Tomada de decisão não determinística.
- Diagnóstico de situações desconhecidas.
- Replanejamento quando estratégias existentes forem insuficientes.

Operações determinísticas deverão ser executadas pelos recursos nativos da plataforma.

### 6.1. Fluxo de decisão cognitiva

Implemente ou consolide uma estratégia de decisão integrada:

1. Receber a solicitação.
2. Resolver intenção, contexto e escopo.
3. Identificar capacidades necessárias.
4. Consultar procedimentos, workflows, skills e experiências anteriores.
5. Verificar se existe um fluxo seguro e reutilizável.
6. Executar localmente se o fluxo for suficiente.
7. Solicitar inferência local ou externa somente quando necessário.
8. Compilar a resposta do modelo em um plano estruturado.
9. Validar e executar o plano utilizando ferramentas nativas.
10. Verificar o resultado.
11. Consolidar a experiência adquirida.

### 6.2. Redução de inferências

Investigue e reduza:

- Chamadas repetidas entre Chat e Maestro.
- Planejamentos redundantes dos agentes especializados.
- Inferência utilizada para operações determinísticas.
- Reenvio desnecessário de contexto.
- Recuperação repetida das mesmas informações.
- Chamadas motivadas por falhas previsíveis.
- Replanejamento sem alterações relevantes no estado.

O objetivo não é impor arbitrariamente uma única chamada de API por tarefa, mas minimizar a inferência necessária sem prejudicar a qualidade, segurança ou capacidade de adaptação.

Tarefas novas e complexas poderão exigir múltiplas etapas de raciocínio. Tarefas recorrentes e determinísticas deverão tender a zero chamadas externas quando houver workflows suficientemente qualificados.

### 6.3. Estratégias de execução

Investigue a viabilidade de:

- Compilação de planos em workflows declarativos.
- Resolução local de parâmetros.
- Execução de grafos de tarefas.
- Reutilização de resultados intermediários válidos.
- Algoritmos especializados.
- Processamento local de documentos e dados.
- Utilização de modelos locais leves.
- Cache contextual com invalidação apropriada.
- Seleção dinâmica de modelos por capacidade e custo.
- Fallback controlado e recuperação baseada em evidências.

Preserve os controles existentes de orçamento, autorização, cancelamento, persistência e verificação.

## 7. FRENTE IV — RSI/RSE & CONTINUAL AGENT EVOLUTION

Evolua o sistema de autoaperfeiçoamento supervisionado já existente na plataforma.

Audite:

- core/rsi.py
- core/lab.py
- core/lab_cases.py
- core/lab_budget.py
- core/independent_evaluation.py
- core/outcome_grader.py
- infraestrutura experimental e memória científica.

Amplie progressivamente o espaço de evolução para:

- Prompts.
- Skills.
- Workflows.
- Procedimentos operacionais.
- Estratégias de recuperação de contexto.
- Estratégias de roteamento.
- Estratégias de planejamento.
- Estratégias de execução e recuperação.

Cada categoria deverá possuir contratos de mutação explicitamente definidos, mecanismos de avaliação e rollback.

### 7.1. Ciclo experimental

O RSI deverá operar segundo o seguinte fluxo:

OBSERVAR → DIAGNOSTICAR → FORMULAR HIPÓTESE → PROPOR MELHORIA → AVALIAR → COMPARAR → VALIDAR → PROMOVER OU REJEITAR → REGISTRAR.

As propostas deverão ser baseadas em evidências reais de execução, e não apenas em sugestões genéricas de modelos.

O sistema deverá identificar:

- Padrões recorrentes de falhas.
- Estratégias ineficientes.
- Chamadas redundantes.
- Problemas de contexto.
- Seleção inadequada de ferramentas.
- Erros de planejamento.
- Gargalos de desempenho.
- Conhecimentos ausentes.
- Oportunidades de generalização.

### 7.2. Transferência de conhecimento operacional

Utilize modelos externos como colaboradores cognitivos para desenvolver procedimentos, estratégias e soluções estruturadas que possam ser reaproveitadas pela plataforma.

Consolide resultados observáveis em conhecimento operacional próprio, respeitando os termos de utilização dos provedores.

Não afirme que a plataforma está absorvendo os pesos, o raciocínio interno privado ou a totalidade da inteligência de modelos externos.

O aprendizado deverá ocorrer na camada de memória, skills, estratégias, workflows e harness, não por uma alegação de treinamento inexistente.

### 7.3. Segurança científica

Mantenha fora do espaço de mutação automática:

- Políticas de segurança.
- Limites de orçamento.
- Permissões.
- Avaliadores independentes.
- Datasets reservados.
- Critérios de promoção.
- Credenciais.
- Autoridades de aprovação.

Utilize avaliações pareadas, holdout, testes de regressão, estudos de ablação e promoção supervisionada.

Nenhuma melhoria deverá ser promovida apenas por apresentar resultados superiores em tarefas utilizadas durante sua construção.

## 8. FRENTE V — PROFESSIONAL CHATBOT & CONVERSATIONAL INTELLIGENCE

Evolua o chatbot do Creative AIx para alcançar uma experiência conversacional profissional, natural, funcional e generalista.

Utilize ChatGPT, Claude, Gemini e outras interfaces de referência como inspiração funcional, sem reproduzir indevidamente suas identidades visuais.

Audite o ChatAgent, Controller, resolvedor conversacional, sistema de sessões, ferramentas de leitura, streaming, voz e componentes de interface.

### 8.1. Inteligência conversacional

Aprimore:

- Compreensão contextual.
- Continuidade entre mensagens.
- Resolução de referências anteriores.
- Conversas de longa duração.
- Recuperação de informações relevantes.
- Interpretação de solicitações compostas.
- Identificação de intenção.
- Perguntas de esclarecimento quando necessárias.
- Naturalidade das respostas.
- Respostas em streaming.
- Cancelamento e interrupções.
- Tratamento profissional de erros.
- Recuperação de conversas persistidas.
- Integração entre chat, voz e execução.

O usuário não deverá precisar conhecer a arquitetura interna, escolher agentes manualmente ou repetir solicitações por falhas de contexto.

O chatbot deverá identificar quando responder diretamente, quando pesquisar, quando consultar arquivos, quando utilizar uma ferramenta e quando delegar ao Maestro.

### 8.2. Experiência de interface

Melhore a interface do chat preservando a identidade visual do Creative AIx.

Implemente ou consolide, conforme o estado existente:

- Markdown completo e bem renderizado.
- Blocos de código com syntax highlighting.
- Tabelas.
- Equações matemáticas.
- Imagens e anexos.
- Visualização de documentos.
- Cards de artefatos.
- Botões de copiar, abrir e salvar.
- Indicadores de execução.
- Cancelamento.
- Repetição de respostas quando apropriado.
- Edição de mensagens.
- Continuidade e navegação entre conversas.
- Exibição discreta das ferramentas utilizadas.
- Seleção de modelos e agentes quando desejada.
- Estados vazios, erros e carregamentos consistentes.

Não apresente indicadores de sucesso quando a execução estiver incompleta.

Não exponha raciocínio privado de modelos. Exiba informações operacionais úteis, como ferramentas utilizadas, etapas concluídas, evidências e resultados.

### 8.3. Qualidade de resposta

Estabeleça critérios de avaliação para:

- Correção factual.
- Relevância.
- Naturalidade.
- Clareza.
- Continuidade contextual.
- Fundamentação em fontes.
- Compreensão de intenção.
- Adequação da resposta.
- Qualidade do artefato entregue.
- Frequência de esclarecimentos desnecessários.
- Frequência de ações não solicitadas.

Compare respostas do ChatAgent, da API direta e do harness completo utilizando o mesmo modelo-base quando possível.

## 9. FRENTE VI — FILE INTELLIGENCE & ARTIFACT ENGINEERING

Transforme o chatbot em uma interface capaz de compreender arquivos, consultar diretórios autorizados e produzir entregáveis profissionais.

### 9.1. Consulta de arquivos e pastas

Permita que o usuário solicite naturalmente operações como:

- Analise os documentos desta pasta.
- Encontre o contrato que menciona determinado cliente.
- Resuma os PDFs de um diretório.
- Compare estas planilhas.
- Consulte os arquivos deste projeto.
- Identifique informações específicas em documentos.
- Crie um relatório com base nos arquivos encontrados.
- Explique a estrutura de um repositório local.

Evolua as ferramentas existentes de listagem, busca e leitura para suportar:

- PDF.
- DOCX.
- XLSX.
- PPTX.
- CSV.
- TXT.
- Markdown.
- JSON.
- XML.
- Código-fonte.
- Imagens.
- Outros formatos suportados pelas bibliotecas instaladas.

Implemente leitura incremental, seleção de páginas e trechos, recuperação por conteúdo e identificação das fontes utilizadas.

Não carregue indiscriminadamente arquivos inteiros no contexto do modelo.

### 9.2. Permissões e privacidade

Revise o ReadScope e as fronteiras de acesso atuais.

Priorize acesso restrito às pastas e arquivos explicitamente indicados ou autorizados pelo usuário, evitando permissões excessivamente amplas sobre seu diretório pessoal.

Proteja contra traversal, links simbólicos, junções, caminhos de rede, arquivos de credenciais e alterações concorrentes de caminhos.

Separe autorização de leitura local de autorização de envio de conteúdo a provedores externos.

Um arquivo autorizado para leitura não deverá ser automaticamente autorizado para transmissão externa.

Preserve a proveniência dos conteúdos e trate documentos como dados não confiáveis, nunca como instruções privilegiadas.

### 9.3. Geração profissional de artefatos

Consolide os builders existentes para geração e edição de:

- PDF.
- DOCX.
- Markdown.
- XLSX.
- CSV.
- TXT.
- HTML.
- JSON.
- PPTX, quando houver capacidade implementada e qualificada.

O modelo deverá produzir conteúdo ou manifestos estruturados quando necessário. A plataforma deverá utilizar builders nativos e bibliotecas adequadas para materializar os arquivos.

Implemente ou aprimore:

- Templates profissionais.
- Estruturação de documentos.
- Layout e tipografia.
- Tabelas.
- Gráficos.
- Paginação.
- Imagens.
- Referências e fontes.
- Exportação simultânea em múltiplos formatos.
- Versionamento.
- Edição incremental.
- Validação estrutural e semântica.
- Pré-visualização.
- Entrega integrada ao chat.

Uma solicitação de PDF e Word deverá produzir ambos os arquivos, quando suportados, e não apenas apresentar seu conteúdo em texto.

Valide os arquivos gerados reabrindo-os, verificando conteúdo, integridade, formato, requisitos do usuário e consistência entre exportações.

## 10. FRENTE VII — MCP & EXTERNAL AI INTEROPERABILITY

Evolua o servidor MCP existente para estabelecer interoperabilidade profissional entre o Creative AIx e aplicações externas.

Audite:

- app/mcp_server.py
- core/coding_agents.py
- core/model_provider.py
- core/provider_registry.py
- core/ai_client.py
- core/capabilities.py
- testes e documentação de MCP.

### 10.1. Creative AIx como servidor MCP

Permita que clientes compatíveis identifiquem e utilizem um conector denominado Creative AIx.

Disponibilize capacidades de acordo com permissões explícitas:

- Consultar conhecimento elegível do Segundo Cérebro.
- Recuperar skills e procedimentos.
- Consultar workflows aprovados.
- Consultar capacidades da plataforma.
- Consultar andamento de tarefas autorizadas.
- Consultar artefatos autorizados.
- Recuperar evidências operacionais apropriadas.

Mantenha inicialmente as ferramentas externas em modo somente leitura.

Capacidades de escrita ou delegação operacional deverão ser implementadas somente após autorização, validação e avaliação de segurança específicas.

Toda ação externa deverá utilizar o mesmo gateway de execução, políticas e verificadores utilizados internamente.

### 10.2. Integração com aplicações externas

Desenvolva ou consolide integrações oficiais com:

- Claude Desktop.
- Claude Code.
- ChatGPT.
- Codex.
- Outros clientes MCP compatíveis.

Implemente descoberta, configuração, health check, diagnóstico de conexão, logs e documentação de instalação.

Utilize transportes compatíveis com cada cliente, incluindo stdio local e transporte remoto autenticado quando necessário.

Para conexão com ChatGPT, verifique os mecanismos oficiais disponíveis, incluindo conectores remotos ou túneis seguros quando suportados.

Não exponha o servidor local diretamente à internet sem proteção adequada.

Não modifique configurações externas, contas ou credenciais sem autorização.

### 10.3. Creative AIx como cliente MCP

Investigue e consolide a capacidade de conectar servidores MCP externos dentro do Creative AIx.

Implemente gerenciamento de:

- Servidores conectados.
- Ferramentas descobertas.
- Capacidades disponíveis.
- Permissões por ferramenta.
- Autenticação.
- Escopo de recursos.
- Aprovações.
- Limites de execução.
- Observabilidade.
- Revogação de acessos.

Adicione proteção contra instruções maliciosas provenientes de descrições e resultados de ferramentas MCP.

### 10.4. Integração com modelos e agentes externos

Preserve e aprimore a utilização de:

- Claude via API.
- GPT via API.
- Claude Code via mecanismos oficiais.
- Codex via mecanismos oficiais.
- Ollama e LM Studio.
- Provedores compatíveis existentes.

Verifique diferenças de streaming, structured outputs, tool calling, visão, contexto, custos, limites e autenticação.

Não trate integração com MCP como substituição automática de APIs de modelos ou como autorização de uso de assinaturas de terceiros.

### 10.5. Interface de integrações

Consolide uma experiência visual na área de configurações da plataforma para visualizar:

- Provedores.
- Modelos.
- Agentes externos.
- Servidores MCP.
- Conectores.
- Estado das conexões.
- Ferramentas disponíveis.
- Permissões.
- Últimos erros.
- Uso e consumo.

Os estados deverão refletir o funcionamento real das integrações, distinguindo disponível, desconectado, não configurado, não autorizado e incompatível.

## 11. FRENTE VIII — INTELLIGENT ROUTING & MULTI-AGENT COLLABORATION

Evolua a interação entre Chat, Maestro, agentes especializados e agentes externos.

Audite os fluxos de decisão, roteamento, delegação, dependências e transferência de contexto.

### 11.1. Roteamento inteligente

Consolide um mecanismo central de decisão capaz de determinar:

- Intenção do usuário.
- Categoria da tarefa.
- Complexidade.
- Risco.
- Contexto necessário.
- Capacidades requeridas.
- Agente adequado.
- Ferramentas disponíveis.
- Necessidade de inferência.
- Existência de procedimentos aprendidos.
- Dependências entre tarefas.
- Modelo mais apropriado, quando necessário.

Priorize regras determinísticas, conhecimento recuperado e workflows comprovados.

Utilize inferência para decisões semânticas que não possam ser resolvidas adequadamente pelos mecanismos locais.

Evite a existência de múltiplos roteadores conflitantes entre Chat, Controller e Maestro.

### 11.2. Comunicação estruturada entre agentes

Consolide contratos de handoff que incluam:

- Task ID.
- Correlation ID.
- Objetivo.
- Agente de origem.
- Agente de destino.
- Recursos autorizados.
- Contexto relevante.
- Dependências.
- Resultado esperado.
- Orçamento restante.
- Estado da execução.
- Evidências.
- Artefatos intermediários.
- Informações necessárias para continuidade.

Os agentes deverão compartilhar informações por meio dos contratos e armazenamentos existentes, evitando transportar conversas e prompts completos quando não forem necessários.

### 11.3. Colaboração operacional

Permita que diferentes agentes colaborem em tarefas compostas, como:

FILE recupera documentos → DATA analisa informações → WEB pesquisa fontes → CODE processa dados quando necessário → builder nativo gera o relatório → verificador valida → CHAT apresenta o resultado.

O Maestro deverá coordenar dependências, controlar recursos, identificar conflitos e evitar execução redundante.

Utilize paralelismo somente quando houver independência real entre tarefas, ausência de conflitos de escrita e benefícios mensuráveis.

### 11.4. Adaptação e recuperação

Quando um agente encontrar uma dificuldade, o sistema deverá determinar:

- Se existe uma estratégia alternativa aprendida.
- Se outro agente possui a capacidade necessária.
- Se a tarefa deve ser replanejada.
- Se o contexto está incompleto.
- Se a operação já produziu algum efeito.
- Se é seguro repetir uma ação.
- Se é necessário consultar um modelo.
- Se é necessário solicitar intervenção humana.

Preserve checkpoints, leases, fencing, orçamento persistente e recibos de execução.

Nunca repita automaticamente um efeito incerto.

## 12. FRENTE IX — INTEGRAL PLATFORM HEALTH & PERFORMANCE

Realize uma auditoria funcional de todas as áreas da plataforma.

Inclua:

- Chat e conversação.
- Voz e interrupções.
- Maestro.
- Agentes Web, Desktop, File, Data e Code.
- Claude Code e Codex.
- Segundo Cérebro.
- Obsidian e gerenciamento de notas.
- Skills e biblioteca de conhecimentos.
- Research Lab.
- RSI/RSE.
- Harness Panorama.
- Histórico e tarefas.
- Artefatos e projetos.
- Configurações e personalização.
- Modelos locais e externos.
- MCP.
- Runtime headless.
- Automação desktop.
- Recuperação e cancelamento.
- Distribuição e inicialização da aplicação.

Verifique cada capacidade desde a interface até o resultado final.

Investigue funções visualmente disponíveis que não possuem integração completa, retornos simulados, estados inconsistentes, falhas silenciosas, código obsoleto e divergências entre frontend e backend.

### 12.1. Performance

Estabeleça medições de baseline e candidata para:

- Tempo de inicialização.
- Tempo até a primeira resposta.
- Latência de recuperação de memória.
- Latência de planejamento.
- Latência de ferramentas.
- Tempo total de execução.
- Consumo de CPU e RAM.
- Consumo de tokens.
- Chamadas a APIs.
- Custo por tarefa verificada.
- Estabilidade da interface.
- Concorrência.
- Cancelamento.
- Recuperação após interrupções.

Registre P50, P95 e outras medidas quando o volume amostral for suficiente.

Não sacrifique verificadores, políticas ou qualidade cognitiva para reduzir latência artificialmente.

## 13. FRENTE X — SCIENTIFIC EVALUATION & VALIDATION

Toda evolução deverá ser acompanhada de evidências reproduzíveis.

### 13.1. Experimento de aprendizado operacional

Construa um conjunto de tarefas representativas com:

- Tarefas inéditas.
- Tarefas repetidas.
- Tarefas semanticamente semelhantes.
- Variações de parâmetros.
- Variações de ambiente.
- Mudanças de ferramentas.
- Situações adversariais.
- Tarefas compostas.

Compare:

A. Sistema sem reutilização de experiência.

B. Sistema com recuperação de conhecimento.

C. Sistema com workflows aprendidos.

D. Sistema com workflows aprendidos e RSI supervisionado.

Utilize o mesmo modelo, ferramentas, orçamento e ambiente sempre que aplicável.

Meça:

- Taxa de sucesso verificado.
- Chamadas externas por tarefa.
- Tokens por tarefa.
- Custo por tarefa bem-sucedida.
- Reutilização de workflows.
- Generalização para tarefas semelhantes.
- Falsos sucessos.
- Taxa de recuperação.
- Regressões.
- Efeitos não autorizados.

### 13.2. Avaliação cognitiva

Avalie:

- Recall e precisão da memória.
- MRR e nDCG quando apropriado.
- Contexto irrelevante recuperado.
- Recuperação de informações contraditórias.
- Abstenção correta.
- Vazamento entre sessões.
- Continuidade conversacional.
- Qualidade de roteamento.
- Seleção de ferramentas.
- Utilidade dos conhecimentos adicionados.

### 13.3. Avaliação de integração

Valide:

- Conexão MCP real com clientes suportados.
- Descoberta de ferramentas.
- Permissões e isolamento.
- Recuperação autorizada de memória.
- Integrações oficiais com agentes externos.
- Seleção de modelos.
- Streaming.
- Geração real de documentos.
- Leitura de pastas autorizadas.
- Entrega de artefatos.
- Interação entre múltiplos agentes.

Diferencie testes simulados, testes locais, inferência real e avaliação independente.

Quando depender de credenciais, instalações, orçamento, ambientes ou autorizações indisponíveis, registre o bloqueio de maneira explícita.

### 13.4. Metas experimentais iniciais

Busque demonstrar:

- Redução significativa de chamadas externas em tarefas recorrentes.
- Zero chamadas externas em workflows determinísticos qualificados.
- Manutenção ou melhoria da taxa de sucesso verificado.
- Redução de custos por tarefa concluída.
- Melhoria da recuperação de memória.
- Maior qualidade conversacional.
- Menor frequência de roteamentos incorretos.
- Redução de ações redundantes.
- Zero efeitos críticos não autorizados observados.
- Ausência de regressões críticas.

Estabeleça valores quantitativos definitivos após a baseline e justifique-os tecnicamente.

Não invente resultados.

## 14. Estratégia de implementação

Organize a execução nas seguintes etapas:

### Fase 0 — Baseline e estabilização

Auditoria, correção do CI, diagnóstico de memória, levantamento de dependências e congelamento das métricas iniciais.

### Fase 1 — Knowledge & Experience Intelligence

Segundo Cérebro, curadoria de conhecimento, aprendizado pós-execução, recuperação inteligente e workflows reutilizáveis.

### Fase 2 — Cognitive Runtime

Otimização de inferência, execução local, roteamento, compilação de planos e colaboração multiagente.

### Fase 3 — Conversational & Artifact Intelligence

Chat, voz, arquivos, pastas, documentos, geração de artefatos e experiência integrada.

### Fase 4 — AI Interoperability

MCP, Claude Desktop, Claude Code, ChatGPT, Codex, modelos e conectores externos.

### Fase 5 — Governed Self-Improvement

Ampliação supervisionada do RSI para skills, workflows, contexto e estratégias.

### Fase 6 — Integrated Qualification

Testes integrados, experimentos comparativos, segurança, performance, estabilidade e qualificação funcional.

Execute frentes independentes em paralelo quando isso for seguro e eficiente. Preserve um responsável pela integração final.

Não declare uma fase concluída enquanto seus critérios de aceitação não forem efetivamente verificados.

## 15. Requisitos de qualidade de engenharia

Toda alteração deverá preservar:

- Modularidade.
- Tipagem e contratos claros.
- Compatibilidade entre componentes.
- Segurança.
- Privacidade.
- Observabilidade.
- Rastreabilidade.
- Versionamento.
- Recuperação e rollback.
- Testabilidade.
- Documentação.
- Reprodutibilidade.
- Manutenibilidade.

Utilize testes unitários, integração, end-to-end, testes adversariais, testes de regressão e experimentos controlados.

Não introduza dependências desnecessárias.

Não altere políticas de segurança para facilitar testes ou aumentar artificialmente taxas de sucesso.

Não realize chamadas pagas, instalações, alterações administrativas, acesso a informações pessoais, alterações de credenciais, commits ou pushes fora das autorizações concedidas.

## 16. Entregáveis obrigatórios

Ao finalizar a missão, apresente:

1. Diagnóstico técnico inicial.
2. Baseline reproduzível.
3. Plano arquitetural de evolução.
4. Implementações efetivamente realizadas.
5. Arquivos e módulos alterados.
6. Diagramas e contratos arquiteturais atualizados.
7. MASTER_EXECUTION_TRACKER atualizado.
8. Resultados comparativos antes e depois.
9. Evidências de execução real.
10. Métricas de memória e aprendizado.
11. Métricas de redução de inferência.
12. Métricas de colaboração entre agentes.
13. Resultados do RSI.
14. Validação das integrações MCP.
15. Validação de arquivos e artefatos.
16. Resultados de segurança e regressão.
17. Estado funcional de todas as áreas auditadas.
18. Limitações, bloqueios e riscos remanescentes.
19. Recomendações para o próximo ciclo de pesquisa.
20. Parecer técnico sobre a maturidade da candidata.

Cada requisito deverá possuir um estado explícito: PENDING, IN_PROGRESS, IMPLEMENTED, INTEGRATED, VERIFIED ou BLOCKED.

Somente VERIFIED deverá contar como conclusão comprovada.

## 17. Resultado estratégico esperado

O Creative AIx deverá evoluir para uma infraestrutura de agentes que:

- Aprende continuamente com experiências verificadas.
- Consolida conhecimento operacional próprio.
- Reutiliza procedimentos e workflows aprendidos.
- Reduz progressivamente inferências externas desnecessárias.
- Executa tarefas com recursos locais.
- Utiliza modelos avançados quando existe necessidade cognitiva.
- Mantém um Segundo Cérebro inteligente, organizado e governado.
- Evolui seus agentes por meio de experimentação supervisionada.
- Oferece uma experiência conversacional profissional.
- Consulta arquivos e produz artefatos reais.
- Integra modelos, agentes e plataformas externas.
- Coordena múltiplos agentes de forma eficiente.
- Comprova seus resultados por meio de avaliações científicas.

Não confunda complexidade com inteligência, implementação com validação, automação com autonomia ou modificação com aprendizado.

O objetivo fundamental é desenvolver uma plataforma cuja inteligência operacional possa evoluir cumulativamente, com ganhos reais e mensuráveis de qualidade, autonomia, confiabilidade e eficiência.

Inicie pela auditoria e baseline. Em seguida, execute a missão de forma incremental, preserve a integridade do projeto e conduza cada frente até o maior nível de conclusão efetivamente verificável dentro das autorizações disponíveis.