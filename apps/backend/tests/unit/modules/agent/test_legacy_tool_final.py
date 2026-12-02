"""重開舊圖已保存的輪尾或步末排程，歷史完成資格不得外溢到新輪。"""

import asyncio
from typing import TypedDict, cast
from uuid import UUID

import httpx2
import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from openai.types.responses import ParsedResponse
from openai.types.responses.response_create_params import ResponseCreateParamsBase
from openai.types.responses.response_input_param import ResponseInputParam

from caliburn.modules.agent.agent import completed_turn_id
from caliburn.modules.agent.bootstrap import open_agent
from caliburn.modules.agent.infrastructure.openai.request_initialization import (
    OpenAIRequestInitializer,
)
from caliburn.modules.agent.infrastructure.persistence.postgres_checkpointer import (
    openai_checkpoint_serializer,
)
from caliburn.modules.agent.plugins.contracts import (
    AgentBundle,
    AgentContext,
    AgentPlugin,
    PluginStep,
)
from caliburn.modules.agent.state import AgentState
from tests.unit.modules.agent.offline_openai import (
    MODEL_REQUEST,
    EventStream,
    call,
    message,
    offline_client,
    request_body,
    response_events,
    response_payload,
    sse_response,
)


class LegacyState(TypedDict):
    workspace_id: UUID
    turn_id: UUID
    model_step: int
    model_request: ResponseCreateParamsBase
    model_response: ParsedResponse[None]
    tool_batch_status: str
    turn_completed: bool


@pytest.mark.parametrize(
    "pause_before", [None, "finish_turn", "after_model_step.probe.observe"]
)
def test_reopening_legacy_mixed_turn_respects_its_saved_position(
    pause_before: str | None,
) -> None:
    workspace, first, following = UUID(int=12), UUID(int=31), UUID(int=32)
    requests = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request_body(request))
        return sse_response(
            EventStream(
                response_events(response_payload([message(text="Fresh model answer")]))
            )
        )

    async def observe(
        state: AgentState, *, runtime: Runtime[AgentContext]
    ) -> AgentState:
        return {}

    async def run() -> None:
        saver = InMemorySaver(serde=openai_checkpoint_serializer())
        # 舊版工具結果已保存，經步末接點直接進入輪尾。
        graph = StateGraph(LegacyState)
        after = "after_model_step.probe.observe"
        graph.add_node(after, lambda state: {})
        graph.add_node("finish_turn", lambda state: {"turn_completed": True})
        graph.add_edge(START, after)
        graph.add_edge(after, "finish_turn")
        graph.add_edge("finish_turn", END)
        legacy = graph.compile(
            checkpointer=saver,
            interrupt_before=[pause_before] if pause_before else None,
        )
        response: ParsedResponse[None] = ParsedResponse.model_validate(
            {**response_payload([call(), message(text="Legacy answer")]), "usage": None}
        )
        request = OpenAIRequestInitializer(MODEL_REQUEST, ()).initialize(
            {"turn_input": "first"}
        )["model_request"]
        request["input"] = cast(
            ResponseInputParam,
            [
                *response.output,
                {
                    "type": "function_call_output",
                    "call_id": "call_alpha",
                    "output": "saved",
                },
            ],
        )
        config: RunnableConfig = {
            "configurable": {"thread_id": f"legacy:{workspace}"},
            "metadata": {"turn_id": str(first), "resume_version": "v1"},
        }
        await legacy.ainvoke(
            {
                "workspace_id": workspace,
                "turn_id": first,
                "model_step": 1,
                "model_request": request,
                "model_response": response,
                "tool_batch_status": "succeeded",
                "turn_completed": False,
            },
            config,
        )

        plugin = AgentPlugin(
            "probe", after_model_step=(PluginStep("observe", observe),)
        )
        async with offline_client(httpx2.MockTransport(respond)) as client:
            async with open_agent(
                agent_id="legacy",
                resume_version="v1",
                client=client,
                model_settings=MODEL_REQUEST,
                bundles=(AgentBundle(plugins=(plugin,)),),
                checkpointer=saver,
            ) as agent:
                prior = await agent.aget_state(workspace_id=workspace)
                if pause_before:
                    assert prior.next == (pause_before,)
                    assert completed_turn_id(prior) is None
                    async for _ in agent.aresume(workspace_id=workspace, turn_id=first):
                        pass
                done = await agent.aget_state(workspace_id=workspace)
                assert completed_turn_id(done) == first
                if pause_before == after:
                    assert len(requests) == 1
                    assert requests[0]["input"][-1]["output"] == "saved"
                    assert (
                        done.values["model_response"].output_text
                        == "Fresh model answer"
                    )
                else:
                    assert requests == []
                    assert done.values["model_response"].output_text == "Legacy answer"
                async for _ in agent.astream(
                    workspace_id=workspace, turn_id=following, input="next"
                ):
                    pass
                next_turn = await agent.aget_state(workspace_id=workspace)
                assert completed_turn_id(next_turn) == following
                assert next_turn.values.get("tool_batch_status") is None
                previous = await agent.aget_previous_completed_turn(
                    workspace_id=workspace, before_turn_id=following
                )
                assert previous is not None and completed_turn_id(previous) == first

    asyncio.run(run())
