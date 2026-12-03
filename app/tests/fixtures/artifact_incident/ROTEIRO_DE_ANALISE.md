# Roteiro de Análise — Creative AIx

Use este roteiro como checklist ao ler cada parte do código em `C:\Fixture\CreativeAIx`. Para cada item, anote o caminho do arquivo e um resumo curto — esse material alimenta diretamente o `RELATORIO_TECNICO_TEMPLATE.md`.

## 1. Orquestrador / Maestro
- Qual arquivo contém a classe/função principal do orquestrador?
- Como ele descobre e carrega os agentes (import dinâmico, registro manual, plugin, config.yaml)?
- Qual é o ciclo de vida de uma execução: recebe pedido → decide agente(s) → executa → valida → retorna?
- Existe fila, assincronismo (async/await), threads ou é síncrono?
- Como erros de um agente são tratados pelo orquestrador (propaga, captura, retry, fallback)?
- Há algum limite de iterações, timeout ou proteção contra loops infinitos?

## 2. Agentes
- Quantos agentes existem e qual a responsabilidade de cada um (nome do arquivo/classe + papel)?
- Os agentes compartilham uma interface/contrato comum (classe base, protocolo)?
- Como um agente recebe contexto/memória e como devolve resultado ao Maestro?
- Existe especialização por domínio (ex.: agente de código, agente de texto, agente de revisão)?

## 3. Políticas de validação
- Onde ficam as regras de validação (pasta/arquivo específico)?
- A validação ocorre antes da execução (entrada), depois (saída), ou nos dois pontos?
- As políticas são hardcoded, configuráveis via `config.yaml`, ou plugáveis (ex.: lista de validadores)?
- Existem políticas de segurança (ex.: bloqueio de comandos perigosos, sanitização de entrada, limites de tamanho)?

## 4. Memória
- Que tipo de memória existe (curto prazo/sessão, longo prazo/persistente, vetorial, arquivo simples)?
- Onde os dados são persistidos (arquivo local, banco, serviço externo)?
- Como a memória é lida/escrita pelo orquestrador e pelos agentes — há risco de condição de corrida (concorrência)?
- Existe expurgo/retenção de dados antigos ou a memória cresce indefinidamente?

## 5. config.yaml
- Quais são as principais chaves de configuração (modelos usados, chaves de API — confirmar que não há segredo real exposto, limites, timeouts, feature flags)?
- A configuração é validada ao carregar (schema, valores default, erro claro se campo faltando)?
- Há separação entre configuração de desenvolvimento e produção?

## 6. Scripts de avaliação
- Como os scripts de avaliação medem qualidade/performance (métricas, benchmarks, testes automatizados)?
- Eles rodam de forma independente do orquestrador ou dependem dele?
- Existe comparação entre versões (regressão) ou apenas execução pontual?

## 7. Fluxo de execução ponta a ponta
- Desenhe mentalmente (ou em texto) o caminho: entrada do usuário → Maestro → seleção de agente(s) → chamada de modelo/ferramenta → validação → memória → resposta final.
- Em que ponto(s) existe tratamento de erro visível ao usuário final?
- Existe algum ponto de log/observabilidade (prints, logging estruturado, métricas)?

## 8. Padrões de design candidatos a identificar
- Orquestrador central (Mediator / Orchestrator pattern)?
- Agentes como Strategy (comportamento intercambiável por interface comum)?
- Pipeline de validação (Chain of Responsibility)?
- Configuração centralizada (Singleton de config ou injeção via config.yaml)?
- Factory para criação de agentes?

## 9. Riscos e lacunas típicos a verificar
- Segredos (chaves de API) hardcoded no código ou no config.yaml versionado?
- Ausência de testes automatizados ou cobertura baixa?
- Falta de timeout/circuit breaker em chamadas a modelos externos?
- Tratamento de exceção genérico demais (`except Exception: pass`) que esconde falhas?
- Falta de versionamento/contrato explícito entre Maestro e agentes (mudança em um quebra o outro silenciosamente)?
- Memória sem limite de crescimento (risco de custo/performance)?

## 10. Sugestões de evolução — perguntas-guia
- O projeto se beneficiaria de testes automatizados end-to-end simulando o Maestro com agentes mock?
- Vale introduzir observabilidade estruturada (logs com correlação de execução, métricas de latência por agente)?
- A validação deveria ser extraída para um módulo plugável e versionado separadamente?
- Existe espaço para cache de respostas de memória/modelo para reduzir custo e latência?
- A configuração deveria ter validação de schema (ex.: Pydantic) para falhar cedo com mensagens claras?

---
Após preencher as respostas acima com base no código real, transfira os achados para as seções correspondentes do `RELATORIO_TECNICO_TEMPLATE.md`.
