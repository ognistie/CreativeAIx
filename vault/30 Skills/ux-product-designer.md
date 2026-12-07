---
tipo: skill
origem: AIWorkbench
agentes: [DATA, CODE]
sempre_para: []
ativa_quando: formulario, cadastro, controle de, agenda, facil de usar, intuitivo, para preencher
tags: [skill]
cssclasses: [skill-note]
atualizado: 2026-10-05
---
# ux-product-designer

> [!skill] O que faz
> Tornar as tarefas importantes do usuário compreensíveis, eficientes e recuperáveis.

**Usada por:** [[Data Agent]] · [[Code Agent]]

## Quando usar
- Ações em apps abertos
- Planilhas e formulários para o usuário preencher

Ativa sozinha quando o pedido fala de: formulario, cadastro, controle de, agenda, facil de usar, intuitivo, para preencher.

## Como o agente aplica
- **Data Agent:** Planilha que se usa sozinha: cabeçalho claro, colunas na ordem de leitura, formatos (R$, data, %) e totais visíveis.
- **Data Agent:** Deixe linhas livres para a pessoa continuar preenchendo; exemplos marcados como exemplo.
- **Code Agent:** Fluxos curtos: uma ação principal por tela; mensagens de sucesso e de erro em linguagem simples.
- **Code Agent:** Antes de ação destrutiva (apagar, limpar), confirmação clara com a consequência.

## Regras
- Preferência não é evidência
- Não esconder consequências em texto secundário
- Não otimizar só o caminho feliz

## Conferir antes de concluir
- O usuário entende o resultado sem explicação
- Erros dizem como resolver
- Nada do usuário foi alterado sem pedido

## Fluxo (catálogo)
1. Entender usuário, tarefa e riscos
2. Mapear o caminho atual e onde quebra
3. Desenhar o menor fluxo coerente
4. Especificar conteúdo, feedback, permissões e erros
5. Testar as suposições arriscadas

Fonte: [AIWorkbench](https://github.com/BielmFranco/AIWorkbench/tree/main/skills/ux-product-designer) · como os agentes usam: [[Skills]]
