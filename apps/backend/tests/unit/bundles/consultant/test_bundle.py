"""由正式組裝入口確認顧問提示是否送入 Responses 請求。"""

import asyncio
from unittest.mock import Mock

import httpx2
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from caliburn.bundles.interview.services import INTERVIEW_QUERIES
from caliburn.bundles.job_reference.instructions import (
    OCCUPATION_REFERENCE_INSTRUCTIONS,
)
from caliburn.bundles.job_reference.services import (
    REFERENCE_IDS,
    REFERENCE_RUNNER,
    REFERENCE_SEARCH,
)
from caliburn.modules.agent.bootstrap import BundleConfig, open_agent
from caliburn.modules.agent.infrastructure.persistence.postgres_checkpointer import (
    openai_checkpoint_serializer,
)
from tests.unit.modules.agent.execution import complete_turn
from tests.unit.modules.agent.offline_openai import (
    MODEL_REQUEST,
    TEST_WORKSPACE_ID,
    EventStream,
    offline_client,
    request_body,
    response_events,
    response_payload,
    sse_response,
)

CONSULTANT = "caliburn.bundles.consultant"


@pytest.mark.parametrize(
    ("enabled", "with_reference"),
    [(False, False), (True, False), (True, True)],
    ids=["no-plugins", "consultant", "consultant-with-reference"],
)
def test_selected_roles_and_tools_reach_the_model(
    enabled: bool, with_reference: bool
) -> None:
    sent = []
    input_text = "我是客服專員，主要處理退貨申請。"
    bundles = [BundleConfig(CONSULTANT)] if enabled else []
    if with_reference:
        bundles.append(BundleConfig("caliburn.bundles.job_reference"))

    def respond(request: httpx2.Request) -> httpx2.Response:
        sent.append(request_body(request))
        return sse_response(EventStream(response_events(response_payload())))

    async def run() -> None:
        async with offline_client(httpx2.MockTransport(respond)) as client:
            async with open_agent(
                client=client,
                model_settings=MODEL_REQUEST,
                bundles=bundles,
                external_services=(
                    INTERVIEW_QUERIES.bind(Mock()),
                    REFERENCE_IDS.bind(Mock()),
                    REFERENCE_SEARCH.bind(Mock()),
                    REFERENCE_RUNNER.bind(Mock()),
                ),
                agent_id="test-consultant",
                resume_version="v1",
                checkpointer=InMemorySaver(serde=openai_checkpoint_serializer()),
            ) as agent:
                result = await complete_turn(
                    agent, workspace_id=TEST_WORKSPACE_ID, input=input_text
                )
        assert result["model_response"].output_text == "Synthetic reply"

    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)

    (body,) = sent
    assert body["input"] == [{"role": "user", "content": input_text}]
    expected_tools = (
        {"search_occupation_references", "read_occupation_reference"}
        if with_reference
        else set()
    )
    assert {tool["name"] for tool in body["tools"]} == expected_tools
    instructions = body.get("instructions", "")
    assert (OCCUPATION_REFERENCE_INSTRUCTIONS in instructions) is with_reference
    consultant_instructions = instructions.replace(
        OCCUPATION_REFERENCE_INSTRUCTIONS, ""
    )
    assert "依公版指引" not in consultant_instructions
    if enabled:
        assert "你是 Caliburn 的職務顧問。" in instructions
        assert "先建立工作廣度" in instructions
        assert "準備邀請員工核對整份 JD 時" in instructions
        assert "未寫入 JD" in instructions
        assert "自然答覆" in instructions
        assert "本輪可執行的下一步" in instructions
        assert "有已讀且仍有效的已發布工作記憶正文時" in instructions
        assert "本輪可查讀工作記憶時" in instructions
        assert "有訪談查讀工具才補讀" in instructions
        assert "本輪提供工作計畫寫入工具時" in instructions
    else:
        assert "instructions" not in body


def test_opening_invites_employee_to_describe_role_and_major_work() -> None:
    from caliburn.bundles.consultant import OPENING_TEXT

    assert "職務說明書" in OPENING_TEXT
    assert "不必一次說完" in OPENING_TEXT
    assert "目前擔任什麼職位，主要負責哪些工作" in OPENING_TEXT
    assert "用自己的說法" in OPENING_TEXT
