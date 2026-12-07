Creative AIx — Native Intelligence & Production Engineering
Missão
Atue como Principal AI Engineer, Harness Engineer, Software Architect e AI Research Engineer responsável pela evolução integral do Creative AIx.
Trabalhe sobre a branch `desenvolvimento`, considerando a referência `c3e9a3e` ou sua versão posterior. Leia o handoff técnico, o `MASTER_EXECUTION_TRACKER.md`, os contratos existentes e as instruções do repositório.
Identifique problemas arquiteturais, erros funcionais, regressões, gargalos, redundâncias e oportunidades de evolução. Preserve as capacidades consolidadas e desenvolva as melhorias abaixo em etapas sequenciais, concluindo cada entrega antes de iniciar a seguinte.
Diretriz arquitetural: os LLMs devem fornecer compreensão, raciocínio semântico e planejamento. Os agentes do Creative AIx devem possuir capacidades próprias de execução, observação, recuperação e verificação, recorrendo à inferência somente quando realmente necessária.
ETAPA I — Engineering Foundation
01. Integridade e estabilidade do runtime
* Corrija as regressões reportadas no último gate, incluindo Chat, web_search, integração Claude Desktop e compactação contextual.
* Investigue falhas silenciosas, concorrência, bloqueios, vazamentos de recursos, interrupções e recuperação de tarefas.
* Preserve checkpoints, lease, fencing e recibos duráveis.
* Trate dependências ambientais, como PowerShell 7.4+, separadamente de falhas do código.
Entrega: baseline estável, regressões internas corrigidas e gates reproduzíveis.
02. Arquitetura e qualidade de código
* Revise a organização de pastas, arquivos, módulos, dependências e responsabilidades.
* Reduza acoplamentos, duplicações, código morto, funções excessivamente extensas e caminhos legados conflitantes.
* Padronize contratos tipados, tratamento de erros, configurações e interfaces entre agentes, runtime e ferramentas.
* Preserve a arquitetura existente, evitando novas abstrações sem necessidade comprovada.
Entrega: código modular, legível, testável e estrutura profissional de projeto.
03. Observabilidade e desempenho
* Rastreie cada execução por tarefa, agente, ferramenta, modelo, fase e evidência.
* Identifique gargalos reais de CPU, RAM, streaming, Bridge, Qt, React, memória e inicialização.
* Registre falhas, replanejamentos, chamadas, tokens, custos e latência p50/p95.
* Otimize somente gargalos demonstrados por profiling.
Entrega: diagnóstico reproduzível e comparação de desempenho antes e depois.
ETAPA II — Native Agent Intelligence
04. Maestro e runtime adaptativo
* Evolua o Maestro para gerar planos tipados, executáveis e fundamentados nas capacidades reais dos agentes.
* Integre GraphPatch, execute_graph, RunContext e recuperação persistente.
* Resolva dependências entre resultados intermediários, incluindo a limitação atual de `output_*` no headless.
* Permita adaptação determinística, seleção de alternativas e replanejamento semântico centralizado, sem repetir efeitos concluídos.
Entrega: execução composta adaptativa, com resultados intermediários reais e recuperação verificável.
05. Independência de modelos e chamadas de API
* Inventarie todas as chamadas aos provedores, incluindo agentes, subagentes, pilotos, validação, voz e síntese.
* Elimine inferências redundantes e desenvolva agentes que interpretem e executem planos por ferramentas, algoritmos e skills nativas.
* Priorize FILE e DATA; expanda progressivamente para WEB, DESKTOP, CODE e demais capacidades suportadas.
* Centralize admissões de inferência, roteamento, streaming, orçamento, cancelamento e fallback no gateway existente.
* Preserve a geração semântica quando necessária, sem transferir chamadas ocultas para outros componentes.
Entrega: zero inferência durante a execução dos fluxos declarativos suportados e redução comprovada das chamadas por tarefa.
06. Goal Engineering e Verification Engine
* Vincule cada requisito do usuário a ações, pós-condições e evidências independentes.
* Atualize o inventário das ações com efeito sem verificação adequada.
* Integre verificadores obrigatórios conforme o risco, especialmente em WEB, DESKTOP, MCP, FILE, DATA e CODE.
* Diferencie sucesso operacional, efeito comprovado e atendimento integral do objetivo, preservando E3/E4.
Entrega: resultados fundamentados, sem falsas declarações de conclusão ou repetição indevida de efeitos.
ETAPA III — Cognitive Intelligence
07. Context Engineering
* Consolide ContextPacket, context_budget e knowledge_context entre todos os agentes.
* Garanta que compactações não eliminem instruções essenciais, skills, políticas, dependências ou conhecimento relevante.
* Aprimore recuperação híbrida, ranking, abstenção, proveniência, validade e resolução de contradições.
* Utilize embeddings locais quando disponíveis e autorizados; mantenha fallback lexical explícito.
Entrega: contexto mais relevante, econômico, seguro e consistente, avaliado também pelo resultado final das tarefas.
08. Segundo Cérebro e aprendizado
* Evolua BrainStore, Obsidian, FTS5 e os tipos de memória existentes.
* Separe conhecimento semântico, memória episódica, procedimentos, preferências autorizadas e memória científica.
* Aprimore recuperação, consolidação, atualização, esquecimento, correção e reutilização de conhecimento.
* Transforme procedimentos comprovados em capacidades declarativas reutilizáveis, com versionamento e supervisão.
Entrega: memória que contribua efetivamente para a competência e eficiência dos agentes, sem contaminar sessões ou reutilizar conhecimento incorreto.
09. Inteligência conversacional, Chat e voz
* Melhore compreensão de intenção, naturalidade, factualidade, follow-ups, referências implícitas e continuidade de conversas extensas.
* Corrija regressões de ferramentas e aprimore a integração entre CHAT, Maestro e agentes executores.
* Evolua VOICE, STT, TTS, streaming, interrupções, reconhecimento de comandos e continuidade entre voz e texto.
* Garanta que comandos de voz utilizem o mesmo runtime, permissões e contexto das solicitações textuais.
* Avalie separadamente respostas textuais e funcionamento real do pipeline de áudio.
Entrega: experiência conversacional fluida, contextual, multimodal e operacionalmente confiável.
ETAPA IV — Operational Intelligence
10. Navegação, Computer Use e competência dos agentes
* Aprimore BrowserPilot, AppPilot, DOM, UIA, Vision, APIs e MCP.
* Desenvolva observação do ambiente, identidade de recursos, esperas condicionais, recuperação de foco e adaptação a interfaces.
* Avalie individualmente FILE, DATA, CODE, WEB, DESKTOP, EXTCODE, VISION, MEMORY, CHAT, VOICE e seus subagentes.
* Priorize ferramentas determinísticas e capacidades nativas antes de solicitar nova inferência.
* Teste cenários complexos em ambientes descartáveis, sem utilizar sessões pessoais.
Entrega: agentes capazes de realizar tarefas completas, adaptar-se a falhas e comprovar seus resultados.
11. Artifact Engineering & Delivery
* Preserve PDF, DOCX, XLSX, PPTX, CSV, JSON e Markdown.
* Aprimore qualidade semântica, precisão dos dados, apresentação visual, análise de fontes, edição e versionamento.
* Consolide pré-visualização, exportação, persistência, recuperação e entrega no destino autorizado.
* Verifique conteúdo, formato, funcionalidade e atendimento ao pedido original.
Entrega: artefatos profissionais, utilizáveis e verificáveis, sem substituir entregáveis por instruções ou templates incompletos.
12. Segurança, privacidade e isolamento
* Audite autorização, escopo, egress, credenciais, filesystem, processos externos, prompt injection e isolamento entre sessões.
* Valide identidades de recursos e permissões nas fronteiras efetivas de execução.
* Preserve menor privilégio, supervisão humana e orçamento.
* Investigue caminhos que possam contornar políticas, verificadores ou mecanismos de aprovação.
* Não execute código arbitrário gerado por modelos sem isolamento autorizado.
Entrega: matriz de capacidades e riscos, testes adversariais e correção das vulnerabilidades comprovadas.
ETAPA V — Scientific & Production Engineering
13. RSI, Meta-Harness e Research Lab
* Consolide o ciclo de observação, diagnóstico, hipótese, experimentação, avaliação e aprendizado.
* Desenvolva variantes experimentais de prompts, contexto, skills declarativas, roteamento e estratégias de planejamento.
* Utilize resultados reais para identificar oportunidades de aprimoramento.
* Preserve avaliação independente, atestação, promoção supervisionada e rollback.
* Impeça alterações autônomas em políticas, código executável, permissões, credenciais, avaliadores e orçamento.
Entrega: aprimoramento científico supervisionado, mensurável e integrado ao funcionamento real da plataforma.
14. Validação científica e inteligência dos agentes
* Preserve o corpus operacional de 250 contratos e amplie a avaliação de tarefas completas em linguagem natural.
* Complete progressivamente os domínios ainda não cobertos pelo runner cognitivo.
* Compare baseline e candidata utilizando o mesmo modelo-base, ambiente, orçamento e critérios previamente definidos.
* Meça sucesso, qualidade, autonomia, recuperação, custo, latência e consumo de tokens.
* Preserve o holdout independente e diferencie testes determinísticos, simulados, nativos e inferência real.
Entrega: evidências comparáveis da evolução cognitiva e operacional de cada agente.
15. Production Engineering e experiência do usuário
* Consolide launcher, instalador, assinatura, SBOM, atualização autenticada, slots A/B, migração e rollback.
* Revise estabilidade, responsividade, acessibilidade, mensagens de erro e consistência da interface.
* Preserve a identidade visual e a arquitetura Python/Qt + React.
* Utilize ambientes locais descartáveis, Chromium, GitHub Actions e Windows Sandbox quando disponíveis e autorizados.
* Mantenha PRODUCTION_READY falso enquanto existirem bloqueios obrigatórios de aceitação.
Entrega: candidata estável e qualificada para o escopo efetivamente demonstrado, com riscos residuais explícitos.
Protocolo de engenharia
Utilize as skills AAES e AIWorkbench sob demanda. Não carregue todas simultaneamente.
Mantenha o `MASTER_EXECUTION_TRACKER.md` como fonte persistente de continuidade, com identificadores, critérios de aceitação e evidências para cada tarefa.
Cada etapa deve seguir:
Diagnóstico → Implementação → Integração → Testes → Verificação → Revisão.
Preserve alterações locais, compatibilidade e contratos existentes. Não crie frameworks paralelos, agentes redundantes, arquivos desnecessários ou documentação duplicada.
Não edite arquivos gerados manualmente. Não enfraqueça testes para obter aprovação. Não realize chamadas pagas, instalações, alterações administrativas, mudanças de credenciais, commit ou push sem autorização.
Critérios finais
* Todas as 15 frentes auditadas individualmente.
* Requisitos viáveis implementados, integrados e verificados.
* Testes positivos, negativos, de integração e recuperação.
* Código revisado e estrutura de arquivos organizada.
* Comparações reproduzíveis com a baseline.
* Gates aplicáveis executados sobre a candidata final com digest estável.
* Bloqueios externos documentados separadamente.
Conclua cada etapa antes de avançar. Caso encontre um bloqueio externo comprovado, preserve o trabalho e prossiga nas frentes independentes.
Não declare conclusão integral enquanto existirem pendências tecnicamente resolvíveis.
O objetivo é construir uma plataforma de inteligência artificial com capacidades próprias, arquitetura profissional, agentes competentes, execução confiável, aprendizado supervisionado e independência operacional dos provedores de LLM.
