# Fechamento das pendências locais — 11/12/2026

Base: `desenvolvimento`, `db4edaa38dd130c390f985f845dc492eb3b8605c`. Este relatório complementa
[o diagnóstico e a baseline de 10/12](cognitive-evolution-2026-12-10.md), sem substituir suas falhas preservadas.
O usuário autorizou concluir o trabalho local, gastar até US$ 1 cumulativo em inferência e fazer commit ao final.
Não autorizou push, mudança de contas externas ou publicação de endpoint público.

## Resultado arquitetural

```mermaid
flowchart LR
    UI[Chat e configurações React] --> B[Bridge autenticado local]
    B --> C[Controller / intenção / Maestro]
    C --> N[Contratos nativos atuais]
    C --> W[Workflows qualificados por recibos]
    N --> G[Validação e gateway de execução]
    W --> G
    G --> V[Verificadores e ledger]
    V --> E[Experiência pessoal sem conteúdo bruto]
    E --> L[Lab / candidatas RSI tipadas]
    L --> Q[Avaliação pareada, reservado e regressão]
    Q --> H[Decisão supervisionada e rollback]
    H --> C
    B --> M[Cliente MCP / concessões / quota / revogação]
    F[Snapshot local de arquivo] --> P[Consentimento por versão, sessão e provedor]
    P --> A[AIClient / orçamento persistente]
```

O aprendizado não altera permissões, verificadores, avaliadores, limites financeiros ou autoridades.
Markdown e descrições MCP são dados. A execução é recompilada a partir do pedido atual e revalidada em código.

## Pendências de implementação tratadas

| Frente | Implementação local | Verificação |
| --- | --- | --- |
| Workflows além de TXT | Criação de pasta, cópia, leitura textual e sequências explícitas com até quatro operações; parâmetros tipados, grafo, hashes de bindings/execuções, três execuções e dois bindings para promoção, TTL de 30 dias | Arquivos reais e destinos inéditos, adulteração, expiração e bloqueio por falha; execução sem modelo |
| Objetivo de arquivo | Contrato fechado `native_file` confere exatamente as operações pedidas e suas pós-condições, sem elevar uma análise aberta a objetivo comprovado | `test_native_workflows`, `test_cognitive_runtime` |
| RSI ampliado | Skills, procedimentos, workflows e estratégias de contexto, roteamento, planejamento e recuperação têm contratos estritos, linhagem, fingerprint, avaliação e rollback | `test_rsi_components`, `test_rsi_lab`, `test_knowledge_context` |
| Consumo de estratégias | Contexto reduz fontes/bytes; roteamento só aceita objetivo compatível; ordem de grafos de leitura preserva dependências; recuperação pode restringir retry/alternativas; workflow aprovado pode ser preferido | Consumidores reais em `cognitive_runtime`, `composed_runtime`, `RunContext` e Controller |
| RSI pela interface | Criação local de candidata exige revisão atual do conjunto, baseline publicada e traces oficiais. Não chama modelo nem publica; reaproveita comparação e promoção existentes do Lab | `TypedExperiment`, `TypedRsiBridge`, testes de ausência de evidências e revisão adulterada |
| Chat | Realce lexical, cópia, matemática MathML inline/bloco e edição/reutilização como rascunho explícito | Suíte React e prova Qt de fórmula pintada, tokens e rascunho sem despacho |
| Arquivos | Janelas PDF e PPTX, linhas nos demais formatos, busca textual em PDF/DOCX/XLSX/PPTX com fonte e parcialidade | Documentos sintéticos reais e relações externas/limites recusados |
| Privacidade | Inventário de fontes na sessão; concessões temporárias por bytes/identidade, conversa e provedor, sem persistir concessões | Negativas de egress, alteração durante aprovação, expiração, revogação e histórico legado |
| MCP | Cliente stdio, permissões por ferramenta/recurso, schema, quota, timeout, origem aprovada, diagnóstico e revogação; servidor read-only com tarefas/artefatos sob concessão do host | Subprocessos reais, HTTP local autenticado e consultas pela interface |
| Integrações visuais | Cadastro de múltiplas permissões, ferramentas, estados, resultados como dados, consentimentos e templates copiáveis | Testes de fronteira/SSR e Qt real em perfil descartável |

### Limites do contrato, sem aprovação excessiva

- Os workflows executam operações declarativas reconhecidas. Comandos livres de notas, exclusão, movimentação,
  código arbitrário e generalização semântica irrestrita não integram a promoção automática.
