# Creative AIx — CLI, observação de efeitos e qualificação

Data: 04/12/2026. Checkout: `main`, base Git `9419ba8`, com alterações locais anteriores preservadas. Sem commit, push, inferência paga, downloads, alteração de credenciais ou administração de contas.

## Escopo e estado real

Este incremento implementa uma entrada headless declarativa, observadores condicionais ligados ao Controller, um executor cego de avaliação de saídas e um comando de qualificação local. Não substitui componentes de runtime, memória, Lab ou distribuição.

As quatro frentes **não equivalem a produção integralmente qualificada**. A CLI executa planos explícitos FILE/CODE/DATA; não é uma CLI de conversação/voz nem um planejador generalista independente de modelos. Observadores comprovam pós-condições locais específicas; cliques arbitrários, envio remoto, salvamento em aplicativos e gateways continuam exigindo contratos próprios. O avaliador cego tem caminho executável para conta NTFS separada, mas não houve execução com duas contas, corpus independente ou assinatura aprovada. Produção permanece reprovada até evidência externa adequada.

## Implementações

### CLI declarativa compartilhada

`app/core/headless.py` e `app/scripts/harness_cli.py` usam `validate_plan`, `validate_steps`, `authorize`, `RunContext`, `StepRuntime`, `execute_graph`, `open_graph` e `BudgetJournal` existentes. O envelope contém `goal`, `session` e `plan.subtasks`; cada nó declara um passo e pode declarar dependências. Todo o plano é validado antes de inicializar o executor.

O modo headless de `AutomationEngine` evita iniciar VisionEngine/InteractionLayer. Não existe um executor paralelo de políticas. Ações de GUI, modelos, instalação e gateways não entram na lista offline. Não há aprovação automática; a callback de confirmação recusa. Parâmetros internos vindos do plano são recusados.

A retomada conserva vínculo ao objetivo, sessão, plano, versão de política e orçamento persistente do grafo. Recibos contêm identidade e hash dos recursos, com limite de 64 KiB e sem texto dos arquivos lidos. Arquivos alterados e pastas substituídas bloqueiam a retomada. Leitura refeita consome orçamento. Etapas com efeito concluídas são reconciliadas sem executar novamente; efeito iniciado sem resultado persiste como incerto e bloqueia replay.

`verified` na saída descreve as pós-condições dos passos. `goal_verified` permanece explicitamente falso: não se infere atendimento semântico integral do objetivo a partir de arquivos existentes.

Exemplo de envelope:

```json
{
  "goal": "Crie a pasta C:\\Trabalho\\Exemplo",
  "session": "sessao-escolhida",
  "plan": {"subtasks": [{
    "agent": "FILE", "task": "Crie a pasta C:\\Trabalho\\Exemplo",
    "steps": [{"action": "create_folder", "params": {"path": "C:\\Trabalho\\Exemplo"}}]
  }]}
}
```

```powershell
.venv/Scripts/python.exe app/scripts/harness_cli.py pedido.json --ledger C:/Trabalho/checkpoints --check
.venv/Scripts/python.exe app/scripts/harness_cli.py pedido.json --ledger C:/Trabalho/checkpoints --actions 20 --seconds 300
# Reutilizar o task_id emitido, sem alterar pedido, sessão ou limites:
.venv/Scripts/python.exe app/scripts/harness_cli.py pedido.json --ledger C:/Trabalho/checkpoints --resume cli-ID
```

### Observadores no fluxo efetivo

`app/core/effect_observation.py` é instanciado pelo Controller e usado por `RunContext.execute_step` antes/depois do despacho. A prova não vem do resultado do handler nem de parâmetros internos do modelo.

| Ação | Prova local | Recusa/limite |
| --- | --- | --- |
| `web_goto` | URL exata na página vinculada | URL diferente ou troca de página não comprova navegação |
| `web_new_tab` | objeto de página novo e URL exata | reutilizar a mesma aba não conta |
| `web_type` | valor exato em seletor único e mesma página/URL | fallback, seletor ambíguo ou mudança de documento não conta |
| `close_app` | HWND capturado da janela ativa correspondente deixa de existir | não prova salvamento nem fechamento de diálogos relacionados |

Falha de pós-condição após sucesso declarado vira `uncertain`, sem repetição automática. URLs e títulos não são copiados para a prova de telemetria; o recurso recebe hash. A conferência é somente leitura. Não há inferência de envio/compra/exclusão a partir de texto semelhante. O inventário continua conservador: esses observadores condicionais não removem artificialmente as 26 lacunas de verificação universal.

### Avaliação cega e fronteira externa

`app/scripts/evaluate_reserved.py` exige a sonda `ProbeEvaluator` de `scripts/check_holdout_isolation.ps1` antes de ler `cases.json` fora do checkout. Recebe saídas JSON de baseline e candidata, não executa código submetido, verifica completude/tipos e compara pelo protocolo fixo `blind-json-exact-v1`.

O corpus possui `cases: [{id, expected}]`; cada submissão possui `results: [{id, output}]`. A avaliação é de equivalência exata, adequada a contratos estruturados, não uma rubrica universal de inteligência. Exporta contagens, regressões, recuperações e hash do corpus; não exporta identificadores nem gabaritos. Custos e tokens sem recibos continuam `null`, não zero.

O resultado declara `promotion_allowed=false`, `independent_authority_verified=false`, `real_inference_verified=false`. Não existe novo caminho que burle o Lab. A sondagem autora deve ocorrer na outra conta; este comando não finge executá-la. Falta vincular atestado autenticado de autoridade aprovada à promoção científica. Um arquivo JSON preenchido manualmente não é essa autoridade.

