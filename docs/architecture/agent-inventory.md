# Inventário de agentes

Gerado por `app/scripts/agent_inventory.py` a partir do código; não edite à mão.
Fonte de verdade: `core/action_policy.TOOLS` (o que cada agente PODE pedir), `authorize` (offline),
`conventional_resume.READ_ONLY` (classe de efeito) e `verification.independent_check` (verificador).

## Agentes com ferramentas

| Agente | Módulo | Ferramentas | Com efeito | Com verificador independente |
| --- | --- | ---: | ---: | ---: |
| CODE | `agents/code_agent.py` | 6 | 5 | 5 |
| DATA | `agents/data_agent.py` | 3 | 2 | 2 |
| DESKTOP | `agents/desktop_agent.py` | 22 | 15 | 0 |
| EXTCODE | `agents/extcode_agent.py` | 2 | 1 | 0 |
| FILE | `agents/file_agent.py` | 9 | 5 | 4 |
| WEB | `agents/web_agent.py` | 13 | 8 | 0 |

## Agentes sem ferramentas próprias

| Agente | Módulo | Papel |
| --- | --- | --- |
| CHAT | `agents/chat_agent.py` | Conversa e respostas; pode entregar o pedido ao Maestro, nunca executa. |
| MAESTRO | `agents/maestro.py` | Planeja: escolhe agentes e monta o DAG; não executa ação nenhuma. |
| MEMORY | `agents/memory_agent.py` | Lê e grava o segundo cérebro (notas), sob as regras de memória. |
| VISION | `core/vision.py` | Descreve/localiza na tela; os cliques passam pelo DESKTOP e suas políticas. |

## Ferramentas

| Agente | Ação | Classe | Verificador | Offline | Retomada |
| --- | --- | --- | --- | --- | --- |
| CODE | `create_document` | efeito | sim | sim | só com recibo; senão revisão |
| CODE | `create_project` | efeito | sim | sim | só com recibo; senão revisão |
| CODE | `create_source_report` | efeito | sim | sim | só com recibo; senão revisão |
| CODE | `edit_project` | efeito | sim | sim | só com recibo; senão revisão |
| CODE | `revert_project` | efeito | sim | sim | só com recibo; senão revisão |
| CODE | `wait` | leitura | - | sim | roda de novo |
| DATA | `create_document` | efeito | sim | sim | só com recibo; senão revisão |
| DATA | `create_workbook` | efeito | sim | sim | só com recibo; senão revisão |
| DATA | `wait` | leitura | - | sim | roda de novo |
| DESKTOP | `app_search` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `app_task` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `app_type` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `blank_document` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `click` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `close_app` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `focus_window` | leitura | - | não | roda de novo |
| DESKTOP | `hotkey` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `open_app` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `open_in_editor` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `open_path` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `screenshot` | leitura | - | não | roda de novo |
| DESKTOP | `type_text` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `uia_click` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `uia_type` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `vision_analyze` | leitura | - | não | roda de novo |
| DESKTOP | `vision_click` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `vision_type` | efeito | condicional (host) | não | só com recibo; senão revisão |
| DESKTOP | `vision_verify` | leitura | - | não | roda de novo |
| DESKTOP | `wait` | leitura | - | sim | roda de novo |
| DESKTOP | `wait_for_element` | leitura | - | sim | roda de novo |
| DESKTOP | `wait_for_window` | leitura | - | sim | roda de novo |
| EXTCODE | `ext_code_task` | efeito | condicional (host) | não | só com recibo; senão revisão |
| EXTCODE | `wait` | leitura | - | não | roda de novo |
| FILE | `copy_file` | efeito | sim | sim (só pastas do pedido) | só com recibo; senão revisão |
| FILE | `create_folder` | efeito | sim | sim (só pastas do pedido) | só com recibo; senão revisão |
| FILE | `delete_file` | efeito | sim | sim (só pastas do pedido) | só com recibo; senão revisão |
| FILE | `find_files` | leitura | - | sim (só pastas do pedido) | roda de novo |
| FILE | `list_files` | leitura | - | sim (só pastas do pedido) | roda de novo |
| FILE | `move_file` | efeito | sim | sim (só pastas do pedido) | só com recibo; senão revisão |
| FILE | `open_path` | efeito | condicional (host) | sim (só pastas do pedido) | só com recibo; senão revisão |
| FILE | `read_file` | leitura | sim | sim (só pastas do pedido) | roda de novo |
| FILE | `wait` | leitura | - | sim | roda de novo |
| WEB | `browser_click` | efeito | condicional (host) | não | só com recibo; senão revisão |
| WEB | `browser_read` | leitura | - | sim | roda de novo |
| WEB | `browser_task` | efeito | condicional (host) | não | só com recibo; senão revisão |
| WEB | `focus_window` | leitura | - | não | roda de novo |
| WEB | `open_url` | efeito | condicional (host) | não | só com recibo; senão revisão |
| WEB | `wait` | leitura | - | sim | roda de novo |
| WEB | `wait_for_window` | leitura | - | não | roda de novo |
| WEB | `web_click` | efeito | condicional (host) | não | só com recibo; senão revisão |
| WEB | `web_goto` | efeito | condicional (host) | não | só com recibo; senão revisão |
| WEB | `web_key` | efeito | condicional (host) | não | só com recibo; senão revisão |
| WEB | `web_new_tab` | efeito | condicional (host) | não | só com recibo; senão revisão |
| WEB | `web_read` | leitura | - | não | roda de novo |
| WEB | `web_type` | efeito | condicional (host) | não | só com recibo; senão revisão |

