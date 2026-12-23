"""資源 PATCH 經正式 HTTP 與真 PostgreSQL 驗證共同保存及回滾。"""

from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from caliburn.host.app import build_app
from tests.reference_configuration import HOST_REFERENCE_CONFIGURATION


def path_of(collection: str) -> str:
    """回覆欄位名稱換成網址路徑。"""
    return collection.replace("_", "-")


class ResourceJourney:
    """使用公開 HTTP 建立合成前置，保留每次已提交結果供斷言。"""

    def __init__(self, client: TestClient, workspace_id: UUID) -> None:
        self.client = client
        initialized = client.get(f"/workspaces/{workspace_id}/job-description")
        assert initialized.status_code == 200, initialized.text
        self.current: dict[str, Any] = initialized.json()
        assert self.current["version"] == 1
        assert self.current["citations"] == []
        self.url = (
            f"http://testserver/workspaces/{workspace_id}/job-descriptions/"
            f"{self.current['job_description_id']}"
        )

    def add(self, collection: str, body: dict[str, Any]) -> str:
        response = self.client.post(
            f"{self.url}/{path_of(collection)}",
            json={"expected_version": self.current["version"], **body},
        )
        assert response.status_code == 201, response.text
        previous_ids = {item["id"] for item in self.current[collection]}
        self.current = response.json()
        return str(
            next(
                item["id"]
                for item in self.current[collection]
                if item["id"] not in previous_ids
            )
        )

    def patch(self, suffix: str, body: dict[str, Any]) -> dict[str, Any]:
        response = self.client.patch(
            self.url + suffix,
            json={"expected_version": self.current["version"], **body},
        )
        assert response.status_code == 200, response.text
        self.current = response.json()
        assert self.client.get(self.url).json() == self.current
        return self.current

    def history(self) -> list[dict[str, Any]]:
        response = self.client.get(self.url + "/history")
        assert response.status_code == 200, response.text
        result: list[dict[str, Any]] = response.json()["items"]
        return result


@pytest.fixture
def resources(pg_engine: Engine) -> Iterator[ResourceJourney]:
    app = build_app(
        reference_configuration=HOST_REFERENCE_CONFIGURATION,
        database_url=pg_engine.url.render_as_string(hide_password=False),
    )
    with TestClient(app) as client:
        workspace = client.post(
            "/workspaces", json={"interviewee_name": "JD 資源 PATCH 旅程"}
        )
        assert workspace.status_code == 201, workspace.text
        yield ResourceJourney(client, UUID(workspace.json()["workspace_id"]))


@pytest.mark.parametrize(
    ("collection", "name_field", "detail_field", "old", "new"),
    [
        ("duties", "name", "weight", 40, 60),
        ("knowledge", "name", "description", "舊內容", "新內容"),
        ("skills", "name", "description", "舊內容", "新內容"),
        ("attitudes", "name", "description", "舊內容", "新內容"),
    ],
)
def test_named_resource_patch_saves_fields_and_placement_in_one_version(
    resources: ResourceJourney,
    collection: str,
    name_field: str,
    detail_field: str,
    old: str | int,
    new: str | int,
) -> None:
    first_id = resources.add(collection, {name_field: "第一筆"})
    second_id = resources.add(collection, {name_field: "第二筆"})
    third_id = resources.add(collection, {name_field: "第三筆", detail_field: old})
    previous_version = resources.current["version"]
    previous_history = resources.history()

    result = resources.patch(
        f"/{path_of(collection)}/{third_id}",
        {
            name_field: "已修改",
            detail_field: new,
            "placement": {"before_id": first_id},
            "correlation_id": "resource-patch",
        },
    )

    assert [item["id"] for item in result[collection]] == [
        third_id,
        first_id,
        second_id,
    ]
    assert result[collection][0][name_field] == "已修改"
    assert result[collection][0][detail_field] == new
    assert result["version"] == previous_version + 1
    history = resources.history()
    assert len(history) == len(previous_history) + 1
    assert history[0]["correlation_id"] == "resource-patch"
    snapshot = resources.client.get(
        f"{resources.url}/history/{result['version']}"
    ).json()
    assert snapshot["content"][collection] == result[collection]


