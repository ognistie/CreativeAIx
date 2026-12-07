---
tipo: indice
tags: [skill, indice]
cssclasses: [skill-note]
---
# Skills do catálogo

Skills do [AIWorkbench](https://github.com/BielmFranco/AIWorkbench) transformadas em **manual de uso** para os agentes. ← [[Início]] · [[Como usar o cerebro]]

> [!info] Como funcionam
> A cada pedido, o agente recebe as **1 a 3 skills mais relevantes** dele (`core/skills.py`): as poucas marcadas como *sempre* (só quando valem para quase todo pedido daquele agente) e as cujas palavras de **ativa_quando** aparecem no pedido. Vai para o prompt: o que faz, **como o agente aplica** (só as linhas daquele agente), as regras e o que **conferir antes de concluir**. O plano no Obsidian registra quais skills foram usadas.
>
> [!tip] Ajustar
> Edite a nota da skill: `ativa_quando` (palavras do pedido), `sempre_para`, e as linhas `- **Agente:** …` em *Como o agente aplica*. O app relê sozinho. Skill é **referência**: nunca amplia permissões (as travas vivem em código).

| Skill | Agentes | Sempre para | Ativa quando o pedido fala de |
|---|---|---|---|
| [[ai-agent-engineer]] | Desktop Agent, Web Agent, Maestro | — | automatiza, automacao, rotina, todo dia, toda semana, repetir, varias vezes, em lote |
| [[ai-evaluation-engineer]] | Code Agent, Memory Agent, Maestro | — | teste, testes, testar, validar, conferir, garante, garantir, qualidade, benchmark |
| [[ai-product-strategist]] | Data Agent, Maestro, Code Agent | — | ideia de negocio, negocio, startup, estrategia, plano de negocio, mvp, metricas, kpi… |
| [[code-review-and-refactoring-expert]] | Code Agent | — | muda, troca, altera, corrige, conserta, ajusta, melhora, refatora, bug, erro, quebrou… |
| [[context-and-prompt-engineer]] | Maestro, Web Agent | — | escreve, escreva, texto, redige, email, e-mail, mensagem, post, prompt, conteudo |
| [[design-system-architect]] | Code Agent | — | identidade visual, paleta, cores, tema, tema escuro, modo escuro, padronizar… |
| [[frontend-experience-engineer]] | Code Agent | — | site, pagina, html, css, javascript, landing, formulario, botao, menu, responsivo… |
| [[full-stack-architect]] | Code Agent | — | api, backend, servidor, banco de dados, sqlite, login, cadastro, sistema, crud, flask… |
| [[performance-and-reliability-engineer]] | Desktop Agent, File Agent, Code Agent | — | lento, demora, pesado, travando, travou, muitos arquivos, milhares, otimiza… |
| [[premium-ui-designer]] | Code Agent | — | site, landing, pagina, visual, bonito, moderno, elegante, premium, profissional, design… |
| [[rag-knowledge-engineer]] | Web Agent, Memory Agent, Maestro | — | pesquisa, pesquise, procura na internet, busca, preco, cotacao, noticia, quanto custa… |
| [[security-and-guardrails-engineer]] | File Agent, Web Agent, Maestro, Desktop Agent, Code Agent | — | apaga, apagar, deleta, exclui, remove, limpa, envia, enviar, manda, mandar, compartilha… |
| [[senior-software-engineer]] | Code Agent | Code Agent | script, programa, codigo, funcao, python, automacao |
| [[tech-lead]] | Maestro | — | e depois, em seguida, projeto, sistema completo, etapas, passo a passo, planeja… |
| [[ux-product-designer]] | Data Agent, Code Agent | — | formulario, cadastro, controle de, agenda, facil de usar, intuitivo, para preencher |

![[Skills.base]]
