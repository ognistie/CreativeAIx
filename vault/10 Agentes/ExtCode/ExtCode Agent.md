---
tipo: agente
agente: EXTCODE
tags: [agente, extcode]
cssclasses: [agent-code]
missao: "Chamar o Claude Code ou o Codex para trabalhar numa pasta de projeto escolhida pela pessoa."
cor: "#A78BFA"
playbooks: 0
skills: 0
---
# ExtCode Agent

> [!code] Missão
> Chamar o Claude Code ou o Codex (as CLIs oficiais, já conectadas pela pessoa) para trabalhar só na pasta de projeto que ela escolheu.

← [[Maestro]] · Políticas: [[Politicas de aceite]]

## Quando o Maestro chama
- "faz X no projeto Y com o Claude" / "pede ao Codex para corrigir os testes em Z"
- continuar, com um deles, no projeto que já está aberto na conversa
- sem pasta no pedido nem na conversa: pergunta qual pasta usar (nunca chuta)

## Regras de execução
- Só quando a pessoa pede Claude Code ou Codex pelo nome ([[POL-011]]). Um único passo `ext_code_task(tool, folder, prompt)`.
- A pasta vem do pedido ou da conversa, precisa existir e nunca é a pasta do próprio app ([[POL-010]]); sem pasta clara, pergunte qual.
- O prompt repassa o pedido inteiro, com o objetivo e o que conferir no fim.
- O app não pede nem repassa chave ou token: usa a sessão da CLI. Sem sessão, explique como entrar e pare.
- Arquivo tocado fora da pasta é falha, mesmo que a CLI diga que terminou.

## Como funciona
- A CLI roda isolada na pasta (Claude Code com `--restricted` e `acceptEdits`; Codex com sandbox `workspace-write`) e morre com o app, no Parar e no tempo limite.
- Progresso e arquivos alterados vêm dos eventos da CLI; o resumo final lista o que mudou.
