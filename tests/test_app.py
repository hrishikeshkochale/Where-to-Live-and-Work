"""The Ask Claude tab, run headless with Streamlit's AppTest and a stubbed answer."""

from pathlib import Path

import pytest

st = pytest.importorskip("streamlit")
pytest.importorskip("plotly")
from streamlit.testing.v1 import AppTest  # noqa: E402

from wheretolive import assistant  # noqa: E402

APP = str(Path(__file__).parents[1] / "src" / "wheretolive" / "app.py")


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake_ask(question, api_key, history=None, model=None, client=None):
        seen.append({"question": question, "key": api_key, "model": model})
        return assistant.Answer(f"Answer to: {question}", [("metro_profile", {"metro": "Austin"})],
                                list(history or []) + [{"role": "user", "content": question}])

    monkeypatch.setattr(assistant, "ask", fake_ask)
    st.cache_resource.clear()
    return seen


def start(secrets=None):
    at = AppTest.from_file(APP, default_timeout=90)
    for k, v in (secrets or {}).items():
        at.secrets[k] = v
    at.run()
    assert not at.exception
    return at


def texts(at):
    return [m.markdown[0].value for m in at.chat_message]


def test_without_a_host_key_visitors_paste_their_own(calls):
    at = start()
    assert at.chat_input[0].disabled
    [box] = [t for t in at.text_input if t.label == "Your Anthropic API key"]
    box.input("sk-visitor").run()
    at.chat_input[0].set_value("Is Austin cheaper than Chicago?").run()
    assert calls == [{"question": "Is Austin cheaper than Chicago?", "key": "sk-visitor",
                      "model": assistant.DEFAULT_MODEL}]


def test_host_key_answers_with_a_limit_per_visit(calls):
    at = start({"ANTHROPIC_API_KEY": "sk-host", "ASSISTANT_QUESTIONS_PER_VISIT": 2})
    assert not at.chat_input[0].disabled
    for q in ("one", "two", "three"):
        at.chat_input[0].set_value(q).run()
    assert [c["question"] for c in calls] == ["one", "two"]
    assert {c["key"] for c in calls} == {"sk-host"} and {c["model"] for c in calls} == {assistant.HOSTED_MODEL}
    assert "2 free questions for this visit" in texts(at)[-1]


def test_host_key_daily_limit_is_shared_across_visits(calls):
    secrets = {"ANTHROPIC_API_KEY": "sk-host", "ASSISTANT_QUESTIONS_PER_DAY": 1}
    first = start(secrets)
    first.chat_input[0].set_value("one").run()
    second = start(secrets)
    second.chat_input[0].set_value("two").run()
    assert [c["question"] for c in calls] == ["one"]
    assert "run out" in texts(second)[-1]


def test_own_key_skips_the_host_limits(calls):
    at = start({"ANTHROPIC_API_KEY": "sk-host", "ASSISTANT_QUESTIONS_PER_VISIT": 1})
    at.chat_input[0].set_value("one").run()
    [box] = [t for t in at.text_input if t.label == "Your Anthropic API key"]
    box.input("sk-visitor").run()
    at.chat_input[0].set_value("two").run()
    assert [(c["question"], c["key"]) for c in calls] == [("one", "sk-host"), ("two", "sk-visitor")]


def test_failed_answers_explain_what_to_do(monkeypatch):
    class Unauthorized(Exception):
        status_code = 401

    def failing_ask(question, api_key, history=None, model=None, client=None):
        raise Unauthorized("401 invalid x-api-key (request_id: req_123)")

    monkeypatch.setattr(assistant, "ask", failing_ask)
    st.cache_resource.clear()
    at = start({"ANTHROPIC_API_KEY": "sk-host"})
    at.chat_input[0].set_value("hello").run()
    reply = texts(at)[-1]
    assert "was not accepted" in reply and "Add your own key above" in reply
    assert "req_123" not in reply


def test_content_starts_below_streamlits_top_bar():
    from wheretolive import design

    assert float(design.TOP_CLEARANCE.removesuffix("rem")) >= design.HEADER_HEIGHT_REM + 1
    assert design.CSS.count(f"padding-top: {design.TOP_CLEARANCE}") == 2  # desktop and phone


def test_job_hunt_tab_plans_an_ask(calls):
    at = start()
    assert "Plan your ask" in [h.value for h in at.subheader]
    assert any("ask for" in m.value for m in at.markdown)
