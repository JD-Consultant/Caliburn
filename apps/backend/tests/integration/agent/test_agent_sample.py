"""從正式 Host 核對公開顧問配置、公版工具邊界及 JD 引據。"""

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import Engine

from caliburn.bundles.job_reference.instructions import (
    OCCUPATION_REFERENCE_INSTRUCTIONS,
)
from caliburn.host.agent_settings import load_agent_configuration
from caliburn.host.app import build_app
from caliburn.modules.agent.infrastructure.persistence.postgres_checkpointer import (
    open_postgres_checkpointer,
)
from tests.integration.agent.jd_bundle_support import wait_for_idle
from tests.integration.agent.memory_reference_support import interview_ref
from tests.reference_configuration import HOST_REFERENCE_CONFIGURATION
from tests.unit.modules.agent.offline_openai import (
    EventStream,
    call,
    offline_client,
    request_body,
    response_events,
    response_payload,
    sse_response,
)


@pytest.mark.parametrize(
    "include_reference", [True, False], ids=["sample", "without-reference"]
)
def test_consultant_sample_saves_cited_jd_with_selected_reference_capability(
    pg_engine: Engine, checkpoint_conninfo: str, include_reference: bool
) -> None:
    configuration = load_agent_configuration(
        Path(__file__).parents[3] / "agent.example.json",
        checkpoint_conninfo=checkpoint_conninfo,
    )
    if not include_reference:
        configuration = replace(
            configuration,
            bundles=tuple(
                bundle
                for bundle in configuration.bundles
                if bundle.module != "caliburn.bundles.job_reference"
            ),
        )
    requests: list[dict[str, Any]] = []
    employee_text = "我每天用倉管提供的公版清單核對收貨，核對後交給倉管。"

    def respond(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("input_tokens"):
            return httpx2.Response(
                200, json={"object": "response.input_tokens", "input_tokens": 1}
            )
        assert request.url.path == "/v1/responses"
        body = request_body(request)
        requests.append(body)
        output = None
        if len(requests) == 1 and any(
            t["name"] == "create_jd_task" for t in body["tools"]
        ):
            source = interview_ref(body, employee_text)
            output = [
                call(
                    "create_jd_task",
                    "new_task",
                    json.dumps(
                        {
                            "name": "核對收貨清單",
                            "supporting_sources": [
                                {"kind": "interview", "message_ref": source}
                            ],
                        }
                    ),
                )
            ]
        return sse_response(EventStream(response_events(response_payload(output))))

    async def run() -> None:
        async with open_postgres_checkpointer(checkpoint_conninfo, initialize=True):
            pass
        app = build_app(
            reference_configuration=HOST_REFERENCE_CONFIGURATION,
            database_url=pg_engine.url.render_as_string(hide_password=False),
            agent_configuration=replace(
                configuration,
                client_factory=lambda: offline_client(httpx2.MockTransport(respond)),
            ),
        )
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
            ) as client,
        ):
            workspace = await client.post(
                "/workspaces", json={"interviewee_name": "合成範例顧問接線"}
            )
            assert workspace.status_code == 201, workspace.text
            submitted = await client.post(
                f"/workspaces/{workspace.json()['workspace_id']}/agent/turns",
                json={"turn_id": str(uuid4()), "input": employee_text},
            )
            assert submitted.status_code == 202, submitted.text
            turn = await wait_for_idle(client, submitted.headers["Location"])
            assert turn["status"] == "completed", turn
            prefix = f"/workspaces/{workspace.json()['workspace_id']}"
            draft = (await client.get(prefix + "/job-description")).json()
            assert [task["name"] for task in draft["tasks"]] == ["核對收貨清單"]
            (citation,) = draft["citations"]
            assert citation["target_id"] == draft["tasks"][0]["id"]
            detail = await client.get(
                f"{prefix}/job-descriptions/{draft['job_description_id']}/citations/{citation['id']}"
            )
            assert detail.status_code == 200
            assert detail.json()["source"]["text"] == employee_text

    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    assert requests
    reference_tools = {"search_occupation_references", "read_occupation_reference"}
    for request in requests:
        assert request["model"] == configuration.model_settings["model"]
        instructions = request["instructions"]
        assert "你是 Caliburn 的職務顧問。" in instructions
        assert "找出所有工作，只問到是什麼工作" in instructions
        tool_names = {tool["name"] for tool in request["tools"]}
        assert tool_names & reference_tools == (
            reference_tools if include_reference else set()
        )
        assert instructions.count(OCCUPATION_REFERENCE_INSTRUCTIONS) == int(
            include_reference
        )
        other_instructions = instructions.replace(OCCUPATION_REFERENCE_INSTRUCTIONS, "")
        assert "依公版指引" not in other_instructions
        assert "保留公版查漏的實際進度" not in other_instructions
        other_tools = [t for t in request["tools"] if t["name"] not in reference_tools]
        other_tool_text = json.dumps(other_tools, ensure_ascii=False)
        for name in reference_tools:
            assert name not in other_instructions
            assert name not in other_tool_text
