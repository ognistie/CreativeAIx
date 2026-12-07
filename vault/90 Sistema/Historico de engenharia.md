---
tipo: historico
tags: [historico, engenharia]
cssclasses: [agent-memory]
atualizado: 2026-12-07
---
# 🛠️ Histórico de engenharia

Lições de implementação já resolvidas no código. Ficam aqui como proveniência para quem mantém o app; não entram no prompt dos agentes. ← [[Licoes aprendidas]] · [[Como usar o cerebro]]

> [!note] Sucesso não é tentativa
> O circuit-breaker contava sucessos: repetir uma pesquisa fazia a 2ª ir para o LLM e a 4ª ser bloqueada.
> **Regra:** só falhas consecutivas contam · [[Web Agent]]

> [!note] Cancelar precisa parar de verdade
> Uma execução cancelada continuava viva e desligava a próxima tarefa.
> **Regra:** cada execução tem um token; a antiga não emite mais nada · [[Maestro]]

> [!note] Memória guarda caminho, não conteúdo
> A memória antiga reaproveitava planos inteiros e as respostas saíam sempre iguais.
> **Regra:** lembrar só a rota de agentes · [[Memory Agent]]

> [!note] Dica de vocabulário vira alucinação
> Uma lista de apps no prompt da transcrição fez o Whisper "ouvir" nomes que ninguém disse ("… O YouTube.").
> **Regra:** transcrição com dica neutra; nomes e gírias corrigidos **depois**, pelo [[Dicionario de voz]] + entendimento com contexto · [[Modo voz]]

> [!note] Regex de página precisa de palavra inteira
> "tema" dentro de "sis**tema**" abria Cores. **Regra:** `\b` sempre; e conferir o resultado em vez de declarar "concluída".

> [!note] Correção automática só para o que nunca é dito de propósito
> O dicionário trocava "ponto" por pontuação, "print" por "print (captura de tela)" e "vê esse código aqui" por VS Code.
> **Regra:** confusão `auto` só para fala que nunca é normal ("google escute"); o resto é `dica` para o modelo decidir pela frase · [[Confusoes de transcricao]]

> [!note] O que os agentes leem precisa estar certo
> Com o Obsidian virando fonte de todos os agentes, a nota do Desktop ainda mandava abrir o Excel e clicar no documento em branco pela visão.
> **Regra:** mudou o código, atualiza a nota do agente/playbook; execução registrada vale menos que playbook curado · [[Como usar o cerebro]]
