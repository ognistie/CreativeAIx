# Confiabilidade da conversa — 10/12/2026

Incremento sobre `db4edaa`, sem dependências novas nem mudanças no Bridge.

## Envio com anexos

Antes, uma falha ou recusa parcial de `attachFiles` enviava o pedido sem os arquivos e apagava a seleção.
Agora, `ui/src/lib/messageAttachments.ts` exige uma confirmação para cada caminho escolhido, sem caminhos
inesperados, duplicações ou respostas malformadas. O pedido só é entregue a `onSubmit` depois dessa conferência.

`Composer.tsx` mantém texto e anexos quando a conferência falha e apresenta um alerta legível. Uma trava
síncrona impede envios simultâneos enquanto a confirmação está pendente; texto e seleção ficam congelados
durante essa espera. Erros técnicos do transporte não são exibidos.

O helper não amplia autorização de leitura: a seleção e a sessão continuam sendo conferidas pelo núcleo.
Uma confirmação parcial pode já ter registrado os arquivos aceitos na sessão, mas não dispara a tarefa.

## Eventos de execução

Antes, `phaseChanged`, passos, artefatos, revisão e `executionFinished` podiam aplicar um `run_id` antigo
à tarefa atual. O reducer agora recusa IDs explícitos estrangeiros e preserva o maior ID vinculado à janela
ao iniciar um pedido ou trocar de conversa. Assim, uma fase antiga não captura o intervalo anterior à
primeira fase da nova execução. Fases atrasadas também não reabrem tarefas encerradas.

Uso acumulado e conversa espontânea por voz continuam globais. Eventos sem ID conservam compatibilidade
com o núcleo legado; esse caminho não oferece o isolamento por ID da versão atual.

## Evidência e limites

Regressões em `messageAttachments.test.ts` e `taskStore.test.ts` cobrem recusa parcial, erro de transporte,
resposta malformada, caminhos inesperados, fase antiga antes e depois do bootstrap, encerramento atrasado,
troca de conversa, eventos globais e compatibilidade legada.

Typecheck e suíte React: 90 testes aprovados, ante 77 da baseline. O build deve ser produzido com
`npm run build`; `ui/dist` nunca é editado à mão. A inspeção nativa Qt é registrada na qualificação integrada.

Este incremento não implementa matemática, realce de sintaxe ou edição de mensagens. A interface já possuía
Markdown/GFM, tabelas, cards de artefatos e pré-visualização de documentos; esses recursos foram preservados.
