import pytest

from optimizer.llm_json import LLMResponseError, extract_json, generate_json, schema_errors
from tests.conftest import FakeChatClient

SCHEMA = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer"}}}


@pytest.mark.parametrize("text,expected", [
    ('{"a": 1}', {"a": 1}),
    ('```json\n{"a": 2}\n```', {"a": 2}),
    ('Sure! Here it is:\n{"a": 3}\nHope this helps.', {"a": 3}),
    ('[{"a": 1}, {"a": "}"}]', [{"a": 1}, {"a": "}"}]),
    ('noise {"a": {"b": "x]y"}} trailing', {"a": {"b": "x]y"}}),
])
def test_extract_json_variants(text, expected):
    assert extract_json(text) == expected


@pytest.mark.parametrize("text", ["", "   ", "no json here", '{"a": 1,}', "{'a': 1}"])
def test_extract_json_rejects_invalid(text):
    with pytest.raises(ValueError):
        extract_json(text)


def test_schema_errors_reports_path():
    errors = schema_errors({"a": "x"}, SCHEMA)
    assert errors and errors[0].startswith("a:")


def test_generate_json_retries_with_stricter_prompt(tmp_path):
    client = FakeChatClient(["I think the answer is a=1", {"a": "one"}, {"a": 1}])
    result = generate_json(client, [{"role": "user", "content": "go"}], schema=SCHEMA, stage="t",
                           max_attempts=3, log_dir=tmp_path)
    assert result.data == {"a": 1}
    assert result.attempts == 3
    retry_prompt = client.calls[1][-1]["content"]
    assert "REJECTED" in retry_prompt and "ONLY one raw JSON object" in retry_prompt
    assert "not valid JSON" in retry_prompt
    # second retry carries the schema error
    assert "is not of type 'integer'" in client.calls[2][-1]["content"]
    # raw responses are logged for debugging
    logged = list(tmp_path.glob("llm_t_*.txt"))
    assert logged and "attempt 3" in logged[0].read_text(encoding="utf-8")


def test_generate_json_fails_clearly_after_max_attempts():
    client = FakeChatClient(["nope", "still nope"])
    with pytest.raises(LLMResponseError) as exc:
        generate_json(client, [{"role": "user", "content": "go"}], schema=SCHEMA, stage="profile",
                      max_attempts=2)
    assert "[profile]" in str(exc.value) and "not valid JSON" in str(exc.value)


def test_semantic_validator_triggers_retry():
    client = FakeChatClient([{"a": -1}, {"a": 5}])
    result = generate_json(client, [{"role": "user", "content": "go"}], schema=SCHEMA, stage="t",
                           semantic_validator=lambda d: [] if d["a"] > 0 else ["a must be positive"])
    assert result.data == {"a": 5} and result.attempts == 2
    assert "a must be positive" in client.calls[1][-1]["content"]
