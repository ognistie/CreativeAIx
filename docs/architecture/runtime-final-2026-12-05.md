# Fechamento dos contratos locais do runtime

Referência: handoff de 05/12/2026 e incremento `cli-context-2026-12-05.md`. O checkout anterior foi preservado. Sem commit, push, novas instalações, alterações administrativas ou acesso a histórico pessoal. O usuário autorizou inferência até US$3; os ensaios usam limites inferiores e dados descartáveis.

## Entregas e responsabilidades

| Marco | Responsável | Dependência | Saída verificável |
| --- | --- | --- | --- |
| Pós-condições por ferramenta | implementação local | host DOM/UIA/arquivos/janelas disponível | contrato tipado, captura antes do handler, segunda leitura e testes positivos/negativos |
| Múltiplos efeitos headless | implementação local | plano inteiro validado | normalização em fronteiras por efeito, recibos e lease existentes, prefixo preservado |
| Prefixo convencional | implementação local | contrato dos passos e recibos FILE | controller real retoma somente o sufixo; plano/recurso divergente bloqueia |
| Corpus público | implementação local | Chromium já instalado | 250 contratos executáveis em sete famílias, com resultados positivos e recusas esperadas |
| Planejamento real | implementação local | autorização paga e provedor | pedidos reais FILE/DATA com pós-condição independente e orçamento persistente |
| Corpus reservado | custodiante externo ainda não designado | 250 casos sob custódia distinta e sondagens NTFS | agregado cego e atestado autenticado ligados à candidata |
| Aceitação produtiva | autoridade externa ainda não configurada | pacote aprovado e ensaios representativos | assinatura RSA-PSS, identidades, protocolo, ambiente e limiares aprovados |

O caminho crítico externo é custódia/identidades → execução independente → assinatura do atestado. VM não é requisito fixo do código de aceitação: outra forma comprovada de isolamento pode ser registrada pelo avaliador. Um perfil temporário do mesmo usuário não constitui prova de independência entre identidades.

## Arquitetura e decisões

### Pós-condições locais

`core/effect_contracts.py` contém a matriz por ação e o esquema de `params.postcondition`. O plano declara o resultado desejado; o host determina o estado observado. São cinco adaptadores pequenos, sem executar scripts vindos do plano:

- `dom`: seletor único, página, URL e identidade do elemento original; valor, estado marcado ou texto.
- `uia`: controle único e não sensível, janela, PID e RuntimeId; valor, toggle ou seleção.
- `url`: mudança para URL absoluta na mesma página.
- `files`: hashes de arquivos explicitamente dentro do escopo do pedido, com leitura estável e mudança observada.
- `window`: janela nova e única de um processo conhecido. Título isolado não basta.

O código JavaScript usado para ler DOM é constante do host. O plano não fornece código. Campos desconhecidos, tipos incorretos, alvo ambíguo ou adaptador ausente bloqueiam antes do despacho quando há um contrato explícito. Sucesso alegado pelo handler não fornece a prova independente. Um estado que já estava satisfeito não comprova uma transição.

Exemplo de parâmetros para um clique web:

```json
{
  "target": "Alternar",
  "postcondition": {
    "kind": "dom",
    "selector": "#state",
    "property": "text",
    "expected": "feito"
  }
}
```

O inventário gerado passa a distinguir os verificadores específicos existentes e 25 entradas condicionais do host, incluindo as 20 entradas anteriormente sem implementação. Essa contagem mede disponibilidade de código. Não significa que todas as ferramentas foram qualificadas em aplicativos reais, nem comprova envio remoto, autoria de transações, abertura do documento correto em qualquer editor ou qualidade semântica de código delegado. Os contratos precisam expressar a pós-condição apropriada ao pedido.

### Recuperação por efeito

`core/headless_plan.py` normaliza os passos de cada nó lógico em nós de um efeito, remapeando dependências. A normalização preserva os IDs das tarefas antigas que já tinham um passo. O grafo durável existente continua sendo o único dono de intenção, recibo, exclusão mútua, orçamento e decisão de replay. Não há um segundo coordenador concorrente.

O resultado expõe `effect_nodes` para relacionar cada fronteira persistida ao nó e passo lógicos. O plano completo é validado antes do primeiro efeito. Cancelamento entre efeitos conserva os recibos do prefixo. Uma queda durante um efeito sem prova do resultado continua bloqueando replay; o código não presume ausência de efeito.

