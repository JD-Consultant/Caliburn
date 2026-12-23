"""真 Host／PG／SDK 往返；模型離線，Qdrant 使用記憶體模式。"""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from uuid import UUID, uuid4

import httpx2
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from qdrant_client import QdrantClient
from sqlalchemy import Engine

import caliburn.host.app as host
from caliburn.host.agent_settings import AgentConfiguration
from caliburn.modules.agent.bootstrap import BundleConfig
from caliburn.modules.agent.infrastructure.persistence.postgres_checkpointer import (
    open_postgres_checkpointer,
    openai_checkpoint_serializer,
)
from caliburn.modules.model_references.contracts import ReferenceTarget
from caliburn.modules.model_references.persistence import SqlAlchemyModelReferences
from caliburn.modules.occupation_reference.application.search import ReferenceSearch
from caliburn.modules.occupation_reference.configuration import ReferenceConfiguration
from caliburn.modules.occupation_reference.infrastructure.qdrant.store import (
    QdrantReferenceStore,
)
from caliburn.shared.infrastructure.persistence.database import create_session_factory
from tests.reference_configuration import HOST_REFERENCE_CONFIGURATION
from tests.unit.bundles.job_reference.support import QueryEmbedder
from tests.unit.modules.agent.offline_openai import (
    MODEL_REQUEST,
    EventStream,
    call,
    offline_client,
    request_body,
    response_events,
    response_payload,
    sse_response,
)
from tests.unit.modules.occupation_reference.source_support import (
    FixedLexical,
    build_index,
    source_document,
)

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")


def agent_configuration(
    respond: Callable[[httpx2.Request], httpx2.Response],
    *,
    checkpoint_conninfo: str = "offline",
) -> AgentConfiguration:
    return AgentConfiguration(
        agent_id="reference-test",
        resume_version="reference-read-v2",
        checkpoint_conninfo=checkpoint_conninfo,
        model_settings=MODEL_REQUEST,
        bundles=(
            BundleConfig("caliburn.bundles.interview", plugins=("interview",)),
            BundleConfig("caliburn.bundles.job_reference"),
        ),
        client_factory=lambda: offline_client(httpx2.MockTransport(respond)),
    )


