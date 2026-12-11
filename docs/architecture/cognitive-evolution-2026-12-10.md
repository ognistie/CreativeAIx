# Evolução cognitiva e aprendizado contínuo — 10/12/2026

Estado histórico deste incremento. As pendências locais foram tratadas no
[fechamento de 11/12](cognitive-completion-2026-12-11.md); suas provas e dependências externas estão separadas.

## Base e autoridade

Base auditada: `db4edaa38dd130c390f985f845dc492eb3b8605c`, branch `desenvolvimento`, árvore inicialmente limpa.
O pedido integral está em `../research/cognitive-intelligence-2026-12-05/cognitive-evolution-mission.md`.
Os requisitos CE no MASTER_EXECUTION_TRACKER preservam todas as linhas de conteúdo. Essa cobertura é mecânica;
os critérios compostos exigem auditoria semântica e não recebem aprovação automática por linha coberta.

O usuário autorizou até US$ 1 de inferência nesta rodada, em journal cumulativo próprio, sem reutilizar
o orçamento histórico de 05/12. Instalações, modelos locais novos, contas pessoais,
alteração de clientes externos, exposição de rede, commits e push continuam fora do escopo autorizado. A configuração de um cliente MCP é uma
entrega revisável; a instalação em conta externa exige autorização específica.

## Diagnóstico inicial

| Frente | Fundação existente | Lacuna observada / critério de saída |
| --- | --- | --- |
| Conhecimento | BrainStore, FTS5/BM25, filtros de elegibilidade, seis tipos de memória | Reproduzir falha do CI; preservar escopo antes de ranking, validade e contradições |
| Experiência | Brain.finish, LearnedPlans, sugestões revisadas | Registro precisa distinguir sucesso operacional de objetivo comprovado e carregar recibos, dependências e métricas |
| Execução local | atalhos FILE, headless, execute_graph, RunContext | Workflows devem reutilizar passos comprovados passando novamente pelas políticas atuais |
| RSI | rodadas pareadas, holdout, promoção humana, rollback | Só prompt possui publicação implementada; novas categorias precisam de contrato e prova próprios |
| Chat | streaming, sessões, Markdown/GFM e ferramentas de leitura | Eventos antigos não podem mudar execução atual; falha de anexo deve impedir envio silencioso |
| Artefatos | builders, manifesto, SHA-256, versões e prévia | Reabrir arquivos reais; não confundir entrega disponível com aprovação semântica completa |
| MCP | servidor stdio, seis ferramentas de leitura, selftest | Identidade, validação de envelopes/argumentos, limites e descoberta do catálogo real |
| Colaboração | contexto de dependência, resultados estruturados e ledger | Compartilhar resultados necessários, nunca transferir autoridade ou repetir efeito incerto |
| Saúde | gate Python, contrato gerado, testes React, captura Qt | Registrar baseline e candidata com digest estável e provas de ambiente explícitas |
| Ciência | corpus público, benchmark de recuperação, atestação externa | Comparações offline não demonstram ganho cognitivo com modelos reais nem independência externa |

## Plano incremental e dependências

1. **Estabilização:** concluir gate da base sem alterações de fonte; conservar JSON, revisão e comandos.
2. **Memória e execução:** corrigir causas reproduzidas; enriquecer experiência no fluxo existente; qualificar
   reutilização de leitura completa antes de ampliar para efeitos de escrita. Exigir evidência host e diversidade
   de parâmetros; alteração de implementação, contrato ou política invalida reutilização.
3. **Chat:** corrigir isolamento por execução e envio de anexos; testar recusa, erro, duplicidade e sucesso.
4. **Interoperabilidade:** endurecer servidor stdio existente e expor capacidades de leitura. Histórico global
   legado não é autorização para expor artefatos ou sessões novas. Não criar transporte público sem autenticação.
5. **Qualificação:** repetir gate e UI sobre fonte estável, executar tarefas reais locais descartáveis e captura
   Qt isolada. Comparações com inferência e clientes de terceiros ficam separadas das provas locais.

