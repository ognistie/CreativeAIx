# Consulta documental delimitada

`ler_arquivo` conserva `linha_inicial`/`max_linhas` e acrescenta:

| Formato | Campos | Limites |
| --- | --- | --- |
| PDF | `pagina_inicial`, `max_paginas` | 1–12 por janela; até 200 páginas no documento |
| PPTX | `slide_inicial`, `max_slides` | 1–12 por janela; até 1.000 slides no documento |

Campos de formato incorreto, índices inválidos e relações externas são recusados. O resultado identifica
página/slide e indica quando é parcial. PDF usa QtPdf instalado; PPTX usa relações e XML internos do pacote,
respeitando a ordem declarada dos slides. Não instala leitores nem executa macros, fórmulas ou OCR.

`buscar_arquivos` pode buscar conteúdo em PDF/DOCX/PPTX/XLSX/XLSM além do texto simples. Cada achado mantém
caminho e unidade (página, slide, parágrafo ou aba/linha). A busca Office limita 24 documentos, 8 MiB agregados,
5 MiB por arquivo; até dez páginas PDF, trinta slides, mil parágrafos/linhas e três abas por documento.
Os limites são declarados no resultado como busca parcial. Não encontrar um trecho nesse recorte não prova
que ele esteja ausente de todo o documento ou diretório.

Os parsers recebem snapshots estáveis. ZIP limita membros, expansão e XML; fontes redirecionadas e arquivos
de credenciais continuam bloqueados. O QtPdf é destruído antes de apagar o snapshot, liberando o handle no
Windows mesmo quando a página pedida é inválida. Conteúdo que entrar em contexto remoto passa por concessão
de `file_egress`, incluindo resultados de busca e versões dos bytes.

`tests.test_chat_document_windows` usa PDF com duas páginas, slides XML em ordem diferente dos nomes físicos,
DOCX gerado pelo builder e XLSX real. Verifica seleção, origem, parcialidade, índices e relações externas.
`tests.test_chat_file_snapshots` e `tests.test_file_egress` cobrem os contratos de bytes/escopo/consentimento.
