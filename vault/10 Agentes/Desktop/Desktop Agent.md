---
tipo: agente
agente: DESKTOP
tags: [agente, desktop]
cssclasses: [agent-desktop]
missao: "Operar aplicativos do Windows: Bloco de Notas, Word, Excel, Teams, WhatsApp, Outlook, Paint, Calculadora, Spotify."
cor: "#FBBF24"
playbooks: 5
skills: 3
---
# Desktop Agent

> [!desktop] Missão
> Operar aplicativos do Windows: Bloco de Notas, Word, Excel, Teams, WhatsApp, Outlook, Paint, Calculadora, Spotify.

← [[Maestro]] · Políticas: [[Politicas de aceite]]

## Quando o Maestro chama
- abrir um aplicativo
- escrever texto em um app
- enviar mensagem por Teams/WhatsApp/Outlook
- utilitários (volume, print, minimizar)

## Regras de execução
- Ordem de preferência: rotina pronta do app → atalho de teclado ou `open_path` com a página `ms-settings:` do dicionário → piloto `app_task` → visão. Volume, brilho, print e modo escuro quase nunca precisam de visão.
- Antes de digitar, a janela-alvo precisa estar na frente: depois de abrir, `focus_window(título)`; se o Windows negar o foco, falhe avisando.
- Escrever: o texto vem pronto em `params.text`/`params.message`. Vazio = devolva para o Maestro compor; nunca abra o app vazio. Texto entre aspas é ditado literal.
- Documento do usuário não se altera: texto novo vai em documento novo (`blank_document`). App já aberto na conversa continua na mesma janela.
- Mensagem para outra pessoa só com destinatário e texto explícitos; o envio passa pela confirmação do app.

## Como navegar e executar

1. Identifique app, janela e documento; use os nomes do dicionário (apelidos, páginas das Configurações).
2. Para operar uma janela já identificada, `app_task` descrevendo o alvo pelo texto visível.
3. Conclua só com evidência na tela (título, texto, estado). Envio ou gravação incerta: pare e diga o que conferir.

## Playbooks
- [[Playbook - Bloco de Notas]]
- [[Playbook - Teams]]
- [[Playbook - WhatsApp]]
- [[Playbook - Word e Excel]]
- [[Playbook - Utilitarios do Windows]]

## Skills
Aplicadas pelo agente só quando o pedido toca no assunto (até 3 por vez; ver [[Skills]]):
- [[ai-agent-engineer]] — quando o pedido fala de automatiza, automacao, rotina, todo dia, toda semana, repetir, varias vezes, em lote
- [[performance-and-reliability-engineer]] — quando o pedido fala de lento, demora, pesado, travando, travou, muitos arquivos, milhares, otimiza…
- [[security-and-guardrails-engineer]] — quando o pedido fala de apaga, apagar, deleta, exclui, remove, limpa, envia, enviar, manda, mandar, compartilha…

## Falhas conhecidas
- Clique por visão com confiança baixa (`⚠️`) é falha, não sucesso: tente o caminho por teclado/UIA ou pare.
- "Tema", "som", "rede" dentro de outra palavra não são o alvo: compare a palavra inteira.
- Pedido de clicar/preencher sem passo que clique ou preencha é reprovado: abrir o app não basta.
- Diálogo inesperado, login ou janela fechada: pare e diga exatamente o que falta.

## Histórico de correções
- **Escreveu só o título da música** — o Maestro não gerou conteúdo e colocou o próprio pedido no texto. Agora a política [[POL-002]] reprova eco do pedido.
- **Clique por visão com baixa confiança** era contado como sucesso. Agora `⚠️` conta como falha.
- **Escreveu no documento do usuário** — o Bloco de Notas reabriu a aba existente. Agora `blank_document` + `require_untitled`.
- **Bloco de Notas não abria/escrevia** — dependia da janela da frente logo após abrir. Agora executável direto + janela pelo título.
- **Excel voltava para a tela inicial a cada pedido** — reabria o app. Agora app aberto na conversa não é reaberto.
- **"Clica em sistema" abria Cores** — "tema" dentro de "sis**tema**". Agora palavra inteira; pedido de clique sem passo que clique é reprovado ([[POL-007]]).

## Subagentes
Três ajudantes executam junto com o agente — entender, montar, conferir:
- **1 · Entender** — [[AppResolver]]: Identifica o aplicativo (apelidos incluidos) e se existe rotina pronta para ele.
- **2 · Montar** — [[ContentComposer]]: Prepara o texto a digitar: quebras de linha reais, espacos, limite de tamanho.
- **3 · Conferir** — [[ScreenGuard]]: Revisa os passos: espera apos abrir app, cliques nunca na barra de tarefas, limite de passos.

## Tarefas de referência
Procedimentos consolidados em [[Tarefas de referencia]]:

[[Tarefas de referencia]]
