"""兩階段分析都能查回固定窗內未掛入情境的原話。"""

import asyncio
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Engine

from tests.integration.agent.memory_reference_support import (
    interview_material,
    interview_ref,
)
from tests.integration.agent.plan_plugin_support import tool_outputs
from tests.integration.agent.stream_support import consume
from tests.integration.agent.test_memory_flow import (
    OfflineMemoryModel,
    complete,
    open_memory_flow,
    tool,
)
from tests.integration.agent.test_memory_revision_journey import material


def test_analysts_can_locate_unlinked_history_in_their_fixed_window(
    pg_engine: Engine, checkpoint_conninfo: str, jd_workspace_id: UUID
) -> None:
    first, second, later = uuid4(), uuid4(), uuid4()
    old = "當時是組長同意借出。"
    new = "那次是我通知領取。"
    closed = "已記下通知者。"

    def read_earlier(request: dict[str, Any]) -> list[dict[str, object]]:
        context = material(request, "memory_analysis_input")
        assert context["work_situation_map"]["items"] == []
        assert [m["text"] for m in interview_material(request)["messages"]] == [
            new,
            closed,
        ]
        navigation = context["interview_navigation"]
        assert navigation["last_ref"] == interview_ref(request, closed)
        return [
            tool(
                "read_interview",
                "earlier",
                query={
                    "kind": "range",
                    "start_ref": navigation["first_ref"],
                    "end_ref": interview_ref(request, new),
                },
            )
        ]

    def verify_handoff(request: dict[str, Any]) -> list[dict[str, object]]:
        context = material(request, "memory_analysis_input")
        assert context["work_situation_map"]["items"] == []
        assert len(request["input"]) == 1
        navigation = context["interview_navigation"]
        return [
            tool(
                "read_interview",
                "verify",
                query={
                    "kind": "range",
                    "start_ref": navigation["first_ref"],
                    "end_ref": navigation["last_ref"],
                },
            )
        ]

    model = OfflineMemoryModel(
        [
            [tool("request_memory_consolidation", "first")],
            complete("已收到。"),
            complete(),
            complete(),
            [tool("request_memory_consolidation", "second")],
            complete(closed),
            complete("已收到之後的補充。"),
            read_earlier,
            complete(),
            verify_handoff,
            complete(),
        ]
    )

    async def run() -> None:
        async with open_memory_flow(pg_engine, checkpoint_conninfo, model) as (
            agent,
            coordinator,
            _,
        ):

            async def interview(turn_id: UUID, text: str) -> None:
                await consume(
                    agent.astream(
                        workspace_id=jd_workspace_id, turn_id=turn_id, input=text
                    )
                )

            await interview(first, old)
            await coordinator.run(workspace_id=jd_workspace_id, turn_id=first)
            await interview(second, new)
            await interview(later, "後來才改由櫃台通知。")
            await coordinator.run(workspace_id=jd_workspace_id, turn_id=second)

    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    assert "interview_navigation" not in material(
        model.requests[2], "memory_analysis_input"
    )
    initial_range = material(model.requests[3], "memory_analysis_input")[
        "interview_navigation"
    ]
    assert initial_range == {
        "first_ref": interview_ref(model.requests[2], old),
        "last_ref": interview_ref(model.requests[2], "已收到。"),
    }
    messages = tool_outputs(model.requests[8])["earlier"]["messages"]
    assert [m["text"] for m in messages] == [old, "已收到。", new]
    verified = tool_outputs(model.requests[10])["verify"]["messages"]
    assert [m["text"] for m in verified] == [old, "已收到。", new, closed]