## Lacunas conhecidas

0 ações com efeito não têm verificador independente implementado; 25 têm observador condicional do host.
Para as ações sem verificador, a conferência é a do próprio
executor ou a observação da interface (receptor, título, árvore UIA), não uma segunda leitura do
estado final feita fora do handler.

### Observadores condicionais do host

`EffectObserver`, ligado ao RunContext do Controller, observa `web_goto`, `web_new_tab`,
`web_type` (seletor único) e `close_app` (janela vinculada ausente).
`uia_type` confere valor em campo único, não sensível, com RuntimeId e processo vinculados.
São pós-condições locais; não provam envio remoto, salvamento, autoria nem efeito de cliques.
A lista de lacunas acima continua conservadora: esses caminhos exigem adaptador disponível
e qualificação nativa; não habilitam repetição automática de efeitos incertos.

### Contratos explícitos por ação

As demais ações exigem `params.postcondition`: alvo único, propriedade e valor esperado.
O host captura o estado antes do handler e exige transição no mesmo recurso depois dele.
Estado já satisfeito, alvo substituído, campo sensível ou observador indisponível não provam sucesso.
Esses contratos são condicionais. A existência do verificador não significa qualificação nativa universal.

| Ação | Adaptadores de pós-condição |
| --- | --- |
| `app_search` | dom, uia |
| `app_task` | dom, files, uia |
| `app_type` | uia |
| `blank_document` | uia |
| `browser_click` | dom, uia, url |
| `browser_task` | dom, uia, url |
| `click` | uia |
| `ext_code_task` | files |
| `hotkey` | uia |
| `open_app` | window |
| `open_in_editor` | sem vínculo independente com o arquivo |
| `open_path` | sem vínculo independente com o arquivo |
| `open_url` | uia, url |
| `type_text` | uia |
| `uia_click` | uia |
| `vision_click` | uia |
| `vision_type` | uia |
| `web_click` | dom, url |
| `web_key` | dom, url |

`dom` vincula página e elemento; `uia` vincula janela, processo e RuntimeId;
`url` confere mudança de endereço na página vinculada; `files` exige arquivos no escopo do pedido
com hashes esperados e alteração comprovada; `window` exige nova janela de processo conhecido.
`window` não comprova abertura de arquivo em `open_path` ou `open_in_editor`; esses contratos são recusados.
Nenhum critério comprova envio remoto, autoria de uma transação ou qualidade semântica de código delegado.

## Contratos dos efeitos ainda não qualificados

Esta classificação não concede permissão. O risco efetivo é calculado pelas políticas com o pedido e os parâmetros reais.
Sem pós-condição independente, não liberar aprendizado E3/E4 nem retomada automática do efeito.

| Agente / ação | Recurso e risco | Autorização | Estado anterior → posterior e evidência exigida | Reconciliação / liberação |
| --- | --- | --- | --- | --- |

A ausência de VM não bloqueia fixtures locais. Operações reais de comunicação, financeiras e em contas pessoais continuam fora deste inventário de validação.