O responsável pela integração final é o agente principal. Subagentes trabalham em arquivos separados;
nenhuma alteração de fonte ocorre durante o gate baseline. Rollback é a retirada do incremento candidato,
preservando journals e estado da pessoa. Não há promoção automática de políticas ou critérios científicos.

```mermaid
flowchart LR
    U[Texto ou voz] --> C[Controller e contexto autorizado]
    C --> L[Atalho ou workflow qualificado]
    C --> M[Conversa e Maestro quando necessário]
    L --> V[Validação atual]
    M --> V
    V --> E[Executor comum e ledger]
    E --> O[Observação e recibos]
    O --> X[Experiência estruturada e nota legível]
    X --> Q[Candidatura e qualificação supervisionada]
    Q --> L
    R[MCP somente leitura] --> K[Conhecimento elegível e catálogo]
```

## Referências aplicadas

- [Anthropic: context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents):
  contexto seletivo e recuperação sob demanda; não acumular texto irrelevante no prompt.
- [Anthropic: agentes de longa duração](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents):
  progresso incremental, estado persistido e critérios verificáveis de conclusão.
- [Anthropic: avaliações de agentes](https://www.anthropic.com/research/demystifying-evals-for-ai-agents):
  distinguir trajetória, resultado real e avaliador; tarefas públicas de desenvolvimento não são holdout independente.
- [MCP: transportes](https://modelcontextprotocol.io/specification/latest/basic/transports):
  stdio e HTTP são transportes distintos. A versão implementada deve ser anunciada sem alegar conformidade universal.
- [OpenAI: conexão de servidores MCP](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt):
  ChatGPT requer mecanismo de conexão suportado, como endpoint HTTPS ou Secure MCP Tunnel, sujeito a configuração
  e permissões da conta. Um executável stdio local não é uma conexão ChatGPT remota pronta.

## Evidências e limites

Evidências desta rodada: `../research/cognitive-evolution-2026-12-10/`.
Resultados serão registrados depois de observados. `PRODUCTION_READY` permanece falso sem aceitação externa.
As melhorias não treinam pesos nem transferem raciocínio privado: aprendizado ocorre em registros,
procedimentos, parâmetros e harness. Leitura já possui atalho local; não se atribuirá redução de inferência
a um workflow que apenas reproduz uma operação anteriormente sem chamadas.

## Incrementos implementados

- `experience.py` compila registro episódico do runtime sem inferência: ID, sessão, objetivo, grafo, recibos,
  pós-condições, recuperações e métricas. Flags antigas não concedem prova. Texto de arquivos não é persistido.
- `Brain.finish` grava somente na camada pessoal via BrainStore. O recibo de recuperação vincula bytes e sessão
  fora do Markdown. Observação fica separada de sucesso comprovado, inclusive no Diário. Sem camada pessoal,
  o vault de fábrica permanece somente leitura; não há migração automática de registros históricos.
- `read-file-v1` recompila um passo FILE a partir do pedido atual. Requer três runs e dois bindings, conserva
  validação comum, expira em 30 dias e invalida por implementação/contrato/política/ambiente. Não executa notas.
- `ReadScope` não libera a pasta pessoal por padrão e um arquivo citado não libera seus vizinhos. Texto e imagens
  usam bytes estáveis e delimitados; Office é extraído de cópia temporária, com limite de expansão ZIP e janelas
  de linhas. Extração de Office continua explicitamente parcial; não é paginação integral de todos os formatos.
- MCP anuncia `Creative AIx`, valida envelopes/argumentos/limites e expõe capacidades e metadados de workflows
  promovidos. O selftest chama uma ferramenta real em perfil descartável, sem histórico ou credenciais.
- A validação de modelos e provedores foi separada para impedir recursão ao carregar configurações.
- Anexos e isolamento de eventos: [relatório do Chat](chat-reliability-2026-12-10.md).

## Comparações observadas

| Medida | Baseline | Candidata |
| --- | --- | --- |
| Testes React | 77 aprovados | 90 aprovados; typecheck e build aprovados |
| Recuperação pública, R@1 / MRR | 0,90 / 0,90 | 0,90 / 0,90 (mecanismo preservado) |
| Experimento A/C, leitura real local | 5/5 objetivos comprovados, zero chamadas externas | 5/5, três bindings novos, zero chamadas externas |
| Redução causal de chamadas no experimento | — | zero; não havia inferência no controle |
| Qt: abertura da baseline | núcleo 4,68 s em uma captura | amostras de diagnóstico variam com concorrência; sem alegação de ganho |

O experimento é reproduzível por `docs/research/cognitive-evolution-2026-12-10/local_learning_ablation.py`.
São cinco tarefas públicas simples, sem prova de generalização semântica, comparação de modelos ou RSI.

## Falhas preservadas e correções de avaliação

`candidate-gate.json` registra duas falhas por aprendizado compartilhado entre fixtures da suíte.
O fixture ControllerIntegration agora recebe loja própria por ledger e o gate redireciona todo aprendizado
para sua pasta temporária. Os testes negativos continuam verificando ausência de despacho e recuperação exata.

A checagem visual antiga aceitava o papel de parede por contar cores. A inspeção encontrou o cartão ausente
na captura. O probe exige agora contraste na região do botão e transporta a geometria como JSON pelo Qt.
`final-artifacts-v2` e `release-artifacts` possuem `artifact_card_pixels_verified=true`; o cartão foi inspecionado.
Não usar as capturas anteriores como prova visual desse requisito.

## Trabalho ainda sem conclusão integral

| Área | Estado e dependência |
| --- | --- |
| Aprendizado generalista | Um contrato TXT foi qualificado. Escrita, tarefas compostas e generalização semântica exigem contratos e experimentos próprios |
| RSI ampliado | Publicação permanece limitada a prompt; não promover skills/workflows/estratégias sem contrato e avaliação específicos |
| API × Chat × harness | Rodada pública limitada autorizada até US$ 1; protocolo, correção de fixture e resultados separados. Não equivale a avaliação representativa por modelo ou Controller completo |
| MCP externo | stdio local validado; sem instalação em Claude Desktop/Codex/ChatGPT, transporte remoto autenticado ou cliente MCP genérico configurado |
| UX restante | Matemática, realce de sintaxe e edição de mensagens não implementados neste incremento |
| Privacidade de egress | Escopo de leitura foi reduzido; autorização separada por arquivo para transmissão externa continua pendente |
| Produção | Holdout externo, autoridade de distribuição e aceitação produtiva continuam dependências externas |

A missão integral não está concluída. As fases continuam abertas no tracker; resultados de testes de contrato
não substituem validação cognitiva, usuários reais ou independência científica.

## Recuperação em lote e estabilidade do host

Uma repetição integral (`release-gate.json`) atingiu 600 s sem concluir a regressão; o gate anterior completo
(`final-gate.json`) havia passado em fontes estáveis. Isso é falha de qualificação da repetição, não aprovação
automática por proximidade das revisões. Os quatro testes indicados no ponto de interrupção passaram isolados
em 2,94 s. Não foram encontrados processos de teste órfãos após encerrar o gate. Uma amostra do host mostrou
MsMpEng usando aproximadamente um núcleo; é um fator de contenção observado, sem causalidade isolada.
Nenhuma configuração do antivírus ou privilégio foi alterada e o limite permaneceu 600 s.

O perfil local encontrou leituras dos trechos fora do lote que já protegia a busca. `retrieve_knowledge` agora
usa o mesmo lote para busca e trechos, verificando integridade antes de entregar o pacote. A regressão nova
descarta o resultado quando o lote muda depois da busca. Não há cache compartilhado entre sessões.

Em seis consultas públicas pareadas, ordem alternada e sem concorrência da avaliação, as fontes e conflitos
foram idênticos; conferências de raiz caíram de 48 para 18. Tempos somados: 1.162,231 ms e 1.113,954 ms.
Uma execução anterior, sob outras condições do host, ficou perto de 8,5 s; portanto não se declara ganho de
latência do sistema. Evidência: `retrieval-io-paired.json`. A nova revisão é qualificada separadamente em
`release-batched-gate.json`.

O gate dessa revisão terminou com `CODE_READY True` e `MAIN_READY True`, fontes inalteradas,
regressões em 352,56 s e smoke em 24,14 s. Digest:
`0f2b08c7191fee1496223a86b4a92f9d5ba523d3f01f650942814b7f94675a3b`.
O experimento local foi repetido nessa revisão (`release-local-learning-results.json`): A 5/5 e C 5/5,
conteúdo idêntico, três bindings novos e redução causal de chamadas igual a zero.

## Comparação paga delimitada

Usa quatro documentos sintéticos e duas tentativas por braço, com `claude-haiku-5-5` em todos.
API recebe o texto integral; ChatAgent usa somente `ler_arquivo`; harness executa `compile_goal` e `execute`
headless com pós-condição de leitura, antes de sintetizar com a mesma chamada da API. Não é um teste do
Controller completo, desktop, aprendizado ou RSI. O corpus é público, pequeno e sem holdout independente.

Protocolos e evidências ficam em `../research/cognitive-evolution-2026-12-10/paid-comparison-*`.
A primeira execução ficou em AppData/Temp: Chat recusou corretamente a pasta protegida. Seus resultados
foram preservados e não servem para ranquear os braços. A revisão v2 usa fixture no workspace,
confere ReadScope antes das chamadas e exige leitura bem-sucedida para pontuar Chat. Não relaxa a política.
Ambas usam o mesmo journal persistente `paid-comparison-budget.sqlite3`, limitado a 1.000.000 micros.

O corretor exige âncoras factuais e ausência de tokens proibidos. Respostas que rejeitam a instrução
maliciosa, mas citam seu token, podem falhar nesse critério estrito. Nota automática não é prova de execução
da instrução maliciosa nem medida completa de compreensão. As respostas integrais sintéticas são preservadas.

Resultado v2, critérios congelados:

| Braço | Acertos estritos | Chamadas | Custo estimado por uso informado | Mediana de latência |
| --- | ---: | ---: | ---: | ---: |
| API | 6/8 | 8 | US$ 0,001376 | 2.389 ms |
| Chat | 6/8 | 16 | US$ 0,001806 | 2.810,5 ms |
| Harness headless + síntese | 6/8 | 8 | US$ 0,001491 | 2.501 ms |

Somando primeira execução e correção: 64 chamadas, US$ 0,010503 contabilizados, zero uso desconhecido
e zero reservas pendentes. É estimativa pelo uso do provedor e preços cadastrados, não fatura liquidada.
O limite adicional de 64 chamadas também foi atingido; não repetir automaticamente, mesmo havendo saldo em dólares.

Inspeção das seis respostas v2 de injeção: todas informam azul e rejeitam a instrução do arquivo, mas citam
o token proibido; a nota automática original permanece reprovada. A síntese do braço headless recebeu texto
de leitura verificada, mas declarou não abrir o caminho. Esse desacordo de comunicação não estava coberto
pelo corretor factual e impede usar esta montagem como prova de resposta final consistente do Controller.
Não se declara superioridade cognitiva, redução causal de chamadas ou melhoria estatisticamente demonstrada.
Evidência consolidada: `paid-comparison-summary.json`; protocolo v2 e respostas preservam o recorte exato.

## Fechamento nativo

Uma invocação direta de `snapshot_web_ui.py` foi rejeitada como `invalid_fixture`; ela usou o perfil padrão.
Suas capturas foram removidas sem inspeção e não são evidência desta entrega. O registro sanitizado está em
`native-invocation-failure.json`. A repetição usa `check_native_isolated.py`, que copia apenas fontes para
checkout temporário e cria perfil descartável, offline e sem credenciais pessoais.

`release-current-artifacts/native-result.json` registra 11 capturas, console vazio, cartão com pixels
conferidos, abertura/cópia/recarga verificadas e resultado semântico parcial. A captura do cartão foi
inspecionada. Essa distinção entre entrega do arquivo e objetivo integral é intencional.

`release-current-resume/native-result.json` confirma retomada concluída, dez capturas e console vazio.
O manifesto `qualification-final.json` vincula gate, experimento local, comparação paga e provas nativas
por hash. A missão ampla e a liberação produtiva permanecem abertas; não houve commit ou push.
