# Creative AIx — Grafos compostos, memória e inventário

## Baseline e escopo

O checkout continua sobre `5685089`. A referência anterior aprovada tinha o digest `7f3be962ba51851a5495c96b2ff7b8d3bf9a8ce4d0f54ce34153838d8f14fef8`. O fluxo documento → planilha tinha checkpoints próprios e a coordenação de etapas estava dentro do workflow. A versão candidata usa o mesmo coordenador headless nos três fluxos exercitados abaixo. As decisões de autorização e a verificação de recursos permanecem nos adaptadores da aplicação.

| Caso controlado | Referência anterior | Candidata |
| --- | --- | --- |
| FILE → DATA | Fluxo delimitado retomável | Mesmo contrato externo, checkpoints antigos preservados, coordenação compartilhada e reservas SQLite no caminho CLI |
| FILE → CODE | Sem demonstração no coordenador comum | Leitura de arquivo local, retomada da evidência e criação real de README pelo construtor CODE. A verificação compara conteúdo e confirma que duas retomadas não repetem os despachos |
| WEB → DATA | Sem demonstração no coordenador comum | A vista primária da fixture declara que não há conteúdo. A alternativa usa HTTP em loopback e a leitura gera planilha real. O teste reabre a planilha e confere células |
| Publicação interrompida | Bloqueada no workflow documento → planilha | A regra também vale no checkpoint genérico. Intenção sem recibo impede retomada automática |
| Histórico e vault | Seleção separada | O chat pode reunir turnos anteriores e referências elegíveis de fábrica em um pacote local limitado. O teste inclui tentativa de fechar a marca de delimitação |

Os testes usam arquivo, HTTP e OpenPyXL reais em ambiente controlado. A falha da vista WEB é uma fixture. O fluxo FILE → CODE produz um arquivo de documentação e não executa subprocessos de código. Zero alegações de competência de inferência real derivam desses testes.

```mermaid
flowchart TD
    A[Objetivo e plano aprovado] --> G[TaskSchedule]
    G --> C[Coordenador composto]
    C --> R[Checkpoint com lease e vínculo de escopo]
    R -->|recibo de etapa concluída| V[Conferência sem repetir despacho]
    R -->|leitura pendente| S[Etapa e alternativas autorizadas]
    R -->|efeito pendente com intenção| M[Revisão manual]
    S --> B[RunContext e reserva persistente]
    B --> T[Adaptador da ferramenta]
    T --> R
```

## Contratos e arquivos

- `app/core/composed_runtime.py` coordena os nós tipados pelo `TaskSchedule`. O chamador registra adaptadores e verificadores confiáveis. As alternativas são predefinidas, limitadas a leituras e admitidas por falha explícita anterior ao efeito. O API de retomada vincula o plano, a política, o objetivo e a identidade de escopo fornecida pelo chamador. O checkpoint só vale uma vez por lease. O modelo não recebe acesso a esse contrato.
- `app/core/document_workbook.py` usa o coordenador comum no desktop e CLI. O checkpoint anterior continua aceito sob suas regras originais. O orçamento documentado no checkpoint limita a nova integração SQLite. Uma tentativa de retomada com limite maior mantém o teto original.
- `app/agents/chat_agent.py`, `app/core/context_engine.py` e `app/core/brain.py` empacotam histórico e referências do vault. A ativação requer `chat.context_hybrid` e `chat.vault_context`. Conteúdo pessoal ou editado fica fora da inclusão automática proveniente do vault. A seleção preserva os filtros de curadoria e mantém a busca remota desativada para a resposta que contém memória local.
- `app/scripts/export_sbom.py` gera um inventário [CycloneDX 1.5](https://cyclonedx.org/docs/1.5/json/) a partir dos lockfiles Python e npm. É um inventário pré-build. Faltam inspeção do instalador assinado, árvore de dependências transitivas em execução e auditoria de vulnerabilidades.

## Matriz das 14 frentes

| Frente | Critério atingido | Pendente |
| --- | --- | --- |
| Maestro e Controller | Documento → planilha consome o coordenador compartilhado | Uso desse coordenador para planos arbitrários do Maestro |
| Scheduler | Junções em DAG, lease e checkpoints nos fluxos registrados | Paralelismo controlado, retenção e migração geral |
| Replanejamento | Alternativas de leitura predefinidas, persistidas e limitadas | Replanejamento semântico de subgrafos para objetivos abertos |
| Composição | FILE → DATA, FILE → CODE e WEB → DATA no mesmo coordenador | Exposição pela plataforma de todas as composições fora da fixture |
| Evidência | Recibos revalidados em checkpoints e separação E2/E3/E4 preservada | Critérios independentes para todos os objetivos abertos |
| CODE e DATA | Artefatos reais reabertos e confrontados | Verificação de semântica, execução e fórmulas |
| FILE | Checkpoint de leitura exige evidência atual | Leitura integral incremental para arquivos maiores |
| WEB e DESKTOP | HTTP local real na fixture, E2 preservado no navegador | UIA, contas, foco, abas, visão e pós-condições em Windows dedicado |
| MCP e EXTCODE | Fronteiras existentes preservadas | Isolamento e orçamento hierárquico de delegações |
| Conversação | Histórico e referências no mesmo pacote opt-in | Avaliação PT-BR mais ampla e contagem real por provedor |
| Voz e Vision | Integrações existentes | Validação nativa com dispositivos e fixtures isolados |
| Memória | FTS5 e filtros de elegibilidade preservados | Corpus independente e avaliação de relevância |
| Embeddings e conflitos | Ranking lexical e conceitual local existente | Embeddings multilíngues locais e resolução por confiança |
| Lab, RSI e produção | Gates preservados e inventário pré-build reproduzível | Holdout com identidade separada, inferência real autorizada, profiling, atualizações autenticadas e rollback de instalação |

## Reproduzir

```powershell
$env:PYTHONPATH = (Resolve-Path app).Path
.venv/Scripts/python.exe -m unittest app.tests.test_composed_runtime app.tests.test_document_workbook app.tests.test_vault_curation app.tests.test_supply_chain_inventory
.venv/Scripts/python.exe app/scripts/export_sbom.py "$env:TEMP/creative-aix-sbom.json"
.venv/Scripts/python.exe app/scripts/check_native_isolated.py
.venv/Scripts/python.exe app/scripts/check_release.py
```

## Bloqueios

A autorização atual cobre os testes locais e as fixtures controladas. Inferência paga requer autorização e orçamento explícitos. O ensaio de produção requer uma instância Windows e contas de teste dedicadas. O isolamento do holdout exige identidades distintas e custódia independente. Um rollout autenticado precisa de uma cadeia de assinatura e de uma origem de distribuição aprovadas. `PRODUCTION_READY` permanece falso.

## Evidência do inventário

O inventário gerado em `creative-aix-sbom.cdx.json` contém 403 componentes de lockfile, com 334 do npm e 69 do PyPI. SHA-256 `f9456e984929b1430c7488daf9639cfdb99fb6c6c35849671f4a2cc259f17153`.

## Gate final

O gate offline completo aprovou CODE_READY e MAIN_READY com digest estável `2deed6931664df0fc4c38316d6adfc6e6c871707bc9ebfc271c64256d742c3eb`. O smoke nativo voltou a registrar 10 capturas em perfil temporário, sem erros de console. PRODUCTION_READY permanece falso.
