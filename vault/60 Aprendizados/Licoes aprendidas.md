---
tipo: aprendizado
tags: [aprendizado]
cssclasses: [agent-memory]
atualizado: 2026-12-07
---
# 💡 Lições aprendidas

Cada falha real vira uma regra que os agentes aplicam. Decisões de implementação ficam em [[Historico de engenharia]]. ← [[Início]] · [[Tarefas com falha]]

> [!lesson] Pesquisar ≠ abrir o site
> "Abra o Google e pesquise X" só abria o Google: a rotina de abrir era checada antes da busca.
> **Regra:** pesquisa sempre vira URL de resultados · [[Web Agent]] · [[POL-003]]

> [!lesson] Conteúdo pedido precisa existir
> "Escreva a letra da música" gerou só o título. O prompt proibia inventar texto e nada conferia o resultado.
> **Regra:** criar conteúdo quando pedido; obra protegida → recusar com alternativa · [[POL-002]]

> [!lesson] Link se lê, não se adivinha
> Sem Playwright o agente só via pixels e errava links pequenos, ou "clicava" sem nada mudar.
> **Regra:** primeiro a árvore de acessibilidade do navegador (texto + URL reais), visão só no fim e sempre conferida · [[Web Agent]] · [[Vision Agent]]

> [!lesson] CAPTCHA é do usuário
> O Google mostrou "tráfego incomum" durante os testes.
> **Regra:** detectar a página de verificação e parar com aviso; nunca tentar resolver · [[Web Agent]]

> [!lesson] Regra por site não escala
> Rotas com regex erravam fora do padrão ("no mercado livre pesquise..." virava busca no Google; "segundo vídeo" era ignorado).
> **Regra:** rota fixa só para abrir/pesquisar; o resto vai para o piloto, que lê a página e decide. Listas mudam de ordem ao recarregar: depois de abrir o item certo, não volte para conferir · [[Web Agent]]

> [!lesson] Abrir app não é abrir documento novo
> O Bloco de Notas do Windows 11 reaproveita a janela (com abas): "abra o bloco de notas e escreva" colou texto num documento que o usuário já estava editando.
> **Regra:** antes de digitar, garantir documento **novo e sem alterações** (`blank_document`); na continuação, conferir que a aba ativa é a da conversa · [[Desktop Agent]] · [[Conversa continua]]

> [!lesson] Na dúvida, perguntar UMA vez — nunca executar o palpite
> O agente adivinhava ("o meu, meu, meu Google") e repetia "não entendi" em loop.
> **Regra:** uma pergunta com o palpite; "sim" executa; se continuar sem entender, fica quieto · [[Modo voz]]

> [!lesson] Rótulo não é texto para digitar
> A POL-001 reprovou "abrir Bluetooth nas configurações" porque o Maestro pôs "Bluetooth" em `text`.
> **Regra:** só exigir digitação quando o pedido é escrever/enviar · [[POL-001]]

> [!lesson] Com algo aberto, quem decide se continua é a conversa — não uma lista de palavras
> "Clica em sistema" com as Configurações abertas virava pedido novo (não tinha "agora/esse") e reabria outra página.
> **Regra:** havendo alvo aberto e nenhum outro app citado, o resolvedor consulta a conversa · [[Conversa continua]]

> [!lesson] App já aberto não se reabre
> O Excel voltava para a tela inicial a cada pedido; "abre o Excel" virava resposta "já está aberto".
> **Regra:** continuar na janela da conversa (só trazer para a frente se o pedido for abrir); comando nunca vira resposta · [[Desktop Agent]]

> [!lesson] Abrir não é fazer
> Rotinas só abriam o app; "abre o Excel e preenche…" era reprovado ou feito com cliques chutados.
> **Regra:** rotina abre, o piloto de apps faz o resto na mesma janela; pedido de clicar sem passo que clique é reprovado (POL-007) · [[POL-007]]

> [!lesson] Não prometer o que não vai acontecer
> "Que horas são?" virava "já te falo as horas" e nada acontecia; "abre o..." virava "abrir algum aplicativo".
> **Regra:** responder na hora o que não precisa do PC; pedido cortado → perguntar o que falta · [[Modo voz]]

> [!lesson] Comentário não é pedido
> "Meu time ganhou ontem" virou uma pesquisa de placar que ninguém pediu.
> **Regra:** comentário vira conversa e pode OFERECER a ação; só executa com pedido ou aceite · [[Persona do assistente]]

> [!lesson] "Voltar para" tem dois sentidos
> "Voltar para o Excel" é trazer a janela; "voltar para a tela anterior" é navegar dentro do app. O atalho tratava os dois como trazer a janela — apareceu quando o Maestro mudou a redação.
> **Regra:** trazer pra frente só quando o resto da frase não fala de página/tela/aba/item; a avaliação de conversas pega mudanças de redação · [[Desktop Agent]] · [[Avaliacao de conversas]]

> [!lesson] Esperar o app certo, não qualquer janela
> "Abra o Obsidian" falhou: o app abre pelo menu Iniciar e, quando o menu fecha, outra janela volta para a frente por um instante. A espera de 4 s achou que estava pronto em 0,4 s e o foco procurou o Obsidian antes de ele existir.
> **Regra:** depois de abrir um app, a espera só termina com a janela DELE na frente; `focus_window` espera até 8 s (Obsidian, Teams e Spotify demoram) · [[Desktop Agent]]

> [!lesson] Nunca digitar sem a janela certa na frente
> "Escreva no Bloco de Notas" deu "Pronto" com o documento vazio: o Windows negou o foco (a pessoa falava pela voz com outro app na frente) e o Ctrl+V caiu em outro lugar.
> **Regra:** confirmar que a janela-alvo está em primeiro plano antes de colar; se o Windows negar o foco, falhar avisando — nunca digitar no escuro · [[Desktop Agent]]

> [!lesson] Conteúdo retomado vai inteiro no pedido
> "Tenta de novo com a mesma mensagem, mas com bom dia no começo" chegou ao navegador sem a mensagem: a conversa guardava cada pedido cortado em 160 letras, e o executor não vê a conversa.
> **Regra:** cada pedido guarda o conteúdo literal (mensagem, texto, busca); "a mesma mensagem" vira o texto copiado no pedido, já com a mudança pedida · [[Desktop Agent]] · [[Web Agent]]

> [!lesson] Escrever SOBRE um tema não é ditar a palavra
> "Agora escreve sobre Aristóteles" virou digitar a palavra "Aristotelista".
> **Regra:** "escreva/fale sobre X" = compor um texto sobre X; ditado literal só com "escreve: ..." ou entre aspas · [[Desktop Agent]]

## Como revisar uma falha
1. Abra a nota em [[Tarefas com falha]].
2. Descubra a causa (plano? passo? ambiente?).
3. Registre aqui como lição e, se for padrão, crie um playbook ou uma política.