def test_supplementary_note_patch_saves_text_and_placement_in_one_version(
    resources: ResourceJourney,
) -> None:
    moved_id = resources.add("supplementary_notes", {"text": "待更正條件"})
    unchanged_id = resources.add("supplementary_notes", {"text": "保留環境"})
    first_id = resources.add("supplementary_notes", {"text": "第一資格"})
    second_id = resources.add("supplementary_notes", {"text": "第二資格"})
    previous_version = resources.current["version"]
    previous_history = resources.history()

    result = resources.patch(
        f"/supplementary-notes/{moved_id}",
        {
            "text": "更正後資格",
            "placement": {"before_id": second_id},
        },
    )

    assert result["supplementary_notes"] == [
        {"id": unchanged_id, "text": "保留環境"},
        {"id": first_id, "text": "第一資格"},
        {"id": moved_id, "text": "更正後資格"},
        {"id": second_id, "text": "第二資格"},
    ]
    assert result["version"] == previous_version + 1
    assert len(resources.history()) == len(previous_history) + 1
    snapshot = resources.client.get(
        f"{resources.url}/history/{result['version']}"
    ).json()
    assert snapshot["content"]["supplementary_notes"] == result["supplementary_notes"]


def test_resource_action_routes_are_removed(resources: ResourceJourney) -> None:
    cases = [
        ("duties", {"name": "職責"}),
        ("knowledge", {"name": "知識"}),
        ("skills", {"name": "技能"}),
        ("attitudes", {"name": "態度"}),
        ("supplementary_notes", {"text": "資格"}),
    ]
    for collection, body in cases:
        item_id = resources.add(collection, body)
        response = resources.client.post(
            f"{resources.url}/{path_of(collection)}/{item_id}:move",
            json={"expected_version": resources.current["version"]},
        )
        assert response.status_code in {404, 405}, response.text
    supplementary_note_id = resources.current["supplementary_notes"][0]["id"]
    response = resources.client.post(
        f"{resources.url}/supplementary-notes/{supplementary_note_id}:reclassify",
        json={
            "expected_version": resources.current["version"],
        },
    )
    assert response.status_code in {404, 405}, response.text
    operation_ids = {
        operation["operationId"]
        for path in resources.client.get("/openapi.json").json()["paths"].values()
        for operation in path.values()
    }
    assert operation_ids.isdisjoint(
        {
            "jd_move_duty",
            "jd_move_knowledge",
            "jd_move_skill",
            "jd_move_attitude",
            "jd_move_supplementary_note",
            "jd_reclassify_supplementary_note",
        }
    )


@pytest.mark.parametrize(
    ("collection", "name_field"),
    [
        ("duties", "name"),
        ("knowledge", "name"),
        ("skills", "name"),
        ("attitudes", "name"),
    ],
)
def test_named_resource_keeps_position_until_placement_is_explicit(
    resources: ResourceJourney, collection: str, name_field: str
) -> None:
    first_id = resources.add(collection, {name_field: "第一筆"})
    second_id = resources.add(collection, {name_field: "第二筆"})
    third_id = resources.add(collection, {name_field: "第三筆"})

    result = resources.patch(
        f"/{path_of(collection)}/{first_id}", {name_field: "第一筆已修改"}
    )
    assert [item["id"] for item in result[collection]] == [
        first_id,
        second_id,
        third_id,
    ]

    result = resources.patch(f"/{path_of(collection)}/{first_id}", {"placement": {}})
    assert [item["id"] for item in result[collection]] == [
        second_id,
        third_id,
        first_id,
    ]

    result = resources.patch(
        f"/{path_of(collection)}/{second_id}", {"placement": {"before_id": None}}
    )
    assert [item["id"] for item in result[collection]] == [
        third_id,
        first_id,
        second_id,
    ]


def test_supplementary_notes_keep_order_until_placement_is_explicit(
    resources: ResourceJourney,
) -> None:
    first_id = resources.add("supplementary_notes", {"text": "第一筆"})
    second_id = resources.add("supplementary_notes", {"text": "第二筆"})
    third_id = resources.add("supplementary_notes", {"text": "第三筆"})
    previous = resources.current
    previous_history = resources.history()

    result = resources.patch(f"/supplementary-notes/{first_id}", {"text": "第一筆"})
    assert result == previous
    assert resources.history() == previous_history

    result = resources.patch(f"/supplementary-notes/{first_id}", {"text": "修改內容"})
    assert result["supplementary_notes"] == [
        {"id": first_id, "text": "修改內容"},
        {"id": second_id, "text": "第二筆"},
        {"id": third_id, "text": "第三筆"},
    ]
    result = resources.patch(f"/supplementary-notes/{first_id}", {"placement": {}})
    assert [item["id"] for item in result["supplementary_notes"]] == [
        second_id,
        third_id,
        first_id,
    ]
    result = resources.patch(
        f"/supplementary-notes/{first_id}", {"placement": {"before_id": third_id}}
    )
    assert [item["id"] for item in result["supplementary_notes"]] == [
        second_id,
        first_id,
        third_id,
    ]


