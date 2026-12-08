"""Saída estruturada: todo schema do app cabe nos limites da API antes de qualquer chamada paga.

Incidente: o agente CODE recebia 400 "Schema is too complex" ao gerar PDF/DOCX. O schema do documento tinha 11
campos opcionais dentro de cada bloco (item de array) e 17 no total: abaixo do limite público de 24, mas acima do
limite interno da gramática. O replanejador usava minLength/maxLength e um objeto livre (params), também recusados.
"""
import json
import unittest
from unittest.mock import Mock, patch

from core.ai_client import AIClient, StructuredSchemaError, schema_problems


def _schemas_sent_by_replanner():
    """Captura o schema real de cada chamada do replanejador, sem modelo."""
    from core import objective_replanner as r
    seen = []

    def message(*args, **kwargs):
        seen.append(kwargs["json_schema"])
        return json.dumps({"node": 1, "task": "x"}) if len(seen) == 1 else json.dumps(
            {"base": "b", "reason": "r"} if len(seen) == 2 else {"strategy": "stop"})

    client = Mock(message=message)
    r.propose_subtask(client, "m", "objetivo", 1, "tarefa")
    r.propose_graph_patch(client, "m", "objetivo", {"base": "b", "failed": 1, "completed": [], "plan": []}, {"CODE"})
    r.choose_strategy(client, "m", "objetivo", "obs", ["a"])
    return seen


class AppSchemasFitTheApi(unittest.TestCase):
    def test_every_schema_in_the_app_passes(self):
        from agents import artifact_planner as a
        schemas = {"projeto": a.PROJECT_SCHEMA, "planilha": a.WORKBOOK_SCHEMA, "documento": a.DOCUMENT_SCHEMA}
        schemas.update({f"replanejador {i}": s for i, s in enumerate(_schemas_sent_by_replanner(), 1)})
        self.assertEqual(len(schemas), 6)
        for name, schema in schemas.items():
            with self.subTest(name):
                self.assertEqual(schema_problems(schema), [])

    def test_document_blocks_have_no_optional_fields(self):
        from agents.artifact_planner import DOCUMENT_SCHEMA
        variants = DOCUMENT_SCHEMA["properties"]["blocks"]["items"]["anyOf"]
        kinds = [v["properties"]["type"]["enum"][0] for v in variants]
        from core.document_model import BLOCK_TYPES
        self.assertLessEqual(set(kinds), set(BLOCK_TYPES))
        self.assertEqual(len(kinds), len(set(kinds)))
        for variant in variants:
            self.assertEqual(set(variant["required"]), set(variant["properties"]))
        self.assertEqual(set(DOCUMENT_SCHEMA["required"]), set(DOCUMENT_SCHEMA["properties"]))

    def test_filled_document_with_empty_fields_normalizes(self):
        """Com tudo obrigatório o modelo manda "" / false / [] nos campos sem valor: o validador aceita e descarta."""
        from core.document_artifact import validate_document
        doc = validate_document({
            "name": "relatorio", "title": "Relatório", "subtitle": "", "author": "", "header": "", "footer": "",
            "toc": False, "references": [],
            "blocks": [{"type": "heading", "level": 1, "text": "Resumo"},
                       {"type": "paragraph", "text": "Texto."},
                       {"type": "list", "ordered": False, "items": ["a", "b"]},
                       {"type": "table", "caption": "", "header": ["A", "B"], "rows": [["1", "2"]]},
                       {"type": "chart", "title": "Vendas", "labels": ["jan"], "values": [3], "unit": ""},
                       {"type": "page_break"}]})
        self.assertNotIn("subtitle", doc)
        self.assertEqual(doc["blocks"][3]["caption"], "")
        self.assertEqual(len(doc["blocks"]), 6)


