# Integrações MCP e consentimento de arquivos — 11/12/2026

`GeneralSettings` incorpora `ConnectedMcpServers`, utilizando somente o Bridge local autenticado. A interface
não executa processos nem concede capacidades ao receber descrições ou respostas de um servidor externo.

## Cadastro e operação

- O script Python é escolhido no diálogo de arquivos; a origem precisa de consentimento separado e explícito.
- Cadastro e conexão são ações distintas. Cadastrar não inicia o servidor.
- O cadastro permite adicionar e remover várias ferramentas. Cada uma mantém seu argumento de recurso e
  pasta escolhida, sem herdar o escopo das demais. Não há permissão implícita para outros arquivos ou ferramentas.
- A conexão descobre o catálogo real. A tela oferece diagnóstico, desconexão e revogação, mostrando estado,
  limites, consumo e último erro informados pelo host.
- Descrições, esquemas e resultados são texto/JSON escapado pelo React. Nenhum HTML externo é renderizado.
- Uma chamada exige ferramenta permitida e permissão de leitura declarada pelo host. Ausência dessa declaração
  bloqueia a chamada. Escrita e delegação operacional não estão disponíveis nesta integração.
- Há trava síncrona para evitar despachos duplicados durante operações pendentes. Argumentos e ferramenta
  ficam bloqueados enquanto a chamada está em andamento. Atualizar estado nunca repete a chamada.
- O formulário limita o cadastro a 100 chamadas, prazo de 5 segundos e uma hora de permissão; o backend é a
  autoridade desses limites. Mudar permissões exige revogação e novo cadastro.

Os servidores cadastrados são próprios da execução atual, conforme o gerenciador do host; esta tela não cria
persistência adicional nem altera contas ou configurações de clientes externos.

O botão “Ver configuração para clientes externos” busca templates somente sob demanda pelo Bridge.
Claude Desktop, Claude Code e Codex têm blocos JSON/TOML com cópia explícita, sem aplicação automática.
O aviso do ChatGPT esclarece que stdio não basta: é necessário HTTPS autenticado ou Secure MCP Tunnel,
além da configuração da conta. Todos os blocos permanecem texto escapado.

## Transmissão de conteúdo

A seção de arquivos lista fontes registradas na conversa atual, número de versões, provedor e autorização.
Os botões autorizam ou revogam o envio de um arquivo específico, ou revogam todos os envios da conversa.
O texto explica o escopo por arquivo, versão, conversa, provedor e uma hora. Ler localmente não concede envio.
As mudanças de conversa acionam atualização; erros permanecem visíveis e as decisões continuam verificadas
pelo host, inclusive se o arquivo ou a conversa mudar entre a exibição e o clique.
O indicador `legacy_blocked` mostra aviso para iniciar uma conversa nova, sem tratar inventário legado
ausente como prova de que não havia conteúdo privado. Concessões ficam indisponíveis nesse estado e
revogações continuam acessíveis. Respostas atrasadas de inventários anteriores são descartadas.

## Validação e limites da evidência

`npm run typecheck` passou e a suíte React terminou com 127 testes aprovados em 18 arquivos.
Os onze testes novos cobrem contratos de
cadastro/argumentos, adição/remoção de ferramentas sem misturar seus escopos, recusa de rede/comando/escrita, escopo incompleto,
declaração de leitura ausente, conteúdo externo escapado, recusa do host, carregamento sem estado vazio
inventado, bloqueio de inventário legado sem transmissão implícita e templates externos escapados com cópia explícita.

O componente usa controles HTML semânticos, rótulos associados, foco por teclado e estados de carregamento,
vazio, falha e resultado. O ensaio desta frente foi de fonte/SSR; a captura Qt e a verificação visual integrada
pertencem ao gate final e não são alegadas como realizadas por esses testes. Não houve instalação de dependências
nem geração manual de `ui/dist`.
