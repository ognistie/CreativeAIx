"""O modelo escolhe uma opção enumerada. A execução nunca recebe parâmetros do modelo.

Vale para qualquer provedor (Anthropic, DeepSeek, Ollama...): falha de transporte vira RuntimeError e uma resposta
fora do formato é recusada inteira pelo RunContext (nunca uma estratégia inventada ou parâmetro do modelo).
"""
import json

from anthropic import APIError

from core.model_provider import ProviderError


def choose_read_strategy(client, model, observation, choices):
    return choose_strategy(client, model, "verificar trecho literal no documento original", observation, choices)


def propose_subtask(client, model, objective, node, task):
    schema = {"type": "object", "properties": {
        "node": {"type": "integer", "enum": [node]},
        "task": {"type": "string"}},
        "required": ["node", "task"], "additionalProperties": False}
    response = client.message(model,
        "Reformule somente a subtarefa pendente após falha de planejamento anterior ao efeito. "
        "Preserve integralmente o objetivo e o escopo. Não acrescente entregáveis, recursos ou permissões. "
        "Retorne o patch JSON exigido. O executor validará as ações contra o pedido original.",
        json.dumps({"objective": objective, "node": node, "task": task,
                    "observation": "planning_decode_failure_before_effect"}),
        max_tokens=1200, agent="MAESTRO", json_schema=schema)
    return json.loads(response)  # tamanho da tarefa conferido no Controller (_recover_plan)


# Sem minLength/maxLength nem objeto livre (params): a API recusa os dois na saída estruturada. Tamanho da tarefa
# é conferido em core/graph_patch.py; params de nó novo ficam vazios; requires vem [] quando não há dependência.
_NODE = {"type": "object", "additionalProperties": False, "required": ["agent", "task", "requires"], "properties": {
    "agent": {"type": "string"}, "task": {"type": "string"},
    "requires": {"type": "array", "items": {"type": "integer"}}}}


def propose_graph_patch(client, model, objective, state, agents):
    """Proposta de GraphPatch (C1) depois de uma falha observada. Só proposta: core/graph_patch.apply_patch decide."""
    schema = {"type": "object", "additionalProperties": False, "required": ["base", "reason"], "properties": {
        "base": {"type": "string", "enum": [state["base"]]}, "reason": {"type": "string"},
        "evidence": {"type": "string"}, "add": {"type": "array", "items": _NODE},
        "replace": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                               "required": ["node", "with"],
                                               "properties": {"node": {"type": "integer"}, "with": _NODE}}},
        "remove": {"type": "array", "items": {"type": "integer"}}}}
    try:
        response = client.message(model,
            "Uma subtarefa falhou. Proponha a MENOR mudança no grafo de subtarefas pendentes que ainda atenda o "
            "objetivo original: adicionar nós ao fim, substituir, remover ou reconectar nós pendentes. Nunca altere "
            "nós concluídos, nunca amplie o escopo, nunca use agente fora da lista, dependências só para nós de id "
            "menor. Se não houver alternativa segura, devolva apenas base e reason com add vazio.",
            json.dumps({"objective": objective, "agents": sorted(agents), "failed_node": state["failed"],
                        "failure": state.get("failure", ""), "completed": state["completed"],
                        "plan": [{k: v for k, v in node.items() if k in ("agent", "task", "depends_on", "requires",
                                                                          "removed")} for node in state["plan"]]},
                       ensure_ascii=False),
            max_tokens=2000, agent="MAESTRO", json_schema=schema)
    except (APIError, ProviderError) as error:
        raise RuntimeError("Transporte do replanejador indisponível.") from error
    proposal = json.loads(response)
    if not (proposal.get("add") or proposal.get("replace") or proposal.get("remove")):
        return None                                  # o modelo declarou que não há alternativa segura
    return proposal


def choose_strategy(client, model, objective, observation, choices):
    schema = {"type": "object", "properties": {
        "strategy": {"type": "string", "enum": [*choices, "stop"]}},
        "required": ["strategy"], "additionalProperties": False}
    try:
        response = client.message(
            model, "Escolha uma estratégia de execução já autorizada a partir das evidências. "
            "Se a evidência for insuficiente, escolha stop.",
            json.dumps({"objective": objective,
                        "observation": observation, "choices": choices}),
            max_tokens=120, agent="MAESTRO", json_schema=schema)
    except (APIError, ProviderError) as error:
        raise RuntimeError("Transporte do replanejador indisponível.") from error
    # Validação da forma fica no RunContext: chave extra ou opção fora da lista recusa a resposta inteira
    return json.loads(response)