RESOURCE_CASES = [
    ("duties", {"name": "原始職責", "weight": 40}, {"name": "修改職責"}),
    (
        "knowledge",
        {"name": "原始知識", "description": "原始描述"},
        {"name": "修改知識"},
    ),
    ("skills", {"name": "原始技能", "description": "原始描述"}, {"name": "修改技能"}),
    (
        "attitudes",
        {"name": "原始態度", "description": "原始說明"},
        {"name": "修改態度"},
    ),
    (
        "supplementary_notes",
        {"text": "原始環境"},
        {"text": "修改資格"},
    ),
]


@pytest.mark.parametrize(("collection", "original", "updates"), RESOURCE_CASES)
def test_invalid_anchor_rolls_back_fields_and_history(
    resources: ResourceJourney,
    collection: str,
    original: dict[str, Any],
    updates: dict[str, Any],
) -> None:
    item_id = resources.add(collection, original)
    previous = resources.current
    previous_history = resources.history()

    for anchor in (str(uuid4()), item_id):
        response = resources.client.patch(
            f"{resources.url}/{path_of(collection)}/{item_id}",
            json={
                "expected_version": previous["version"],
                **updates,
                "placement": {"before_id": anchor},
            },
        )
        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == "invalid_order"
        assert response.json()["detail"]["commit_status"] == "not_committed"
        assert resources.client.get(resources.url).json() == previous
        assert resources.history() == previous_history


@pytest.mark.parametrize(("collection", "original", "updates"), RESOURCE_CASES)
def test_resource_patch_noop_keeps_version_but_stale_noop_is_rejected(
    resources: ResourceJourney,
    collection: str,
    original: dict[str, Any],
    updates: dict[str, Any],
) -> None:
    item_id = resources.add(collection, original)
    previous = resources.current
    previous_history = resources.history()
    payload = {**original, "placement": {"before_id": None}}

    assert resources.patch(f"/{path_of(collection)}/{item_id}", payload) == previous
    assert resources.history() == previous_history

    response = resources.client.patch(
        f"{resources.url}/{path_of(collection)}/{item_id}",
        json={"expected_version": previous["version"] - 1, **payload},
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "jd_concurrency_conflict"
    assert response.json()["detail"]["reason"] == "version"
    assert resources.client.get(resources.url).json() == previous
    assert resources.history() == previous_history


@pytest.mark.parametrize(("collection", "original", "updates"), RESOURCE_CASES)
def test_resource_patch_rejects_absent_intent_null_placement_and_unknown_fields(
    resources: ResourceJourney,
    collection: str,
    original: dict[str, Any],
    updates: dict[str, Any],
) -> None:
    item_id = resources.add(collection, original)
    previous = resources.current
    previous_history = resources.history()
    for body in (
        {},
        {"placement": None},
        {**updates, "placement": None},
        {"placement": {"after_id": item_id}},
        {"placement": {"before_id": "invalid"}},
        {**updates, "readonly": "rejected"},
    ):
        response = resources.client.patch(
            f"{resources.url}/{path_of(collection)}/{item_id}",
            json={"expected_version": previous["version"], **body},
        )
        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == "invalid_request"
        assert response.json()["detail"]["commit_status"] == "not_committed"
        assert resources.client.get(resources.url).json() == previous
        assert resources.history() == previous_history


def test_supplementary_note_patch_rejects_null_text(
    resources: ResourceJourney,
) -> None:
    item_id = resources.add("supplementary_notes", {"text": "資格"})
    previous = resources.current
    response = resources.client.patch(
        f"{resources.url}/supplementary-notes/{item_id}",
        json={"expected_version": previous["version"], "text": None},
    )
    assert response.status_code == 422, response.text
    assert resources.client.get(resources.url).json() == previous


@pytest.mark.parametrize(
    ("collection", "references_field"),
    [("knowledge", "knowledge_ids"), ("skills", "skill_ids")],
)
def test_definition_placement_does_not_reorder_task_references(
    resources: ResourceJourney, collection: str, references_field: str
) -> None:
    first_id = resources.add(collection, {"name": "第一定義"})
    second_id = resources.add(collection, {"name": "第二定義"})
    resources.add(
        "tasks",
        {
            "name": "使用兩筆定義的任務",
            collection: [
                {"kind": "existing", "id": first_id},
                {"kind": "existing", "id": second_id},
            ],
        },
    )

    result = resources.patch(
        f"/{path_of(collection)}/{second_id}",
        {"name": "已改名的第二定義", "placement": {"before_id": first_id}},
    )

    assert [item["id"] for item in result[collection]] == [second_id, first_id]
    assert result["tasks"][0][references_field] == [first_id, second_id]
