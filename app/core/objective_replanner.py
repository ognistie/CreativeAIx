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
        "task": {"type": "string", "minLength": 1, "maxLength": 4000}},
        "required": ["node", "task"], "additionalProperties": False}
    response = client.message(model,
        "Reformule somente a subtarefa pendente após falha de planejamento anterior ao efeito. "
        "Preserve integralmente o objetivo e o escopo. Não acrescente entregáveis, recursos ou permissões. "
        "Retorne o patch JSON exigido. O executor validará as ações contra o pedido original.",
        json.dumps({"objective": objective, "node": node, "task": task,
                    "observation": "planning_decode_failure_before_effect"}),
        max_tokens=1200, agent="MAESTRO", json_schema=schema)
    return json.loads(response)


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