### Qualificação local reproduzível

`app/scripts/qualify_runtime.py` executa sequencialmente gate completo, sonda de observadores, CLI real em subprocesso com retomada, seletor RSA-PSS/rollback existente e, com `--native`, UI Qt oculta com perfil descartável. `app/scripts/probe_effect_observers.py` cria somente janela própria oculta e tenta Chromium headless sem baixar dependências nem permitir rede.

O relatório sempre separa `local_checks_passed`, `source_unchanged`, `production_ready` e `independent_evaluation_ready`. Sondas de componente ou releases sintéticas não habilitam produção. Não há teste em contas pessoais.

```powershell
.venv/Scripts/python.exe app/scripts/qualify_runtime.py --native --output docs/research/reproducao-nova
```

Usar diretório novo para preservar os resultados anteriores. O navegador opcional ausente causa reprovação explícita da sonda; nenhum teste é marcado como aprovado por ausência de infraestrutura.

## Evidências e comparação

Os testes de `test_headless.py`, `test_effect_observation.py` e `test_reserved_evaluation.py` discriminam: execução/reconciliação versus repetição, sessão legítima versus sessão trocada, entrada original versus alterada, orçamento persistente versus novas ações, pós-condição real versus sucesso inventado, seletor único versus ambíguo e candidata melhor versus regressão. São testes conhecidos de desenvolvimento; não constituem corpus independente ou demonstração de inteligência geral.

Os gates anteriores em `next-cycle-gate.json` e `integrated-qualification-final-gate.json` ficam preservados. Seus digests diferem; não devem ser apresentados como experimento pareado de desempenho desta candidata. A comparação funcional é específica aos contratos acima, e os tempos de suíte não são latência de produto.

Resultados desta rodada: [qualificação](../research/runtime-completion-2026-12-04/qualification.json) e [gate](../research/runtime-completion-2026-12-04/gate.json). Digest das fontes: `fa2fca7102196f98d2835d9246ff32137f92207af9578f7593642404d758ad94`, estável durante a execução.

| Verificação executada | Resultado | Evidência/limite |
| --- | --- | --- |
| Gate completo | CODE_READY e MAIN_READY verdadeiros | 1154 testes Python; etapa de regressões 169,16 s no gate; sem skip adicional |
| Interface | Typecheck e 77 testes React aprovados | Carimbo do build e contrato também aprovados pelo gate; nenhum `ui/src` alterado neste incremento |
| CLI em subprocesso | Criação e retomada aprovadas | `cli-create.txt` e `cli-resume.txt`; mesma identidade da pasta após retomada |
| Slots assinados | Aprovado | `signed-slots.txt`; RSA-PSS com chave efêmera, adulteração, sequência e rollback; payload sintético |
| Qt / retomada | Aprovado | `native-resume/native-result.json`: `read_resume=completed`, 10 capturas, console vazio |
| Qt / artefato | Aprovado | `native-artifacts/native-result.json`: cartão e reload verificados, 11 capturas, console vazio; análise de fontes honestamente parcial |
| Janela nativa | Aprovado | `observers.json`: janela própria oculta presente/ausente; sem fechar aplicativo pessoal |
| Navegador real | Reprovado/bloqueado | `observers.json`: `ModuleNotFoundError`, Playwright indisponível; nenhum download executado |

O comando de qualificação retornou código **1**, corretamente: `local_checks_passed=false` por ausência do navegador. Isso não invalida os gates de engenharia aprovados e não pode ser omitido. `production_ready=false`, `independent_evaluation_ready=false` e zero chamadas pagas.

Os 14 testes novos são 6 da CLI, 5 dos observadores e 3 da avaliação cega. A subida de 1140 para 1154 é cobertura de engenharia, não ganho medido de inteligência. Os resultados anteriores e o bundle desta rodada foram preservados.

## Pendências e condições de liberação

| Frente | Implementado/validável localmente | O que ainda não está concluído |
| --- | --- | --- |
| CLI | Planos declarativos offline, execução, dependências, orçamento e retomada | Conversação/NL, voz e agentes com modelos/GUI pela CLI geral |
| Observadores | Navegação/aba/campo e ausência de janela, integrados ao Controller | Demais efeitos, recibos remotos autenticados, reconciliação durável WEB/DESKTOP após reinício |
| Avaliação | Executor cego, comparação pareada de saídas e barreira NTFS existente | Corpus de custódia independente, duas contas reais, atestado autenticado ligado à promoção |
| Produção | Gate, regressão UI, sondas nativas isoladas, CLI subprocesso, slots RSA-PSS sintéticos | Playwright/navegador autorizado, contas dedicadas, ensaios humanos de voz, assinatura aprovada e integração instalador/launcher/dados |

Não existem recursos locais que possam comprovar a identidade de um avaliador externo ausente ou uma assinatura de distribuição ainda não fornecida. Isso não impede os testes offline; também não autoriza simular aprovação. Para efeitos arbitrários, a ausência de pós-condição e de observador específico é dívida de implementação, não apenas impedimento de infraestrutura.

## Metodologia e continuidade

Skill aplicada: `senior-software-engineer`, lida em `C:/Users/Guilherme/.codex/skills/senior-software-engineer/SKILL.md`. Aplicação: contratos públicos antes de execução, reaproveitamento de componentes, validação do plano inteiro, falha explícita, testes negativos e preservação dos limites existentes.

Antes de outra intervenção, conferir os digests e alterações locais; não sobrescrever o trabalho anterior. Não promover para E4 ou aprendizado científico com base apenas nestas fixtures. Sem publicação autorizada nesta rodada.