class CheckerFindsWhatTheApiRejects(unittest.TestCase):
    def obj(self, props, required=None, **extra):
        return {"type": "object", "properties": props, "required": list(props if required is None else required),
                "additionalProperties": False, **extra}

    def test_incident_shape_optional_fields_inside_array_items(self):
        block = self.obj({"type": {"type": "string"}, "text": {"type": "string"}, "level": {"type": "integer"}},
                         required=["type"])
        problems = schema_problems(self.obj({"blocks": {"type": "array", "items": block}}))
        self.assertEqual(len(problems), 1)
        self.assertIn("opcionais em item de array (level, text)", problems[0])

    def test_optional_fields_at_top_level_are_fine(self):
        self.assertEqual(schema_problems(self.obj({"a": {"type": "string"}, "b": {"type": "string"}},
                                                  required=["a"])), [])

    def test_unsupported_keywords_and_free_objects(self):
        problems = schema_problems(self.obj({"t": {"type": "string", "minLength": 1, "maxLength": 9},
                                             "n": {"type": "integer", "minimum": 0},
                                             "p": {"type": "object"},
                                             "o": {"oneOf": [{"type": "string"}]},
                                             "l": {"type": "array", "items": {"type": "string"}, "minItems": 2}}))
        joined = " | ".join(problems)
        for expected in ("'minLength'", "'maxLength'", "'minimum'", "$.p: objeto sem additionalProperties false",
                         "'oneOf'", "minItems só aceita 0 ou 1"):
            self.assertIn(expected, joined)

    def test_public_totals(self):
        many_optional = self.obj({f"c{i}": {"type": "string"} for i in range(25)}, required=[])
        self.assertIn("25 parâmetros opcionais (limite 24)", schema_problems(many_optional))
        unions = self.obj({f"u{i}": {"anyOf": [{"type": "string"}, {"type": "null"}]} for i in range(17)})
        self.assertIn("17 parâmetros com união (limite 16)", schema_problems(unions))
        self.assertEqual(schema_problems(self.obj({f"u{i}": {"type": ["string", "null"]} for i in range(16)})), [])


class RejectedSchemaNeverReachesTheApi(unittest.TestCase):
    def test_bad_schema_fails_before_any_call(self):
        client = AIClient.__new__(AIClient)
        client.on_progress = None
        client._anthropic = Mock(side_effect=AssertionError("chamada paga não deveria acontecer"))
        bad = {"type": "object", "properties": {"t": {"type": "string", "maxLength": 5}}, "required": ["t"],
               "additionalProperties": False}
        with patch("core.ai_client._gate", return_value="anthropic"), \
                patch("core.context_budget.check_request", return_value=None), \
                patch("core.panorama.activity"):
            with self.assertRaises(StructuredSchemaError) as caught:
                client.message_with_meta("claude-sonnet-5", "s", "u", agent="CODE", json_schema=bad)
        self.assertIn("'maxLength'", str(caught.exception))
        client._anthropic.assert_not_called()

    def test_planner_reports_schema_error_without_retrying(self):
        """Erro de schema é de programação: o planejador não reenvia ao modelo como se fosse JSON malformado."""
        from agents import artifact_planner as a
        agent = Mock(effort="high", model="m")
        agent.name = "code"
        agent._extract_task_text.return_value = "crie um app de notas"
        agent._client.message.side_effect = StructuredSchemaError("schema")
        agent._client.metrics = {}
        with patch("agents.code_skills.analyze", return_value={}), patch.object(a, "brain_guide", return_value=""):
            out = a.plan_artifact(agent, {"task": "crie um app de notas"})
        self.assertEqual(agent._client.message.call_count, 1)
        self.assertEqual(out["steps"], [])
        self.assertIn("StructuredSchemaError", out["error"])


class PreciseDiagnosisAndPerModelTools(unittest.TestCase):
    def test_api_error_reason_keeps_the_api_message(self):
        from core.ai_client import api_error_reason

        class BadRequestError(Exception):
            status_code = 400
            body = {"type": "error", "error": {"type": "invalid_request_error", "message": "Schema is too complex."}}
        self.assertEqual(api_error_reason(BadRequestError("x")), "BadRequestError (400): Schema is too complex.")
        self.assertEqual(api_error_reason(TimeoutError()), "TimeoutError")

    def test_effort_is_adapted_to_the_model(self):
        from core.ai_client import effort_for
        self.assertEqual(effort_for("claude-sonnet-5-5", "medium"), "medium")
        self.assertEqual(effort_for("claude-opus-5-5", " HIGH "), "high")
        self.assertEqual(effort_for("claude-opus-4-6", "xhigh"), "high")
        self.assertEqual(effort_for("claude-opus-4-8", "xhigh"), "xhigh")
        with self.assertLogs("ai_client", "WARNING"):
            self.assertIsNone(effort_for("claude-sonnet-5", "altissimo"))
        with self.assertLogs("ai_client", "WARNING"):
            self.assertIsNone(effort_for("claude-haiku-4-5", "low"))
        self.assertIsNone(effort_for("claude-sonnet-5", None))

    def test_web_search_version_follows_the_model(self):
        from agents.chat_agent import web_search_tool
        self.assertEqual(web_search_tool("claude-sonnet-5-5")["type"], "web_search_20260209")
        self.assertEqual(web_search_tool("claude-opus-5-5")["type"], "web_search_20260209")
        self.assertEqual(web_search_tool("claude-haiku-5-5")["type"], "web_search_20250305")
        self.assertEqual(web_search_tool("anthropic:claude-haiku-4-5")["type"], "web_search_20250305")


if __name__ == "__main__":
    unittest.main()
