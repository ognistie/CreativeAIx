# Entrega A — Qualificação da candidata e Artifact Engineering

Data de referência: 3 de dezembro de 2026. HEAD `a26dd2cfc5f8aa134504f557e97c896b0bf04942` com as alterações locais
acumuladas (incluindo a passagem de contexto [technical-handoff-2026-12-03.md](technical-handoff-2026-12-03.md)).
Nenhuma chamada paga, nenhum dado pessoal lido, nenhum commit ou push.

## 1. P0 — Qualificação da candidata recebida

| Verificação | Resultado | Evidência |
| --- | --- | --- |
| Baseline antes de qualquer mudança | HEAD, digest `5aa6ae30…`, locks e SHA-256 de 83 arquivos alterados/novos | [entrega-a-baseline.json](entrega-a-baseline.json) |
| Gate completo, fontes congeladas | CODE_READY e MAIN_READY verdadeiros, `source_unchanged=true`, digest igual ao da baseline, PRODUCTION_READY falso | [entrega-a-p0-gate.json](entrega-a-p0-gate.json) |
| UI e contratos | 76 testes React, typecheck, build:check, contrato TS, tokens e vault aprovados | saída local da sessão |
| Sondagem nativa isolada | `completed` no JSON, **mas a captura do cartão mostrava a tela de abertura** | [validação p0](../research/artifact-delivery-validation-p0/) |

**Falha real encontrada na evidência.** Depois do reload a tela de abertura cobre o app (que fica `invisible`).
A sondagem clicava em botões presentes no DOM, mas invisíveis, e fotografava antes de o cartão aparecer.
O critério foi endurecido, não afrouxado: a sondagem agora exige abertura dispensada, botão visível e não
recortado, e uma captura com conteúdo pintado (imagem uniforme é recusada) antes de clicar em Abrir/Salvar. A
primeira repetição sem a checagem de pintura também produziu captura vazia; ambas as tentativas foram mantidas.

| Rodada | Resultado | Evidência |
| --- | --- | --- |
| p0 (critério antigo) | Cartão não visível na captura | [artifact-card.png](../research/artifact-delivery-validation-p0/artifact-card.png) |
| p0b (visibilidade) | Cartão visível com resposta parcial honesta | [validação p0b](../research/artifact-delivery-validation-p0b/) |
| entrega-a (visibilidade + pintura) | `completed`, 11 capturas (no repositório ficam só resultado, cartão e PDF), console vazio, cartão "PDF · 13 KB · arquivo conferido" após reload, abrir e salvar cópia conferidos | [validação final](../research/artifact-delivery-validation-entrega-a/) |

A abertura ainda é interceptada em `QDesktopServices` (nenhum leitor PDF externo é lançado). A conversa restaurada
após reload foi comprovada; reinício completo do processo não foi exercitado nesta sondagem.

## 2. Artifact Engineering

| Capacidade | Problema original | Implementação e consumidor | Testes |
| --- | --- | --- | --- |
| Manifesto declarativo v2 | Só `title` + `paragraphs` | [document_model.py](../../app/core/document_model.py): títulos 1–3, parágrafos, listas, tabelas com legenda, citações, destaques, gráficos de barras a partir de números do manifesto, quebra de página, sumário, cabeçalho, rodapé e referências. v1 continua aceito. Consumido por `build_document`, `artifact_planner` e o verificador. | `Manifest.*` |
| Segurança do conteúdo | Texto do modelo poderia ser interpretado | Todo texto é escapado (HTML no PDF, XML no DOCX). Sem imagens externas, caminhos ou HTML do modelo. Marcadores (`[PREENCHER]`, `{{x}}`, "lorem ipsum") recusados. | `test_model_text_is_never_markup`, inválidos |
| PDF profissional | PDF de texto corrido | `render_pdf`: layout na resolução do PDF, cabeçalho, rodapé, "Página X de N", sumário com página real (2 passagens), tabelas e gráficos. Conferido visualmente em páginas renderizadas; três defeitos de layout corrigidos na sessão. | `test_rich_pdf_and_docx_keep_every_text_and_are_restorable` |
| DOCX | Recusado ("não disponível") | `render_docx`: WordprocessingML sem dependência nova (instalação não autorizada), estilos, listas numeradas, tabelas, imagem do gráfico, campo de sumário e paginação no rodapé. | idem + `PlannerRoutesDocx` |
| Verificação independente | Uma checagem de texto do PDF | `independent_check('create_document')` com camadas: formato, integridade (SHA-256 do recibo), fidelidade (todo texto do manifesto no arquivo), ausência de marcadores. Veracidade e objetivo completo ficam **não verificados**. DOCX lido por parser próprio que recusa macro, OLE, partes inesperadas e links externos. | `LayeredVerification.*`, `test_docx_verifier_refuses_*` |
| Objetivo e política | Pedido de Word não era reconhecido | `requested_format` entende "documento Word"; `Goal` exige `create_document` com o formato pedido; política recusa formatos desconhecidos. | `test_goal_requires_the_requested_document_format`, Controller |
| Entrega na conversa | Cartão sem estado | Cartão mostra formato, tamanho e "conferindo / arquivo conferido / indisponível". DOCX usa o mesmo registro, abrir e salvar. | sondagem nativa, `test_docx_request_is_rendered_verified_and_delivered_through_controller` |
| Leitura de DOCX | Dependia de `python-docx` ausente | `artifact_qa` usa o leitor próprio quando o pacote não existe. | `test_artifact_qa_reads_docx_without_external_parser` |