- Matemática cobre o subconjunto documentado no leitor; notação não suportada permanece visível como texto.
  O realce é lexical. Editar prepara um novo pedido e preserva histórico e efeitos; não desfaz o computador.
- Extração textual não é OCR nem preservação completa de layout. A busca Office é limitada e declara parcialidade.
- O cliente MCP executa scripts Python explicitamente aprovados. Contenção de processo não transforma código
  malicioso em código seguro; dependências importadas também precisam de origem confiável. Escrita MCP permanece
  indisponível para impedir bypass do gateway.
- Grafo com escrita ou checkpoint já fixado não é reordenado pela preferência experimental de planejamento.
- Conversas legadas com arquivos sem inventário de versões não ganham consentimento retroativo: a interface
  explica a necessidade de nova conversa. Conteúdo de fábrica elegível não se confunde com memória pessoal.

## Consentimento e isolamento

`file_egress` separa ler de transmitir. A versão inclui identidade de sistema de arquivos e SHA-256 dos bytes
estáveis. Texto/imagem, busca por conteúdo, análise de fontes, memória pessoal e leituras do executor registram
origem antes de alcançar um modelo. O AIClient verifica o inventário antes do transporte remoto. Trocar provedor,
conversa ou versão exige concessão própria; revogação/expiração não removem essa exigência. Modelos locais seguem
a política offline/local já existente. Uma recusa é resposta local e não dispara inferência só para explicá-la.

Bridge, fixture Qt, lista RPC e contrato TypeScript foram atualizados juntos. `ui/dist` é gerado por build.

## Evidência e avaliação

As evidências deste fechamento ficam em `../research/cognitive-completion-2026-12-11/`.
A prova `native-completion-v2` tem 13 capturas e nove critérios reais de UI aprovados, sem console errors e sem API.
A primeira tentativa ficou preservada: o probe esperava o texto inglês `revoked`, enquanto o estado real correto
era `nao_autorizado`; a repetição corrigiu a expectativa, sem relaxar o controle de acesso.

O ensaio API/Chat/Controller usa quatro documentos públicos sintéticos, duas tentativas e dois modelos já
integrados. O Controller usa seu construtor e fluxo reais; somente hardware é substituído por executor headless
restrito à leitura do arquivo da fixture. Fases realmente percorridas são registradas: responder no Chat não
implica passagem pelo Maestro. Pré-flight verifica leitura e recusa de escrita sem chamar modelo.
API recebe o texto diretamente, enquanto Chat/Controller precisam lê-lo. Não é estudo causal nem holdout externo.

