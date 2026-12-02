# Creative AIx — Estratégias, orçamento e fronteiras de produção

O trabalho partiu do checkout sobre `5685089`, com as alterações locais do incremento de grafos. O digest registrado na entrega anterior foi `2deed6931664df0fc4c38316d6adfc6e6c871707bc9ebfc271c64256d742c3eb`.

| Frente | Implementação validada | Abertura restante |
| --- | --- | --- |
| Replanejamento | Em um grafo composto, o seletor recebe o objetivo, um código de falha anterior ao efeito e as alternativas de leitura já registradas. Só pode devolver uma opção enumerada. A decisão preserva os resultados concluídos e o ordinal persiste quando o grafo usa checkpoint. Uma fixture com a mesma quota de uma alternativa falha em ordem fixa e passa com o seletor simulado. | A maioria dos pedidos abertos do Maestro ainda usa o caminho sequencial. A nova seleção está integrada ao contrato de grafos e depende de alternativas declaradas pelo adaptador. Inferência real não foi avaliada. |
| Orçamento | O perfil estrito do Ollama local envia `num_ctx` e `num_predict`, reserva tokens antes do despacho e liquida a partir do uso reportado. A fixture reabre o banco e encontra 22 tokens, uma chamada e custo de API zero. Uma CLI externa sem teto comprovado é recusada nesse perfil. | Gateways compatíveis com OpenAI sem contagem garantida, voz ao vivo e delegações externas continuam sem cobertura completa. Estimativa conservadora do contexto não substitui contagem do tokenizador. |
| UIA, voz e visão | Janela Win32 oculta da fixture conferida por UIA, com identidade preservada durante alteração do valor. SAPI gravou 65.381 amostras a 22.050 Hz em WAV temporário. O OCR nativo leu texto e limites de uma imagem sintética. | BrowserPilot e AppPilot em aplicações e contas descartáveis, foco real entre janelas, microfone, STT, Piper e Vision multimodal ponta a ponta. |
| Holdout | O script Windows provisiona um diretório novo com ACL protegida, controle do avaliador e negação ao SID autor. A criação e a leitura do avaliador passaram em pasta temporária. A operação do autor exige o token do usuário autor e retorna sucesso apenas se a leitura for negada. | A prova com dois usuários reais não foi executada. Corpus e avaliador precisam ser movidos para essa fronteira, e o resultado independente precisa ser vinculado à promoção do Lab. |
| Atualização | O seletor de releases verifica assinatura RSA-PSS/SHA-256, pin da chave pública, hash do pacote e sequência. Mantém slots locais e troca o seletor atomicamente. Rollback requer o slot anterior autêntico e preserva a sequência máxima para impedir reaplicação de release antigo. | Canal de distribuição, chave pública de produção, integração com launcher/instalador, migrações de dados e rollout real. |

## Contratos operacionais

O orçamento Ollama é opt-in em `execution.ollama_context_tokens`, em conjunto com o orçamento de modelos da tarefa. A configuração offline continua exigindo autorização explícita para modelos locais. Os adaptadores continuam recusando endpoints sem limites comprováveis. A janela segue o contrato do Ollama descrito na [documentação de contexto](https://docs.ollama.com/context-length).

A administração de slots depende de um diretório local gravável só por um operador de atualização confiável. A confiança vem do SHA-256 do módulo RSA público, distribuído por canal independente. A assinatura cobre o manifesto e ele cobre o SHA-256 do pacote. O script usa [RSA.VerifyData do .NET](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.rsa.verifydata). A operação valida e seleciona o pacote, sem executar ou extrair o instalador. O teste gera uma chave efêmera em memória de processo exclusivamente para assinar as fixtures.

A máquina de avaliação precisa de dois usuários locais distintos sem privilégios administrativos e de um diretório pai de confiança do avaliador. O teste de negação deve ser feito pelo usuário autor. Um SID fictício serve para inspecionar a ACL, mas não comprova acesso negado de outra sessão. Não use o marcador como prova de avaliação científica isolada.

## Reproduzir

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
.venv/Scripts/python.exe -m unittest app.tests.test_model_providers app.tests.test_persistent_budget app.tests.test_composed_runtime
.venv/Scripts/python.exe app/scripts/check_native_components.py
.venv/Scripts/python.exe app/scripts/check_release.py
```

Execute `app/tests/smoke_release_slots.ps1` com PowerShell 7.4 ou superior e passe uma pasta temporária vazia em `-Root`. Para uma VM Windows dedicada, execute `scripts/check_holdout_isolation.ps1` sob o avaliador com `-Operation Provision`, `-Root`, `-EvaluatorSid` e `-AuthorSid`. Execute `ProbeEvaluator` sob a mesma identidade e `ProbeAuthor` sob a identidade autora. Nenhum dos scripts cria contas ou instala certificados.

`PRODUCTION_READY` permanece falso. A validação usa transportes simulados, recursos temporários e APIs nativas locais. O trabalho não realizou inferência paga, alteração de credenciais, commit ou push.

## Resultado final

O gate completo aprovou CODE_READY e MAIN_READY com digest estável `3d41b99ef0a1130af16e3b99918372abd6a8ccdf73e2376f70da29e9007bbc72`. Os 49 testes focados passaram. As sondagens Win32, SAPI e OCR, o smoke do seletor assinado e a provisão da ACL temporária também passaram.
