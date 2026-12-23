"""完整工具結果及明確拒絕，不把讀取或模型故障當空資料。"""

import asyncio
from uuid import uuid4

import pytest

from caliburn.modules.interview.application.results import TranscriptMessage
from caliburn.modules.occupation_reference.application.errors import (
    ReferenceIndexError,
    ReferenceNotFoundError,
    ReferenceProviderError,
    ReferenceUnavailableError,
)
from tests.unit.bundles.job_reference.support import (
    interview_queries_stub,
    invoke,
    search_service,
)


def test_search_uses_saved_employee_text_and_answers_in_workspace_order() -> None:
    service, embedder = search_service(count=6)
    workspace_id, turn_id, question_id = uuid4(), uuid4(), uuid4()
    interview = interview_queries_stub(
        TranscriptMessage(uuid4(), turn_id, "app", "text", "開場白", None),
        TranscriptMessage(uuid4(), turn_id, "employee", "text", "維護網頁", None),
        TranscriptMessage(
            question_id, turn_id, "consultant", "question", "公版猜測", None
        ),
        TranscriptMessage(uuid4(), turn_id, "employee", "answer", "略過", question_id),
        TranscriptMessage(
            uuid4(), turn_id, "employee", "answer", "自填：追蹤交期", question_id
        ),
        TranscriptMessage(uuid4(), turn_id, "consultant", "text", "顧問摘要", None),
    )
    result = asyncio.run(
        invoke(
            service,
            "search_occupation_references",
            {},
            workspace_id=workspace_id,
            interview_queries=interview,
        )
    )
    interview.list_messages.assert_called_once_with(workspace_id=workspace_id)
    assert embedder.queries == ["維護網頁\n\n自填：追蹤交期"]
    assert set(result) == {"references"}
    assert len(result["references"]) == 5
    reference = result["references"][0]
    assert set(reference) == {
        "reference_id",
        "ocs_code",
        "title",
        "overview",
        "ocs_level",
        "units",
    }
    assert [task["task_id"] for task in reference["units"][0]["tasks"]] == [
        "u1-t1",
        "u1-t2",
        "u1-t3",
    ]


def test_catalog_keeps_source_metadata_and_task_read_keeps_all_blocks() -> None:
    service, _ = search_service()

    async def scenario() -> None:
        found = await invoke(service, "search_occupation_references", {})
        expected = found["references"][0]
        arguments = {"reference_id": expected["reference_id"], "task_id": None}
        catalog = await invoke(service, "read_occupation_reference", arguments)
        assert {field: catalog[field] for field in expected} == expected
        task = await invoke(
            service, "read_occupation_reference", {**arguments, "task_id": "u1-t1"}
        )
        assert set(task) == {
            "reference_id",
            "task_id",
            "unit_id",
            "names",
            "competency_blocks",
            "notes",
        }
        assert task["reference_id"] == expected["reference_id"]
        assert task["names"] == [
            {"name": "介面製作"},
            {"name": "流程整合"},
            {"name": "資料串接"},
        ]
        assert task["competency_blocks"] == [
            {
                "competency_level": None,
                "outputs": [{"name": "網頁"}],
                "indicators": [{"text": "顯示資料"}],
                "knowledge": [{"name": "工程識圖"}],
                "skills": [{"name": "資料閱讀"}],
            },
            {
                "competency_level": None,
                "outputs": [{"name": "無碼產出"}],
                "indicators": [],
                "knowledge": [],
                "skills": [],
            },
        ]
        empty = await invoke(
            service, "read_occupation_reference", {**arguments, "task_id": "u1-t3"}
        )
        assert empty["names"] == []
        assert empty["competency_blocks"] == []

    asyncio.run(scenario())


def test_empty_search_is_distinct_from_over_limit_rejection() -> None:
    empty_service, _ = search_service(count=0)
    assert asyncio.run(invoke(empty_service, "search_occupation_references", {})) == {
        "references": []
    }
    service, _ = search_service()
    result = asyncio.run(invoke(service, "search_occupation_references", {}, limit=50))
    assert result == {
        "status": "rejected",
        "code": "read_limit_exceeded",
        "message": "這次的公版資料太長，沒有回傳內容。",
        "next_action": (
            "讀整份公版時，改填 task_id，一次讀一項任務；"
            "還是太長，就照員工說的繼續訪談。不要當成已經讀過。"
        ),
    }


@pytest.mark.parametrize(
    "arguments",
    [{"query": "模型生成"}, {"limit": 1}, {"workspace_id": "其他工作區"}],
)
def test_invalid_search_arguments_are_safe_and_never_reach_embedding(
    arguments: dict[str, object],
) -> None:
    service, embedder = search_service()
    result = asyncio.run(invoke(service, "search_occupation_references", arguments))
    assert result == {
        "status": "rejected",
        "code": "invalid_arguments",
        "message": "這個工具不需要參數；這次沒有搜尋。",
        "next_action": "傳 {}，會自動用員工說過的內容搜尋。",
    }
    assert embedder.queries == []


def test_search_rejects_missing_interview_without_embedding() -> None:
    service, embedder = search_service()
    result = asyncio.run(
        invoke(
            service,
            "search_occupation_references",
            {},
            interview_queries=interview_queries_stub(),
        )
    )
    assert result["status"] == "rejected"
    assert result["code"] == "no_employee_interview"
    assert embedder.queries == []


@pytest.mark.parametrize(
    "arguments",
    [
        {"reference_id": "occupation_101"},
        {"reference_id": "../private", "task_id": None},
        {"reference_id": "occupation_101", "task_id": "T1"},
        {"reference_id": "occupation_101", "task_id": None, "workspace_id": "private"},
        {"reference_id": "task_101", "task_id": None},
        {"reference_id": "occupation_0", "task_id": None},
        {"reference_id": "occupation_01", "task_id": None},
    ],
)
def test_invalid_read_arguments_provide_locator_repair(
    arguments: dict[str, object],
) -> None:
    service, _ = search_service()
    result = asyncio.run(invoke(service, "read_occupation_reference", arguments))
    assert result == {
        "status": "rejected",
        "code": "invalid_arguments",
        "message": "reference_id 或 task_id 的格式不對；這次沒有讀取。",
        "next_action": (
            "reference_id 照工具給的短碼填，例如 occupation_101；"
            "task_id 填任務導覽裡的編號，要讀整份導覽時填 null。"
        ),
    }


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (ReferenceNotFoundError("private"), "reference_not_found"),
        (ReferenceIndexError("private"), "reference_index_incompatible"),
        (ReferenceProviderError("private"), "reference_provider_invalid_response"),
        (ReferenceUnavailableError("private"), "reference_service_unavailable"),
    ],
)
def test_known_failures_keep_their_meaning_and_hide_internal_text(
    error: Exception, code: str
) -> None:
    service, _ = search_service(error=error)
    result = asyncio.run(invoke(service, "search_occupation_references", {}))
    assert result["status"] == "rejected"
    assert result["code"] == code
    assert "private" not in str(result)


def test_unknown_failure_propagates() -> None:
    service, _ = search_service(error=ValueError("implementation defect"))
    with pytest.raises(ValueError, match="implementation defect"):
        asyncio.run(invoke(service, "search_occupation_references", {}))