**Bug encontrado pelos testes.** Com agente ausente na execução, a tarefa falhava com `error=None` e a resposta não
explicava o motivo. Agora o Controller registra qual agente faltou (`test_missing_agent_reports_the_reason`).

**Comparação com a baseline (fixtures).** Pedido de Word: a baseline devolvia "DOCX ainda não disponível"; a candidata
gera DOCX real, conferido por parser separado e acessível pelo cartão. Plano PDF para pedido DOCX: recusado antes do
despacho. O incidente original (três Markdown) continua recusado (`test_original_incident_manifest_cannot_fulfil_pdf_goal`).

## 3. Verificação final

| Verificação | Resultado |
| --- | --- |
| Testes novos | 13 em `test_document_engineering.py`, 3 no Controller (`test_task_ledger.py`) |
| Suítes vizinhas | 100 aprovados (documentos, ledger, objetivo, sessão, verificação, planilha, confiabilidade) |
| Gate completo | CODE_READY e MAIN_READY, `source_unchanged=true`, digest `0284d19b7c0354d003425a1882232c589be4a2b6d322e0a45458d312f7c34803`, 950 regressões em 144 s, smoke em 27,5 s — [entrega-a-final-gate.json](entrega-a-final-gate.json) |
| UI | 76 testes React, typecheck, build regenerado |
| Nativa | Ver tabela da seção 1 |

Tudo é fixture/transporte simulado/ferramenta local real. Não houve inferência real: a qualidade do conteúdo que um
modelo escreveria nos manifestos não foi medida.

## 4. Matriz das 15 frentes

| Frente | Estado após a Entrega A | Próxima evidência necessária |
| --- | --- | --- |
| 1. Observabilidade | INTEGRATED (ledger por nó; recibo de documento com hash e sessão) | Latência por fase e TTFT útil |
| 2. Integridade do runtime | VERIFIED nos contratos delimitados anteriores | Reinício geral de planos abertos |
| 3. Modularidade | INTEGRATED (renderizadores separados do registro e do verificador) | Consolidar consumidores |
| 4. Memória e aprendizado | PARTIAL (barreiras E3/E4 preservadas) | Utilidade e validade medidas |
| 5. Independência de modelos | PARTIAL | Competência real por modelo |
| 6. Verification Engine | VERIFIED para formato/integridade/fidelidade de PDF e DOCX; veracidade não verificada | Verificadores semânticos por domínio |
| 7. Runtime adaptativo | PARTIAL | Patches estruturais de nós pendentes |
| 8. Inteligência conversacional | PARTIAL | Corpus PT-BR e avaliação cega |
| 9. Segurança e isolamento | PARTIAL (conteúdo escapado, DOCX sem macro/link) | Identidades distintas, corridas de filesystem |
| 10. Context Engineering | PARTIAL | Híbrido avaliado e orçamento por modelo |
| 11. Navegação e Computer Use | BLOCKED para certificação (sem VM) | Ambiente dedicado |
| 12. Distribuição | BLOCKED (sem cadeia de assinatura) | Instalador e rollback de dados |
| 13. Meta-Harness e RSI | PARTIAL; promoção isolada BLOCKED | Atestação independente |
| 14. Validação científica | PARTIAL | Corpus 30/20 e inferência autorizada |
| 15. Artifact Engineering & Delivery | INTEGRATED e VERIFIED em fixture para PDF e DOCX ricos, registro, cartão após reload | Ver pendências abaixo |

## 5. Pendências da frente 15 (não implementadas nesta entrega)

- Análise real de código além do inventário AST (Entrega B): leitura segmentada e síntese com `arquivo:linha`.
- Exportação para destino pedido em linguagem natural, com autorização e prova de pós-condição.
- Versionamento e edição de documento anterior por follow-up.
- Prévia dentro do app; PPTX, CSV, Markdown e JSON como formatos oficiais.
- Quotas, retenção, limpeza de órfãos e reconciliação de queda no registro genérico de documentos.
- Reinício completo do processo na sondagem; leitor PDF real em ambiente dedicado.

PRODUCTION_READY permanece falso.
