"""Agents check their own answer with a submit tool (D40). These tests run the real Agents SDK loop with a stand-in
model, so the tool, the stop rule and the fallback are exercised as with DeepSeek, but without network."""
import asyncio
import dataclasses
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from agents import Model, ModelResponse
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

from aise.agents import selfcheck
from aise.agents.coder import CodeResult, SourceFile
from aise.agents.deployer import DeployFile, DeployResult
from aise.agents.design import DesignResult
from aise.agents.maintenance import ArtefactChange, ImpactAnalysis
from aise.agents.requirements import RequirementItem, RequirementsResult
from aise.agents.selfcheck import SelfCheck
from aise.agents.tester import FailureAnalysis, TestFile, TestSuite
from aise.config import Settings, get_settings
from aise.orchestrator import Orchestrator, Phase
from test_orchestrator import CLASSES, CODE, SEQUENCE, TEST, design_result

REQS = "# Requirements\n\n- **REQ-1** (functional, must): The system shall add items.\n"
BAD_DESIGN = design_result(sequence=SEQUENCE.replace("add(title)", "insert(title)"))   # a call the class lacks
GOOD_DESIGN = design_result()


class FakeModel(Model):
    """Stands in for the LLM inside the real SDK loop. Hands out scripted responses in order: ("submit", answer)
    calls the agent's only tool with the answer, ("text", answer) answers in plain text, ("error", e) fails."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, handoffs,
                           tracing, *, previous_response_id=None, conversation_id=None, prompt=None):
        self.calls.append(SimpleNamespace(instructions=system_instructions, input=str(input),
                                          tools=[t.name for t in tools], tool_choice=model_settings.tool_choice,
                                          output_schema=output_schema))
        if not self.responses:
            raise AssertionError("unexpected extra model call")
        kind, answer = self.responses.pop(0)
        n = len(self.calls)
        if kind == "error":
            raise answer
        payload = answer if isinstance(answer, str) else answer.model_dump_json()
        if kind == "submit":
            item = ResponseFunctionToolCall(type="function_call", call_id=f"call_{n}", name=tools[0].name,
                                            arguments=payload, id=f"fc_{n}", status="completed")
        else:
            item = ResponseOutputMessage(id=f"msg_{n}", type="message", role="assistant", status="completed",
                                         content=[ResponseOutputText(type="output_text", text=payload, annotations=[])])
        return ModelResponse(output=[item], usage=Usage(requests=1, input_tokens=100, output_tokens=10),
                             response_id=None)

    async def stream_response(self, *args, **kwargs):
        raise NotImplementedError
        yield  # pragma: no cover


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    return Settings(api_key="test-key", base_url="http://localhost", model="m", mock=False, autocommit=False,
                    showcases_dir=tmp_path, cache_dir=tmp_path / ".cache", self_check=True)


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()

    @asynccontextmanager
    async def session():
        yield fake

    monkeypatch.setattr("aise.orchestrator.model_session", session)
    return fake


def in_design(settings, name="todo") -> Orchestrator:
    o = Orchestrator(name, settings)
    o.update_requirements(REQS)
    o.approve()
    assert o.state.phase == Phase.DESIGN
    return o


def test_the_design_agent_fixes_its_own_design_before_anything_is_written(settings, model):
    model.responses = [("submit", BAD_DESIGN), ("submit", GOOD_DESIGN)]
    o = in_design(settings)
    reply = o.send("go")

    first, second = model.calls
    assert first.tools == ["submit_design"] and first.tool_choice == "required" and first.output_schema is None
    assert "submit_design" in first.instructions
    assert "insert" in second.input                         # the check's answer went back to the agent
    assert "insert" not in o.ws.read("design/seq_add.mmd")    # only the accepted design is on disk
    assert "Design check passed." in reply and "the agent fixed them" in reply
    [call] = [json.loads(line) for line in o.ws.read("llm_calls.jsonl").splitlines()]
    assert (call["agent"], call["submissions"], call["requests"]) == ("DesignAgent", 2, 2)
    assert (o.stats()["self-checks"], o.stats()["self-checks with a second answer"]) == (1, 1)

    # mock mode replays the self-check without the model
    replay = in_design(dataclasses.replace(settings, mock=True), "again")
    assert "the agent fixed them" in replay.send("go") and len(model.calls) == 2


def test_two_rejected_answers_end_the_loop_and_the_developer_sees_what_remains(settings, model):
    model.responses = [("submit", BAD_DESIGN), ("submit", BAD_DESIGN)]
    o = in_design(settings)
    reply = o.send("go")
    assert len(model.calls) == 2                             # no third answer, no extra correction call
    assert "Design check: 1 problem(s) remain" in reply and "remain after 2 answer(s)" in reply
    assert o.state.design_problems


def test_a_question_is_accepted_at_once_and_changes_nothing(settings, model):
    o = in_design(settings)
    model.responses = [("submit", GOOD_DESIGN)]
    o.send("go")
    before = o.ws.read("design/classes.mmd")
    answer = DesignResult(action="answer", diagrams=[], elements=[], changes=[], removed=[], rationale="",
                          message="Because one class is enough.")
    model.responses = [("submit", answer)]
    reply = o.send("why only one class?")
    assert "Because one class is enough." in reply and "_Design unchanged._" in reply
    assert o.ws.read("design/classes.mmd") == before and len(model.calls) == 2


@pytest.mark.parametrize("first", [("text", "Sure, here is the design: classes TodoList ..."),
                                   ("error", RuntimeError("tool_choice 'required' is not supported"))])
def test_without_a_usable_submission_the_agent_answers_without_tools(settings, model, first):
    model.responses = [first, ("text", GOOD_DESIGN)]
    o = in_design(settings)
    reply = o.send("go")
    plain = model.calls[1]
    assert plain.tools == [] and plain.output_schema is not None    # the answer as before D40
    assert "Design check passed." in reply and "Self-check" not in reply
    assert "TodoList" in o.ws.read("design/classes.mmd")


def test_an_answer_as_json_text_is_checked_like_a_submission(settings, model):
    model.responses = [("text", GOOD_DESIGN)]
    o = in_design(settings)
    reply = o.send("go")
    assert len(model.calls) == 1 and "the agent's first answer passed" in reply


BUGGY = CODE.replace("return len(self.items)", "return len(self.items) + 1")
RIGHT = FailureAnalysis(cause="count adds 1 to the number of items", culprit="code",
                        message="count() returns the number of items.",
                        fix=[SourceFile(path="src/app/todo.py", content=CODE, implements=["REQ-1"])])


def with_failing_test(settings) -> Orchestrator:
    o = Orchestrator("todo", settings)
    o.ws.write("src/app/__init__.py", "")
    o.ws.write("src/app/todo.py", BUGGY)
    o.ws.write("tests/test_todo.py", TEST)
    o.run_tests()
    assert not o.state.test_report.ok
    return o


def test_the_test_analyst_runs_the_tests_with_its_fix_before_proposing_it(settings, model):
    o = with_failing_test(settings)
    buggy = BUGGY
    still_wrong = FailureAnalysis(cause="count is off", culprit="code", message="Count without the offset.",
                                  fix=[SourceFile(path="src/app/todo.py", implements=["REQ-1"],
                                                  content=buggy.replace("+ 1", "+ 2"))])
    model.responses = [("submit", still_wrong), ("submit", RIGHT)]
    reply = o.analyse_failures()

    assert model.calls[0].tools == ["submit_analysis"]
    assert "still fail" in model.calls[1].input and "test_req_1_add_item" in model.calls[1].input
    assert "runs the tests with the proposed fix" in reply and "the agent fixed them" in reply
    assert o.ws.read("src/app/todo.py") == buggy               # proposed only: the developer applies it
    assert o.state.pending_fix[0]["content"] == CODE
    assert "1 passed" in o.apply_fix()


def test_a_report_with_test_files_outside_the_project_does_not_stop_the_analysis(settings, model):
    """The state of the first real run with D40: its report came from before D41 and named /cache/... files."""
    o = with_failing_test(settings)
    for case in o.state.test_report.cases:
        case.file = "/cache/d40-showcases/todo/" + case.file
    model.responses = [("submit", RIGHT)]
    assert "**Cause (code):**" in o.analyse_failures() and o.state.pending_fix


# ---------------------------------------------------------------- the checks behind the tools, without a model
@pytest.fixture
def plain(settings):
    return Orchestrator("todo", dataclasses.replace(settings, self_check=False))


def test_code_tests_and_deployment_are_checked_in_a_copy_of_the_project(plain):
    plain.ws.write("design/classes.mmd", CLASSES)
    code = CodeResult(files=[SourceFile(path="app/todo.py", content="class TodoList:\n    def add(self, t):\n        pass\n",
                                        implements=["REQ-1"])], run_command="", message="m")
    problems = plain._code_proposal_problems(code, follow_design=True)
    assert any("no `# Implements:`" in p for p in problems) and any("count" in p for p in problems)

    deploy = DeployResult(files=[DeployFile(path="Dockerfile", content="FROM python:3.12\nCOPY nothing.txt /x\n")],
                          how_to_run="", message="m")
    problems = plain._deploy_proposal_problems(deploy)
    assert any("COPY source 'nothing.txt'" in p for p in problems) and any("CMD" in p for p in problems)

    suite = TestSuite(files=[TestFile(path="test_misc.py", content="def test_something():\n    assert True\n",
                                      verifies=[])], message="m")
    assert any("test_something" in p and "test_req_<n>" in p for p in plain._test_proposal_problems(suite))
    broken = TestSuite(files=[TestFile(path="tests/test_x.py", content="def test_req_1_x(:\n", verifies=[])],
                       message="m")
    assert any("test_x.py" in p for p in plain._test_proposal_problems(broken))

    assert plain.ws.files("src") == [] and plain.ws.files("deploy") == [] and plain.ws.files("tests") == []


def test_requirements_and_impact_analysis_checks_catch_what_real_runs_returned(plain):
    one = RequirementsResult(questions=[], assumptions=[], message=" ", requirements=[
        RequirementItem(id="REQ-1", text="a", kind="functional", priority="must"),
        RequirementItem(id="REQ-1", text="b", kind="functional", priority="must")])
    problems = plain._requirements_problems(one, "1. cards 2. players 3. rooms")
    assert len(problems) == 3          # empty message, 2 requirements for 3 points, REQ-1 twice

    placeholder = ImpactAnalysis(kind="bug", summary="...", questions=[], message="ok",
                                 changes=[ArtefactChange(artefact="code", ids=["REQ-..."], description="...")])
    assert len(plain._impact_problems(placeholder)) == 3


def test_the_submit_tool_counts_a_broken_answer_and_survives_a_broken_check():
    tool = selfcheck.submit_tool(DesignResult, "submit_design", "d")
    sc = SelfCheck(check=lambda a: [], tool="submit_design")
    ctx = SimpleNamespace(context=sc)
    assert "does not fit the expected structure" in asyncio.run(tool.on_invoke_tool(ctx, "{not json"))
    assert sc.attempts == 1 and not sc.submissions and not sc.done
    assert asyncio.run(tool.on_invoke_tool(ctx, GOOD_DESIGN.model_dump_json())).startswith("Accepted")
    assert sc.done and sc.answer.action == "create"

    crashing = SelfCheck(check=lambda a: 1 / 0, tool="submit_design")
    crashing.submit(GOOD_DESIGN)
    assert crashing.done and "ZeroDivisionError" in crashing.summary()


def test_self_checks_can_be_switched_off(monkeypatch):
    monkeypatch.delenv("AISE_SELF_CHECK", raising=False)
    assert get_settings().self_check
    monkeypatch.setenv("AISE_SELF_CHECK", "0")
    assert not get_settings().self_check