No desktop, `core/node_progress.py` persiste o digest do plano validado e recibos por ordinal para `read_file`, `create_folder`, `copy_file` e `move_file`. O recibo usa os caminhos dos parâmetros autorizados, sem ler caminhos extras alegados pelo handler. Conteúdo de arquivo não é duplicado nesse recibo. Identidade, hash e ausências relevantes são conferidos novamente sob a lease antes de reutilizar o prefixo.

O Controller valida novamente o plano do agente e executa o trecho restante. Mudança do plano, perda de lease, fonte alterada, efeito sem recibo ou prefixo não contíguo bloqueiam. Uma queda depois do recibo e antes de `step_finished` também é recuperável. Outros efeitos desktop/remotos continuam sob reconciliação específica ou revisão: não recebem replay automático por analogia.

### CLI e qualificação

Pedidos JSON admitidos agora são persistidos antes da execução, permitindo `--resume ID` com sessão explícita. Inicialização e retomada usam o mesmo contrato de orçamento. Limites incompatíveis geram resposta bloqueada. A qualificação local foi corrigida para usar esse contrato, sem combinar um pedido substituto com `--resume`.

`core/signed_evidence.py` concentra a verificação RSA-PSS e é reutilizado pela avaliação independente e pela aceitação produtiva. Não cria nem guarda chave privada.

`core/production_acceptance.py` verifica fonte, pacote, protocolo, prazo, identidades aprovadas, 250 casos, zero efeitos não autorizados, ensaios obrigatórios, ambiente e medições. Taxa funcional, taxa de recuperação e p95 precisam satisfazer limiares configurados pelo operador. `qualify_runtime.py` aceita opcionalmente `--acceptance`, `--acceptance-signature` e `--package-sha256`; a autoridade vem de `qualification.authority`, não do próprio atestado. Sem essa evidência, a qualificação local conserva `production_ready=false`.

## Corpus e limites científicos

`core/evaluation_corpus.py` define 250 casos públicos em sete famílias: 50 leituras, 40 cópias, 40 planilhas, 30 documentos, 30 recusas de política, 30 recuperações e 30 transições no Chromium. Há variações de dados, Unicode, linhas, tipos de células e referências reservadas. São 250 contratos parametrizados; não se apresentam como 250 tarefas independentes de usuários ou como competência geral.

`run_runtime_corpus.py` executa handlers e verificadores reais em recursos descartáveis. Casos que usam referências reservadas sem dependência válida exigem recusa POL-004; sucesso nesses casos seria falha do benchmark. Tráfego do Chromium é bloqueado. O runner não baixa navegador nem chama modelos.

O avaliador reservado exige agora 250 casos estratificados depois de conferir a fronteira NTFS. O corpus público não pode ser relabelado automaticamente como holdout. Criar aqui um corpus e chamá-lo independente violaria a custódia exigida pelo handoff. Essa parte permanece dependente de avaliador distinto.

## Operação, liberação e reversão

Pós-condições explícitas são optativas; os caminhos anteriores conservam seu nível de evidência. O novo cursor desktop só é admitido quando há prova independente e política atual. Registros antigos sem os novos recibos conservam o bloqueio conservador.

Liberar somente a candidata cujo digest permaneça estável durante o gate. Falha de identidade, aumento de resultados incertos, divergência do prefixo ou falha de migração/health check deve interromper a liberação. A distribuição já existente possui rollback pareado de código/dados. Retirar o suporte ao novo cursor deve conservar os journals: a versão anterior recusará prefixos incompletos, em vez de repetir efeitos. Não reverter a árvore inteira, que contém trabalho local anterior.

## Evidências desta rodada

Pasta: `docs/research/runtime-final-2026-12-05/`.