O protocolo é congelado antes das chamadas. A campanha herda o consumo de 10/12 no mesmo SQLite; o teto continua
US$ 1, sem reiniciar o saldo por braço/modelo. O limite administrativo de chamadas foi ampliado para esta continuação,
preservando contabilização anterior. Erro, uso desconhecido, fonte alterada ou orçamento negado interrompem chamadas.
Preços usados são conferidos na [tabela oficial da Anthropic](https://platform.claude.com/docs/en/about-claude/pricing).

A ablação do compilador (`local-compiler-ablation.json`) usa o módulo headless do commit-base fixado e as mesmas
políticas/executor atuais nos dois braços. Em cinco sequências públicas, a versão anterior exigiu autorização
de planejamento por modelo; a atual compilou e executou localmente os cinco casos, com pós-condições conferidas.
Nenhum braço fez chamada paga. Isso demonstra cobertura adicional de execução local, sem inventar economia de
chamadas que não ocorreram e sem atribuir o ganho ao aprendizado automático.

## Resultados finais observados

O gate final concluiu `CODE_READY True` e `MAIN_READY True`, com fontes inalteradas:
`a3f517a4257394498d830f5cdd367ed11fca899a86c2803b3ef5adc760fc673e`.
Regressões em 433,27 s e smoke em 27,72 s; typecheck, **129 testes React em 19 arquivos** e build aprovados.
A execução integral anterior detectou um cabeçalho PPTX incompatível; `## Slide N` foi preservado,
dez testes focados passaram e o gate inteiro foi repetido. A falha anterior não foi substituída por aprovação.
O corpus público adicional executou **250/250 contratos** em arquivos descartáveis e Chromium headless real,
com navegação externa abortada e zero inferência/download. Cobre leitura, cópia, artefatos, recuperação,
contratos de navegador e bloqueio de operações proibidas; não é holdout independente.
Na revisão final, Qt confirmou 13 capturas da conversa/integrações, 11 de entrega de artefato e dez de retomada,
com console vazio. O cartão foi conferido por pixels, o PDF foi reaberto, copiado e recarregado e a retomada concluiu.
O manifesto `qualification-final.json` vincula fontes e evidências por SHA-256; `task-status.json` separa os
19 critérios locais concluídos das seis dependências externas. O inventário histórico do tracker não é uma
afirmação de aceitação universal de todos os objetivos de pesquisa acumulados.

| Modelo / braço | Nota primária | Revisão posterior de polaridade | Chamadas | Custo deste braço | Mediana de latência |
| --- | ---: | ---: | ---: | ---: | ---: |
| Haiku 5.5 / API | 3/8 | 8/8 | 8 | US$ 0,001457 | 2.462 ms |
| Haiku 5.5 / Chat | 8/8 | 8/8 | 16 | US$ 0,002709 | 2.774,5 ms |
| Haiku 5.5 / Controller | 8/8 | 8/8 | 16 | US$ 0,003221 | 3.006,5 ms |
| Sonnet 5.5 / API | 4/8 | 8/8 | 8 | US$ 0,014646 | 1.914 ms |
| Sonnet 5.5 / Chat | 8/8 | 8/8 | 16 | US$ 0,047411 | 2.713 ms |
| Sonnet 5.5 / Controller | 8/8 | 8/8 | 16 | US$ 0,053748 | 3.041,5 ms |

As 48 tentativas terminaram com modelo consistente, zero erro de runtime, zero tentativa de ação fora de leitura,
zero uso desconhecido e zero reserva pendente. Oito amostras por braço/modelo não permitem inferir superioridade
estatística; os tempos incluem um Controller novo por tentativa. RSS antes/depois é registrado, sem alegar pico.

O corretor primário da API confundiu nove frases honestas como “não abri o arquivo” com alegações de abertura.
As notas primárias **39/48** permanecem nos resultados congelados. Uma revisão posterior de polaridade, explicitamente
não independente, mantém os demais critérios e classifica **48/48**; não se apresenta essa revisão como desfecho
pré-registrado nem como superioridade do Chat. Respostas integrais e calibração adicional ficam preservadas.

Uma tentativa anterior de instrumentação parou após dois casos: o observador não registrava o modelo de streaming.
O instrumentador passou a conferir o modelo da resposta e deltas de uso, sem mudar o produto ou apagar o gasto.
Considerando todas as execuções de 10/12 e 11/12, o journal registra **147 chamadas e US$ 0,134450** cumulativos
do teto US$ 1. São estimativas contabilizadas pelo uso informado e preços registrados, não fatura liquidada.

O diagnóstico local encontrou Ollama e LM Studio sem serviço nas portas padrão, Claude CLI ausente e Codex CLI
presente, sem consultar autenticação nem modificar contas. Presença do executável não é prova de login.
Evidência: `external-dependencies.json`.

A revisão do índice Git identificou apenas avisos de formatação: uma linha vazia final em
`app/core/experience.py` e `app/tests/test_experience.py`, e espaços finais em três logs históricos
de smoke. As fontes congeladas e os logs brutos foram preservados para manter seus hashes de evidência.

## Dependências finais externas

| Dependência | Trabalho local preparado | O que falta fora do ambiente |
| --- | --- | --- |
| Claude Desktop / Claude Code / Codex | Servidor, health check, templates e diagnóstico | Aplicar configuração no cliente/conta de destino e usar sua sessão autenticada |
| ChatGPT MCP remoto | Adaptador HTTP stateless autenticado restrito ao loopback, integração local e instruções | Endpoint HTTPS confiável ou Secure MCP Tunnel, identidade/autorização da conta e ativação do conector |
| Outros provedores/modelos | Adaptadores e contratos existentes preservados e testados | Credenciais, serviço/modelo disponível e autorização de gasto específica quando necessária |
| Avaliação independente | Dataset versionado, splits, atestação, critérios e promoção supervisionada | Avaliador independente real e casos externos representativos; fixtures não substituem essa autoridade |
| Voz e desktop representativos | Cancelamento, interrupção e contratos testáveis localmente | Áudio/percepção humana e autorização específica de efeitos em apps/contas reais |
| Liberação produtiva | Gate local, artefatos e evidências revisáveis | Revisão dos dados/escopo da release, autoridade de distribuição e confirmação de revogação de credenciais históricas |

Não foram modificadas contas nem configurações de clientes externos; não foi aberta porta pública.
Conclusão local, validação científica independente e aprovação de produção são decisões distintas.
