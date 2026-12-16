import json
from types import SimpleNamespace

import pytest

from wheretolive import assistant, compare
from wheretolive import dataset as data


def block(**kw):
    return SimpleNamespace(**kw)


class FakeClient:
    """Replays scripted responses and records every request."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.messages = self

    def create(self, **kw):
        self.requests.append({**kw, "messages": list(kw["messages"])})
        return self.responses.pop(0) if self.responses else self.last
    last = None


def test_tools_match_handlers():
    assert {t["name"] for t in assistant.TOOLS} == set(assistant.HANDLERS)
    for t in assistant.TOOLS:
        assert t["input_schema"]["type"] == "object"
        assert set(t["input_schema"]["required"]) <= set(t["input_schema"]["properties"])


def test_ask_runs_tools_and_returns_the_answer():
    call = block(type="tool_use", id="t1", name="compare_metros",
                 input={"salary": 134000, "from_metro": "Chicago", "to_metro": "Austin"})
    client = FakeClient([
        block(stop_reason="tool_use", content=[block(type="text", text="Let me check."), call]),
        block(stop_reason="end_turn", content=[block(type="text", text="You need about $113,103 in Austin.")]),
    ])
    ans = assistant.ask("What salary in Austin matches $134,000 in Chicago?", client=client)
    assert ans.text == "You need about $113,103 in Austin."
    assert ans.tool_calls == [("compare_metros", call.input)]
    second = client.requests[1]
    assert second["model"] == assistant.DEFAULT_MODEL and second["tools"] == assistant.TOOLS
    result = second["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "t1"
    payload = json.loads(result["content"])
    expected = compare.equivalent_salary(134000, data.find_metro("Chicago"), data.find_metro("Austin"))
    assert payload["move"]["gross_salary"] == round(expected.destination.salary)
    assert payload["move"]["metro"].startswith("Austin")
    assert [m["role"] for m in ans.messages] == ["user", "assistant", "user", "assistant"]


def test_ask_keeps_history_and_stops_runaway_tool_loops():
    looping = block(stop_reason="tool_use",
                    content=[block(type="tool_use", id="x", name="find_occupations", input={"query": "nurse"})])
    client = FakeClient([])
    client.last = looping
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello."}]
    ans = assistant.ask("Tell me about nurses", client=client, history=history)
    assert len(client.requests) == assistant.MAX_TOOL_ROUNDS
    assert client.requests[0]["messages"][:2] == history
    assert "stopped" in ans.text


@pytest.mark.parametrize("name,args,key", [
    ("rank_metros", {"occupation": "registered nurses", "by": "score", "min_jobs": 1000, "top": 3}, "rows"),
    ("remote_salary", {"salary": 187000, "from_metro": "San Francisco", "min_metro_jobs": 250000}, "rows"),
    ("metro_profile", {"metro": "Raleigh", "occupation": "data scientists"}, "pay_outlook"),
    ("find_occupations", {"query": "nurse"}, "rows"),
    ("job_market", {"occupation": "nurses", "level": "entry", "from_metro": "NYC", "salary": 90000}, "rows"),
])
def test_each_tool_returns_json(name, args, key):
    out = json.loads(assistant.run_tool(name, args))
    assert key in out


def test_tool_errors_go_back_to_the_model():
    out = json.loads(assistant.run_tool("metro_profile", {"metro": "Atlantis"}))
    assert out == {"error": "no metro matches 'Atlantis'"}
    out = json.loads(assistant.run_tool("rank_metros", {"occupation": "nurses", "colour": "blue"}))
    assert "error" in out
    rows = json.loads(assistant.run_tool("rank_metros", {"occupation": "nurse", "top": 500}))["rows"]
    assert len(rows) == 25


def test_requests_through_the_real_sdk():
    anthropic = pytest.importorskip("anthropic")
    try:  # newer SDKs ship their own fork of httpx
        import httpx2 as httpx
    except ImportError:
        httpx = pytest.importorskip("httpx")
    sent = []
    replies = [
        {"content": [{"type": "tool_use", "id": "toolu_1", "name": "metro_profile", "input": {"metro": "Austin"}}],
         "stop_reason": "tool_use"},
        {"content": [{"type": "text", "text": "Typical rent in Austin is about $1,500."}], "stop_reason": "end_turn"},
    ]

    def handler(request):
        sent.append(json.loads(request.content))
        r = replies.pop(0)
        return httpx.Response(200, json={"id": f"msg_{len(sent)}", "type": "message", "role": "assistant",
                                         "model": assistant.DEFAULT_MODEL, "stop_sequence": None,
                                         "usage": {"input_tokens": 1, "output_tokens": 1}, **r})

    client = anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    ans = assistant.ask("What is rent like in Austin?", client=client)
    assert ans.text.startswith("Typical rent in Austin")
    assert sent[0]["system"] == [{"type": "text", "text": assistant.SYSTEM, "cache_control": {"type": "ephemeral"}}]
    assert sent[0]["tools"][0]["name"] == "compare_metros"
    assistant_turn, tool_turn = sent[1]["messages"][1], sent[1]["messages"][2]
    assert assistant_turn["content"][0]["type"] == "tool_use"
    assert tool_turn["content"][0]["tool_use_id"] == "toolu_1"
    assert json.loads(tool_turn["content"][0]["content"])["metro"].startswith("Austin")


def test_local_tax_is_reported_as_included():
    out = json.loads(assistant.run_tool("compare_metros", {"salary": 134000, "from_metro": "Chicago",
                                                           "to_metro": "New York"}))
    assert out["today"]["local_tax_note"] == "included: no city or county income tax applies in this metro"
    assert out["move"]["local_tax_note"].startswith("included: New York City income tax of $")
    profile = json.loads(assistant.run_tool("metro_profile", {"metro": "Austin"}))
    assert profile["taxes_on_salary"]["local_tax_note"].startswith("included: no city or county")
    assert "never that it was left out" in assistant.SYSTEM
