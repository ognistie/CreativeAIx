"""Inventário de agentes gerado a partir do CÓDIGO (não de prompt): ferramentas autorizadas por agente,
classe de efeito, verificador independente, comportamento offline e retomada.

Fontes: core/action_policy.TOOLS e authorize, core/conventional_resume.READ_ONLY,
core/verification.independent_check (ações com verificador), core/action_risk.step_risk.

    python app/scripts/agent_inventory.py            # reescreve docs/architecture/agent-inventory.md
    python app/scripts/agent_inventory.py --check    # falha se o documento estiver desatualizado
"""
from __future__ import annotations

import inspect
from pathlib import Path
import re
import sys
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
DOC = APP.parent / "docs" / "architecture" / "agent-inventory.md"

MODULES = {"CODE": "agents/code_agent.py", "DATA": "agents/data_agent.py", "FILE": "agents/file_agent.py",
           "WEB": "agents/web_agent.py", "DESKTOP": "agents/desktop_agent.py", "EXTCODE": "agents/extcode_agent.py"}
WITHOUT_TOOLS = {
    "MAESTRO": ("agents/maestro.py", "Planeja: escolhe agentes e monta o DAG; não executa ação nenhuma."),
    "CHAT": ("agents/chat_agent.py", "Conversa e respostas; pode entregar o pedido ao Maestro, nunca executa."),
    "MEMORY": ("agents/memory_agent.py", "Lê e grava o segundo cérebro (notas), sob as regras de memória."),
    "VISION": ("core/vision.py", "Descreve/localiza na tela; os cliques passam pelo DESKTOP e suas políticas."),
}


def verified_actions() -> set[str]:
    from core import verification
    source = inspect.getsource(verification.independent_check)
    found = set(re.findall(r"action == ['\"](\w+)['\"]", source))
    for group in re.findall(r"action in \(([^)]*)\)", source):
        found |= set(re.findall(r"['\"](\w+)['\"]", group))
    return found


def offline_allowed(agent: str, action: str) -> str:
    """Pergunta à política real com privacy.offline ligado (parâmetros neutros)."""
    if agent == "FILE":
        return "sim (só pastas do pedido)" if action != "wait" else "sim"
    from core import action_policy
    with mock.patch("core.egress.offline", return_value=True):
        reason = action_policy.authorize(agent, "tarefa", action, {"format": "pdf"})
    return "não" if reason and "offline" in reason.lower() else "sim"


def rows() -> list[dict]:
    from core.action_policy import TOOLS
    from core.conventional_resume import READ_ONLY
    checked = verified_actions()
    from core.effect_observation import EffectObserver
    out = []
    for agent in sorted(TOOLS):
        for action in sorted(TOOLS[agent]):
            out.append({"agent": agent, "action": action,
                        "efeito": "leitura" if action in READ_ONLY else "efeito",
                        "verificador": "sim" if action in checked else "condicional (host)" if action in EffectObserver.ACTIONS else "-",
                        "offline": offline_allowed(agent, action),
                        "retomada": "roda de novo" if action in READ_ONLY else "só com recibo; senão revisão"})
    return out