- `paid/results.json`: tentativa inicial sem carregamento do provedor, zero chamadas e custo zero.
- `paid-v2/results.json`: três pedidos reais aprovados; sete chamadas; US$0,037731 registrados, sem reservas pendentes.
- `corpus/results.json`: primeira execução, 236/250. Quatorze casos de referências reservadas foram recusados corretamente e precisaram de expectativas negativas explícitas no protocolo.
- `paid-final/accounting-recovered.json`: sete chamadas e US$0,037873 recuperados do backup SQLite. Essa execução perdeu o relatório funcional durante a limpeza; não se infere sucesso funcional dela. O runner foi corrigido para fechar conexões explicitamente e ganhou regressão que executa handlers reais sem API.
- `corpus-qualified/results.json`: 250/250 contratos aprovados, sem inferência, vinculados ao digest final de fontes.
- `dom-adversarial.json`: Chromium real, 5/5 controles de ausência de mudança, elemento/página substituídos, seletor ambíguo e transição legítima.
- `paid-qualified/results.json`: três pedidos reais aprovados na candidata corrigida; sete chamadas; US$0,032458, sem reservas pendentes.
- `voice-model.json`: 5/5 casos de entendimento textual da voz; quatro chamadas; custo reportado US$0,015. Não avalia microfone ou áudio humano.
- `paid-summary.json`: 25 chamadas no conjunto das rodadas, aproximadamente US$0,123062 registrados de US$3 autorizados. O valor da voz é arredondado pelo runner existente; não se declara precisão maior para a soma.
- `qualification-final/`: qualificação completa da candidata corrigida. Rodadas anteriores interrompidas permanecem separadas e não concedem aprovação.

Corpus, controles DOM e ensaios pagos em `corpus-qualified`, `dom-adversarial.json` e `paid-qualified` registram `source_digest=52d6040b370452733be9425098bd011b0525226c91f909775779b17312b45e2f` e `source_unchanged=true`. A alteração posterior endureceu a recusa de casos públicos no holdout e seu vínculo de revisão. `corpus-acceptance/results.json` passou novamente em 250/250, sob o digest `9c114bb723a38213c8874d1055be840d0251a052526229dc51f6db1aabb8f151`, com fontes estáveis. Não houve repetição paga para essa alteração da admissão de avaliação.

Typecheck, os 77 testes React e o build também passaram. `external-protocol.json` disponibiliza o protocolo revisável para o custodiante e a autoridade, sem preencher limiares nem inventar aprovação. A candidata final usa a pasta `acceptance-final/`; uma execução direta adicional da regressão foi usada para observar o progresso quando o runner encadeado não produziu resultado no ambiente.

Não há evidência desta rodada de assinatura de distribuição aprovada, corpus reservado sob outra identidade ou ensaios humanos de áudio com contas reais. A autorização de US$3 permite inferência; não cria essas provas externas.

## Resultado de fechamento

A regressão completa identificou uma incompatibilidade: o checkpoint novo bloqueava uma espera quando o ledger estava indisponível. A exigência durável foi restringida aos nós FILE com mutações recuperáveis, preservando o comportamento anterior de ações sem efeito. Os 39 testes de ledger, quatro de prefixo e 17 de retomada convencional passaram após a correção.

`release-gate.json` aprovou a candidata final: `CODE_READY True`, `MAIN_READY True`, fontes estáveis, zero exclusões pendentes do vault. A suíte completa de 1.300 testes passou no gate; regressões levaram 332,86 s e smoke 30,19 s. Dependências, compilação, vault, carimbo do build, contrato da UI e whitespace passaram.

Digest final: `b5ab23a7ef8b1f6054ba99dd29196e3553de8bba1bbd59b34ed34e9cfd9fcc8a`. O corpus em `corpus-release/` passou em 250/250 sob esse digest. `native-resume-release/` completou a retomada Qt com dez capturas; `native-artifacts-release/` completou entrega, abertura, cópia e restauração de PDF com onze capturas e nenhum erro de console. O cartão de artefato foi inspecionado visualmente; a análise semântica da fixture permanece corretamente rotulada como parcial.

`observers-release.json` e `direct-local.json` aprovaram os observadores nativos, a CLI real com retomada sem repetir efeito e slots assinados com chave efêmera. `local-qualification.json` consolida os resultados observados. O runner encadeado foi interrompido para diagnosticar a execução sem progresso visível; sua interrupção não é tratada como aprovação. Os checks foram concluídos diretamente, incluindo o comando oficial do gate.

Implementação e qualificação local estão aprovadas nos contratos acima. Aceitação de produção e independência externa continuam reprovadas até as provas especificadas, sem exigir que a solução de isolamento seja necessariamente uma VM.
