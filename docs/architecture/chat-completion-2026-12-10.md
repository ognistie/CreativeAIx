# Código, matemática e revisão de pedidos — 10/12/2026

## Comportamento entregue

- Markdown/GFM, tabelas e links continuam no `Prose` existente.
- Blocos de código recebem realce lexical e botão **Copiar código**. A resposta inteira tem **Copiar resposta**.
- Fórmulas entre `$...$` ou `\(...\)` são inline; `$$...$$` e `\[...\]` formam blocos MathML.
- Mensagens anteriores e o pedido atual encerrado oferecem **Editar como novo pedido** e **Reutilizar pedido**.
  Ambos preenchem o editor e mostram a semântica da operação; nenhum deles despacha tarefas.
  A pessoa revisa e envia explicitamente pelo fluxo já existente, com políticas e confirmações atuais.
  Durante uma execução, essas ações ficam desabilitadas. Histórico e efeitos anteriores são preservados.

## Segurança e limites explícitos

Nenhuma dependência foi instalada. `package-lock.json` não contém KaTeX, MathJax, Prism ou highlight.js.
O realce usa tokens de texto renderizados como elementos React, sem `innerHTML`, scripts, rede ou execução de código.
Reconhece JavaScript/TypeScript, Python, JSON, Shell/PowerShell, CSS, SQL e YAML; linguagem desconhecida fica em texto.
Acima de 100 mil caracteres ou 10 mil tokens, o conteúdo restante continua legível sem realce adicional.

O leitor matemático é um subconjunto local de notação, não uma implementação completa de LaTeX. Suporta
frações, raízes quadradas, índices, expoentes, grupos, letras gregas e operadores comuns. Usa uma lista fixa de
elementos [MathML Core](https://www.w3.org/TR/mathml-core/). Comandos desconhecidos (inclusive macros, arquivos e links),
notação inválida, mais de 2.000 caracteres, 512 nós ou profundidade 24 retornam fórmula original como texto,
com indicação acessível da limitação. Texto de fórmulas e exemplos nunca vira atributo ou HTML fornecido pelo modelo.

O realce é lexical; não compila nem valida programas. O renderer não calcula fórmulas.
Editar como novo pedido não é edição retroativa nem reversão: nenhuma mensagem é removida e nenhum efeito é desfeito.
Não existe repetição automática de ações operacionais. O novo envio é uma nova instrução explícita.

## Evidência

`codeHighlight.test.ts`, `mathNotation.test.ts` e `Prose.test.tsx` exercitam preservação de conteúdo, tokens,
MathML inline/bloco, moedas, código inline, escape de HTML, recusas e limites do parser, seleção de rascunhos
e estado desabilitado durante execução. Typecheck e a suíte React final passaram: 116 testes em 17 arquivos.

`TaskView` reutiliza o `Composer` e `executeTask` existentes; o Bridge e o backend não foram alterados nesta frente.
O integrador executa o build final de `ui/dist` e a captura Qt após consolidar todas as fontes.