def render() -> str:
    from core.action_policy import TOOLS
    data = rows()
    lines = ["# Inventário de agentes", "",
             "Gerado por `app/scripts/agent_inventory.py` a partir do código; não edite à mão.",
             "Fonte de verdade: `core/action_policy.TOOLS` (o que cada agente PODE pedir), `authorize` (offline),",
             "`conventional_resume.READ_ONLY` (classe de efeito) e `verification.independent_check` (verificador).", "",
             "## Agentes com ferramentas", "", "| Agente | Módulo | Ferramentas | Com efeito | Com verificador independente |",
             "| --- | --- | ---: | ---: | ---: |"]
    for agent in sorted(TOOLS):
        mine = [r for r in data if r["agent"] == agent]
        effects = [r for r in mine if r["efeito"] == "efeito"]
        lines.append(f"| {agent} | `{MODULES.get(agent, '?')}` | {len(mine)} | {len(effects)} | "
                     f"{sum(r['verificador'] == 'sim' for r in effects)} |")
    lines += ["", "## Agentes sem ferramentas próprias", "", "| Agente | Módulo | Papel |", "| --- | --- | --- |"]
    lines += [f"| {name} | `{mod}` | {role} |" for name, (mod, role) in sorted(WITHOUT_TOOLS.items())]
    lines += ["", "## Ferramentas", "", "| Agente | Ação | Classe | Verificador | Offline | Retomada |",
              "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {r['agent']} | `{r['action']}` | {r['efeito']} | {r['verificador']} | {r['offline']} | "
              f"{r['retomada']} |" for r in data]
    gaps = [r for r in data if r["efeito"] == "efeito" and r["verificador"] == "-"]
    conditional = [r for r in data if r['efeito'] == 'efeito' and r['verificador'] == 'condicional (host)']
    lines += ["", "## Lacunas conhecidas", "",
              f"{len(gaps)} ações com efeito não têm verificador independente implementado; {len(conditional)} têm observador condicional do host.",
              "Para as ações sem verificador, a conferência é a do próprio",
              "executor ou a observação da interface (receptor, título, árvore UIA), não uma segunda leitura do",
              "estado final feita fora do handler.", ""]
    lines += ['### Observadores condicionais do host', '',
              '`EffectObserver`, ligado ao RunContext do Controller, observa `web_goto`, `web_new_tab`,',
              '`web_type` (seletor único) e `close_app` (janela vinculada ausente).',
              '`uia_type` confere valor em campo único, não sensível, com RuntimeId e processo vinculados.',
              'São pós-condições locais; não provam envio remoto, salvamento, autoria nem efeito de cliques.',
              'A lista de lacunas acima continua conservadora: esses caminhos exigem adaptador disponível',
              'e qualificação nativa; não habilitam repetição automática de efeitos incertos.', '']
    from core.effect_contracts import ACTION_CONTRACTS
    lines += ['### Contratos explícitos por ação', '',
              'As demais ações exigem `params.postcondition`: alvo único, propriedade e valor esperado.',
              'O host captura o estado antes do handler e exige transição no mesmo recurso depois dele.',
              'Estado já satisfeito, alvo substituído, campo sensível ou observador indisponível não provam sucesso.',
              'Esses contratos são condicionais. A existência do verificador não significa qualificação nativa universal.', '',
              '| Ação | Adaptadores de pós-condição |', '| --- | --- |']
    lines += [f"| `{action}` | {', '.join(sorted(kinds)) or 'sem vínculo independente com o arquivo'} |" for action, kinds in sorted(ACTION_CONTRACTS.items())]
    lines += ['', '`dom` vincula página e elemento; `uia` vincula janela, processo e RuntimeId;',
              '`url` confere mudança de endereço na página vinculada; `files` exige arquivos no escopo do pedido',
              'com hashes esperados e alteração comprovada; `window` exige nova janela de processo conhecido.',
              '`window` não comprova abertura de arquivo em `open_path` ou `open_in_editor`; esses contratos são recusados.',
              'Nenhum critério comprova envio remoto, autoria de uma transação ou qualidade semântica de código delegado.', '']
    lines += ['## Contratos dos efeitos ainda não qualificados', '',
              'Esta classificação não concede permissão. O risco efetivo é calculado pelas políticas com o pedido e os parâmetros reais.',
              'Sem pós-condição independente, não liberar aprendizado E3/E4 nem retomada automática do efeito.', '',
              '| Agente / ação | Recurso e risco | Autorização | Estado anterior → posterior e evidência exigida | Reconciliação / liberação |',
              '| --- | --- | --- | --- | --- |']
    for row in gaps:
        agent, action = row['agent'], row['action']
        if agent == 'EXTCODE':
            resource = 'workspace, processo e diff; execução delegada'
            proof = 'hashes iniciais → diff e testes funcionais independentes, recibo de custo e término'
        elif agent == 'FILE':
            resource = 'caminho local e identidade; alteração de estado'
            proof = 'identidade anterior → arquivo/pasta/aplicativo observado no recurso correto'
        else:
            resource = 'processo, janela, aba, conta, documento e elemento; risco depende do efeito real'
            proof = 'alvo e conteúdo vinculados → pós-condição estruturada e recibo correlacionado à intenção'
        lines.append(f"| {agent} / `{action}` | {resource} | pedido, escopo e política; confirmação quando sensível | "
                     f"{proof} | observador confiável específico; sem prova mantém revisão, sem repetição automática |")
    lines += ['', 'A ausência de VM não bloqueia fixtures locais. Operações reais de comunicação, financeiras e em contas pessoais continuam fora deste inventário de validação.', '']
    return "\n".join(lines)


def main():
    text = render()
    if "--check" in sys.argv:
        current = DOC.read_text(encoding="utf-8") if DOC.exists() else ""
        if current.replace("\r\n", "\n") != text:
            print("agent-inventory.md desatualizado: rode python app/scripts/agent_inventory.py")
            sys.exit(1)
        print("agent-inventory.md em dia")
        return
    DOC.write_text(text, encoding="utf-8", newline="\n")
    print("gravado", DOC)


if __name__ == "__main__":
    main()
