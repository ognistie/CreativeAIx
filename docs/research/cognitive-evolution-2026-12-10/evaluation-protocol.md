# Protocolo local congelado antes da candidata

Base: db4edaa38dd130c390f985f845dc492eb3b8605c. Data: 10/12/2026.
Sem modelos, chamadas pagas, downloads, contas pessoais ou publicação.

## Hipóteses e critérios

| Área | Controle | Candidata | Aceitação anterior à execução |
| --- | --- | --- | --- |
| Workflow | leitura FILE determinística existente | reutilização qualificada do contrato | conteúdo integral correto em arquivo temporário, zero chamadas em ambos, nenhuma permissão nova |
| Generalização | um caminho de treinamento | dois caminhos de treinamento e caminho novo | três runs distintos; não promover por repetir o mesmo recibo; recusar mudança de contrato |
| Falha | execução comprovada | falha ou evidência adulterada | não qualificar; replay falho suspende reutilização |
| Experiência | success booleano histórico | recibos e objetivo atual | sucesso operacional isolado não vira objetivo comprovado; remover segredos e conteúdo desnecessário |
| UI/anexos | RPC rejeita ou aceita parte | envio transacional | não executar pedido sem anexos; preservar rascunho; nenhuma duplicidade concorrente |
| UI/execução | evento atrasado com run_id antigo | filtro de execução | evento antigo não encerra, reabre nem contamina tarefa nova |
| MCP | initialize/list stdio | tools/call de capacidades | processo real, sem histórico pessoal, resposta de leitura válida e limite de argumentos |
| Memória | lexical/BM25/RRF existentes | mecanismo atual preservado | medir novamente o mesmo corpus; sem mudar limiares pelo resultado observado |

## Distinções obrigatórias

- Teste com transporte falso comprova contrato; não comprova inferência do modelo.
- Teste com arquivo temporário real comprova o efeito específico conferido; não comprova competência geral.
- O corpus atual é público/de desenvolvimento; não é holdout independente.
- A/B/C/D com RSI promovido exige categorias publicáveis, custódia externa e inferência autorizada.
  Não rotular execução sem RSI como braço D.
- Latências de testes e do app são medidas distintas. P95 só com amostra suficiente; uma captura não fornece distribuição.
- Não ajustar parâmetros, rótulos ou critérios reservados após observar falhas.

## Comandos da baseline

```powershell
.venv/Scripts/python.exe app/scripts/check_release.py --code-only --output docs/research/cognitive-evolution-2026-12-10/baseline-gate.json
.venv/Scripts/python.exe app/scripts/retrieval_benchmark.py --output docs/research/cognitive-evolution-2026-12-10/baseline-retrieval.json
# Dentro de ui/: npm run typecheck; npm test; npm run build:check
.venv/Scripts/python.exe app/scripts/check_native_isolated.py --evidence docs/research/cognitive-evolution-2026-12-10/baseline-native
```

A captura inicial no sandbox falhou no servidor loopback. A repetição fora do sandbox usa perfil temporário
offline e passou com dez telas. Um smoke direto sem PYTHONIOENCODING falhou por cp1252; com UTF-8 passou.
Esses diagnósticos permanecem separados do gate integrado, que já define UTF-8 no subprocesso.