@pytest.mark.filterwarnings("error:Pydantic serializer warnings:UserWarning")
def test_host_opens_reference_queries_for_sdk_tools(
    monkeypatch: pytest.MonkeyPatch,
    pg_engine: Engine,
    jd_workspace_id: UUID,
    checkpoint_conninfo: str,
) -> None:
    document = source_document()
    sent = []
    model_calls = []
    lifetime = []
    employee_input = "我維護產品網頁，也負責把庫存資料串接到商品頁。"
    embedder = QueryEmbedder()
    model_reference_id = ""

    def respond(request: httpx2.Request) -> httpx2.Response:
        nonlocal model_reference_id
        sent.append(request_body(request))
        if len(sent) == 2:
            search_reply = next(
                json.loads(item["output"])
                for item in sent[-1]["input"]
                if item.get("type") == "function_call_output"
                and item["call_id"] == "search"
            )
            model_reference_id = search_reply["references"][0]["reference_id"]
            assert re.fullmatch(r"occupation_[1-9][0-9]*", model_reference_id)
            assert document.reference_id not in json.dumps(search_reply)
        outputs = [
            [call("search_occupation_references", "search", "{}")],
            [
                call(
                    "read_occupation_reference",
                    "overview",
                    json.dumps({"reference_id": model_reference_id, "duty_id": None}),
                )
            ],
            [
                call(
                    "read_occupation_reference",
                    "duty",
                    json.dumps({"reference_id": model_reference_id, "duty_id": "u1"}),
                )
            ],
            None,
        ]
        output = outputs[len(sent) - 1]
        if output is not None:
            model_calls.extend(output)
        return sse_response(EventStream(response_events(response_payload(output))))

    @contextmanager
    def references(
        config: ReferenceConfiguration,
    ) -> Iterator[ReferenceSearch]:
        assert config.collection == "reference_test"
        with closing(QdrantClient(":memory:")) as database:
            build_index(database, config.collection, [document], embedder)
            embedder.queries.clear()
            service = ReferenceSearch(
                QdrantReferenceStore(database, config.collection, embedder.signature),
                embedder,
                FixedLexical(),
            )
            yield service
            lifetime.append("reference_closed")

    monkeypatch.setattr(host, "open_reference", references)

    async def run() -> None:
        async with open_postgres_checkpointer(checkpoint_conninfo, initialize=True):
            pass
        app = host.build_app(
            database_url=pg_engine.url.render_as_string(hide_password=False),
            agent_configuration=agent_configuration(
                respond, checkpoint_conninfo=checkpoint_conninfo
            ),
            reference_configuration=ReferenceConfiguration(collection="reference_test"),
        )
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app), base_url="http://testserver"
            ) as client,
        ):
            created = await client.post(
                f"/workspaces/{jd_workspace_id}/agent/turns",
                json={"turn_id": str(uuid4()), "input": employee_input},
            )
            assert created.status_code == 202, created.text
            async with asyncio.timeout(15):
                while True:
                    turn = (await client.get(created.headers["Location"])).json()
                    if turn["status"] != "running":
                        break
                    await asyncio.sleep(0.01)
            assert turn["status"] == "completed", turn

        declarations = {tool["name"]: tool for tool in sent[0]["tools"]}
        assert set(declarations) == {
            "search_occupation_references",
            "read_occupation_reference",
        }
        for tool in declarations.values():
            assert tool["strict"] is True
            assert tool["parameters"]["additionalProperties"] is False
        search_parameters = declarations["search_occupation_references"]["parameters"]
        assert search_parameters["properties"] == {}
        assert not search_parameters.get("required")
        assert embedder.queries == [employee_input]
        assert declarations["read_occupation_reference"]["parameters"]["required"] == [
            "reference_id",
            "duty_id",
        ]
        assert [
            item for item in sent[-1]["input"] if item.get("type") == "function_call"
        ] == model_calls
        replies = {
            item["call_id"]: json.loads(item["output"])
            for item in sent[-1]["input"]
            if item.get("type") == "function_call_output"
        }
        candidate = {
            "reference_id": model_reference_id,
            "title": "職位標題",
            "overview": "工作內容## 網頁服務",
            "duties": [
                {
                    "duty_id": "u1",
                    "name": "開發",
                    "tasks": ["介面製作", "流程整合", "資料串接", "測試"],
                }
            ],
        }
        notes: dict[str, object] = {"prerequisites": [], "supplements": []}
        assert replies["search"] == {"references": [candidate]}
        assert replies["overview"] == {
            **candidate,
            "ocs_level": None,
            "category": {"job_categories": [], "occupations": [], "industries": []},
            "attitudes": [],
            "notes": notes,
        }
        assert replies["duty"] == {
            "reference_id": model_reference_id,
            "duty_id": "u1",
            "name": "開發",
            "tasks": [
                {
                    "names": ["介面製作", "流程整合", "資料串接"],
                    "competency_blocks": [
                        {
                            "competency_level": None,
                            "outputs": ["網頁"],
                            "indicators": ["顯示資料"],
                            "knowledge": ["工程識圖"],
                            "skills": ["資料閱讀"],
                        },
                        {
                            "competency_level": None,
                            "outputs": ["無碼產出"],
                            "indicators": [],
                            "knowledge": [],
                            "skills": [],
                        },
                    ],
                },
                {"names": ["測試"], "competency_blocks": []},
                {"names": [], "competency_blocks": []},
            ],
            "notes": notes,
        }
        assert document.reference_id not in json.dumps(replies)
        assert "retrieval_policy" not in replies["search"]
        persisted = SqlAlchemyModelReferences(create_session_factory(pg_engine))
        assert persisted.resolve_refs(jd_workspace_id, [model_reference_id]) == {
            model_reference_id: ReferenceTarget(
                "occupation", UUID(document.reference_id)
            )
        }

    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    assert lifetime == ["reference_closed"]


def test_enabled_reference_bundle_starts_with_lazy_reference_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @asynccontextmanager
    async def checkpoints(conninfo: str) -> AsyncIterator[InMemorySaver]:
        yield InMemorySaver(serde=openai_checkpoint_serializer())

    def unexpected(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("startup must not call the model")

    monkeypatch.setattr(host, "open_postgres_checkpointer", checkpoints)

    async def run() -> None:
        app = host.build_app(
            reference_configuration=HOST_REFERENCE_CONFIGURATION,
            database_url="postgresql+psycopg://localhost:1/offline",
            agent_configuration=agent_configuration(unexpected),
        )
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app), base_url="http://testserver"
            ) as client,
        ):
            assert (await client.get("/openapi.json")).status_code == 200

    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
