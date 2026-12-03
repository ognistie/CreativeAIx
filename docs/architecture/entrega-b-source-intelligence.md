# Entrega B — Análise de fontes, consciência de capacidades e verificação fundamentada

Data de referência: 3 de dezembro de 2026, sobre a Entrega A ([relatório](entrega-a-artifact-engineering.md)).
Nenhuma chamada paga, nenhum dado pessoal lido, nenhum commit ou push. Toda evidência é de fixture, ferramenta
local real ou transporte simulado; não houve inferência real.

## 1. Capacidades

| Capacidade | Problema original e causa confirmada | Implementação e consumidores | Testes |
| --- | --- | --- | --- |
| Análise de fontes | `inspect_source` só listava definições de até 40 `.py` e **falhava** acima disso (`source_report.py`, laço com `len(receipts) >= 40`). Um pedido de auditoria virava um inventário de nomes. | [source_analysis.py](../../app/core/source_analysis.py): mapa (linguagens, pastas, configs, dependências Python/npm), módulos (docstring, classes com métodos, funções, linha), relações (imports internos, hubs, fluxos a partir dos pontos de entrada), riscos por padrão com `arquivo:linha` e trecho, cobertura (lidos, excluídos com motivo, não lidos por limite). Limites: 400 arquivos, 256 KiB/arquivo, 8 MiB, 2.000 pastas. Consumido por `build_source_report` (Controller, CLI e Lab via `create_source_report`). | `test_source_analysis.py` (10) |
| Cobertura honesta | O relatório podia sugerir auditoria completa. | Acima do limite o relatório sai **parcial**, com contagens e exemplos do que ficou de fora, nota destacada, rodapé "Cobertura parcial" e `complete=False` no Outcome. Mesmo com cobertura completa, a auditoria semântica é declarada parcial (análise estática). | `test_more_files_than_the_limit_is_partial_never_integral`, Controller |
| Fundamentação | Nada conferia se `arquivo:linha` sustentava a afirmação. | `grounding_errors` reabre cada linha citada (achados e definições) e exige o mesmo trecho. Relatório não é gerado com achado sem sustentação; a verificação independente refaz a análise com os mesmos limites registrados no recibo. | `test_changed_source_after_analysis_loses_grounding`, `test_tampered_source_fails_independent_check` |
| Privacidade da origem | Risco de ler segredos. | `.env`, chaves, credenciais e pastas geradas nunca são lidos; o conteúdo vira dado, nada é executado nem enviado. | `test_secret_is_never_read_or_reported` (canário), `test_analysis_never_writes_to_the_source` |
| Formato do relatório | Só PDF de inventário. | O mesmo caminho entrega PDF ou DOCX (`format`), com política, objetivo e roteamento do Controller atualizados. Zero chamadas de modelo na análise. | `test_report_in_docx_is_verified_and_partial_when_truncated`, `test_planner_sends_docx_analysis_to_source_report`, `test_source_analysis_beyond_limit_is_delivered_as_partial_docx` |
| Consciência de capacidades | Incidente original: o modelo declarou "não tenho acesso", entregou template e o texto foi aceito. | `ChatAgent` confronta a afirmação com o inventário real da volta: com ferramentas de leitura oferecidas e não usadas, descarta o texto (`on_reset`), informa as ferramentas disponíveis e repete uma vez. Limitação verdadeira (leitura tentada e recusada) é mantida. | `test_capability_grounding.py` (5) |

## 2. Falhas reais encontradas durante a entrega

| Falha | Correção |
| --- | --- |
| Proteção contra templates recusava trechos de código citados (JSX `{{__html: x}}`). | Bloco `code` e células de tabela são literais: só marcadores explícitos (`[PREENCHER…]`, "lorem ipsum") contam; texto corrido mantém a proteção completa. |
| `from pacote import modulo` resolvia para `__init__.py`; fluxos saíam errados. | Import registra o submódulo e ignora o pacote quando o submódulo existe. |
| Verificador refazia a análise com limites padrão: entrega parcial voltava "completa". | Limites vão no recibo e a verificação usa os mesmos. |
| Conferência do PDF falhava quando uma célula atravessava a página (leitor extrai fragmentos fora de ordem e intercala cabeçalho/rodapé). A primeira correção também apagava frases iguais ao rodapé. | Cabeçalho, rodapé e "Página X de N" retirados por posição em cada página; texto corrido conferido por substring exata; células de tabela conferidas palavra a palavra. Comparação ignora apenas espaços. |
| Eixo do gráfico em notação científica (`2.552e+04`). | Números formatados em pt-BR. |

## 3. Comparação com a baseline (Entrega A)

| Cenário | Baseline | Candidata |
| --- | --- | --- |
| `app/core` real (118 arquivos) | Recusado (> 40 fontes) | 9 páginas, 341 textos conferidos, cobertura completa, 27 pontos de atenção com `arquivo:linha`, 1,5 s, zero chamadas de modelo |
| Repositório sintético com 14 fontes e limite 5 | Recusado | Relatório parcial: 5 lidos, 9 não lidos listados |
| Pedido "analise … e gere um Word" | DOCX inexistente para análise | DOCX verificado, Outcome parcial |
| Modelo afirma não ter acesso a arquivos | Texto aceito | Texto descartado, ferramenta real usada |
| Sondagem nativa (app Qt, perfil sintético) | `relatorio_fontes.pdf` de inventário (13 KB) | `analise_fontes.pdf` (20 KB), cartão "arquivo conferido" após reload, resposta com cobertura — [evidência](../research/artifact-delivery-validation-entrega-b/) |

## 4. Verificação

Gate completo com fontes congeladas: CODE_READY e MAIN_READY, `source_unchanged=true`, digest
`73de3e32668fbe08687530ddaa702664c1dcc61769d1afb3e39aaf7b234ac0f8`, 966 testes em 111 s, smoke em 18 s —
[entrega-b-gate.json](entrega-b-gate.json). Sondagem nativa isolada: `completed`, 11 capturas, console vazio, cartão
visível e pintado. PRODUCTION_READY permanece falso.

## 5. Matriz das 15 frentes (variações desde a Entrega A)

| Frente | Estado | Mudança nesta entrega |
| --- | --- | --- |
| 6. Verification Engine | VERIFIED em fixture para análise de fontes (recibos, fundamentação, cobertura) e documentos | Fundamentação por arquivo:linha |
| 8. Inteligência conversacional | PARTIAL | Falsa incapacidade confrontada com ferramentas reais |
| 9. Segurança e isolamento | PARTIAL | Segredos excluídos da análise; nada executado |
| 10. Context Engineering | PARTIAL | Evidência estruturada em vez de código bruto; híbrido semântico ainda não avaliado |
| 15. Artifact Engineering & Delivery | INTEGRATED | Relatórios de análise em PDF/DOCX com cobertura honesta |

As demais frentes seguem como no relatório da Entrega A.

## 6. Não implementado nesta entrega

- Síntese narrativa por modelo sobre a evidência estruturada (exige inferência autorizada); o relatório atual é
  determinístico e não interpreta intenção de design.
- Embeddings multilíngues locais e ranking híbrido avaliado (exige baixar modelo local, não autorizado).
- Corpus PT-BR de conversação e avaliação por agente.
- Análise de linguagens além de Python e JS/TS em profundidade; riscos fora dos padrões conhecidos não aparecem.
- Entregas C e D (Maestro estrutural, observadores WEB/DESKTOP, orçamento universal, ciência e produção).
