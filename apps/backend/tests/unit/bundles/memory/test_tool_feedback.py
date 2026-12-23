"""Memory 拒絕保留可修正原因與位置，不回顯輸入或推斷 union 分支。"""

import asyncio
import json

import pytest

from caliburn.bundles.memory.projections import ToolRejection
from caliburn.bundles.memory.reads import create_read_tools
from caliburn.bundles.memory.tool_output import bounded_output, model_rejection
from caliburn.bundles.memory.writes import create_write_tools
from caliburn.shared.domain.text_editing.body_edits import EditLimits, apply_body_diff
from caliburn.shared.domain.text_editing.errors import TextEditError, TextEditReason


@pytest.fixture(autouse=True)
def isolate_external_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")


def rejected_arguments(name: str, arguments: dict[str, object]) -> dict[str, str]:
    tools = (
        *create_read_tools("consultant", limit=1000),
        *create_write_tools("situation", limit=1000),
        *create_write_tools("understanding", limit=1000),
    )
    tool = next(tool for tool in tools if tool.name == name)

    async def invoke() -> str:
        output = await tool.ainvoke({"runtime": None, **arguments})
        assert isinstance(output, str)
        return output

    output = asyncio.run(invoke(), loop_factory=asyncio.SelectorEventLoop)
    result: dict[str, str] = json.loads(output)
    return result


@pytest.mark.parametrize(
    ("name", "arguments", "location"),
    [
        ("read_work_situation", {}, "target_title"),
        (
            "create_work_situation",
            {
                "title": "盤點",
                "description": "庫存核對",
                "body": "每日核對庫存。",
                "interview_references": [42],
            },
            "interview_references[0]",
        ),
        (
            "update_work_situation",
            {"target_title": "盤點", "changes": [{"field": "body"}]},
            "changes[0]",
        ),
        (
            "update_work_understanding",
            {
                "target_title": "盤點",
                "changes": [{"field": "work_situation_references", "add": [42]}],
            },
            "changes[0]",
        ),
        (
            "update_work_understanding",
            {
                "target_title": "盤點",
                "changes": [
                    {
                        "field": "work_situation_references",
                        "add": ["盤點"],
                        "remove": [42],
                    }
                ],
            },
            "changes[0]",
        ),
        (
            "update_work_situation",
            {"target_title": "盤點", "changes": [{"field": "secret-field-value"}]},
            "changes[0]",
        ),
    ],
)
def test_argument_rejection_locates_the_public_field(
    name: str, arguments: dict[str, object], location: str
) -> None:
    result = rejected_arguments(name, arguments)

    assert set(result) == {"status", "code", "message", "next_action"}
    assert result["status"] == "rejected"
    assert result["code"] == "invalid_arguments"
    assert result["message"].startswith(f"{location} ")
    assert "ChangeBody" not in result["message"]
    assert "ChangeText" not in result["message"]
    assert "secret-field-value" not in json.dumps(result)


@pytest.mark.parametrize(
    ("name", "arguments", "location"),
    [
        (
            "read_work_situation",
            {"target_title": "盤點", "private-property": "private-value"},
            "<extra>",
        ),
        (
            "update_work_situation",
            {
                "target_title": "盤點",
                "changes": [
                    {
                        "field": "body",
                        "diff": "@@\n-原文\n+新文",
                        "private-property": "private-value",
                    }
                ],
            },
            "changes[0]",
        ),
    ],
)
def test_extra_argument_rejection_hides_the_untrusted_key_and_value(
    name: str, arguments: dict[str, object], location: str
) -> None:
    result = rejected_arguments(name, arguments)

    assert result["message"].startswith(f"{location} ")
    assert "private-property" not in json.dumps(result)
    assert "private-value" not in json.dumps(result)
    assert result["code"] == "invalid_arguments"


def test_duplicate_change_fields_keep_the_model_level_correction() -> None:
    result = rejected_arguments(
        "update_work_situation",
        {
            "target_title": "盤點",
            "changes": [
                {"field": "title", "value": "第一次"},
                {"field": "title", "value": "第二次"},
            ],
        },
    )

    assert result["code"] == "invalid_arguments"
    assert "參數" in result["message"]
    assert "每個變更欄位只列一次" in result["next_action"]


@pytest.mark.parametrize(
    ("body", "diff", "code", "reason", "explanation", "hunk"),
    [
        (
            "內部原文甲\n內部原文乙\n內部原文丙\n",
            "@@\n-內部原文甲\n+新正文甲\n@@\n-內部原文乙\n+新正文乙\n@@\n 內部原文丙\n",
            "invalid_patch",
            "hunk_without_edit_or_context",
            "每段至少要有一行新增或刪除",
            None,
        ),
        (
            "內部原文甲\n內部原文乙\n未知尾段丙\n",
            "@@\n-內部原文甲\n+新正文甲\n 內部原文乙\n*** End of File",
            "patch_context_not_found",
            "context_not_at_end",
            "不是正文的最後幾行",
            1,
        ),
        (
            "相同原文\n其他內容\n相同原文",
            "@@\n-相同原文\n+更新",
            "ambiguous_patch_context",
            "multiple_matches",
            "不只一處有這段文字",
            1,
        ),
        (
            "測" * 1001,
            "@@\n-測\n+試",
            "patch_limit_exceeded",
            "body_too_long",
            "這一篇現在的正文太長",
            None,
        ),
    ],
    ids=["third-hunk-has-no-edit", "early-section-is-not-eof", "ambiguous", "limit"],
)
def test_patch_rejection_preserves_safe_reason_and_location(
    body: str, diff: str, code: str, reason: str, explanation: str, hunk: int | None
) -> None:
    with pytest.raises(TextEditError) as rejected:
        apply_body_diff(body, diff, limits=EditLimits(1000, 1000, 10, 100000))
    error = rejected.value
    assert error.code == code
    assert error.reason == reason
    assert error.hunk_number == hunk

    output = str(model_rejection(error))
    result = json.loads(output)

    assert set(result) == {"status", "code", "message", "next_action"}
    assert result["status"] == "rejected"
    assert result["code"] == code
    assert explanation in result["message"]
    assert reason not in output
    if code == "ambiguous_patch_context":
        assert "1–1、3–3" in result["message"]
    if hunk is not None:
        assert f"第 {hunk} 段。" in result["message"]
    else:
        assert "第 " not in result["message"]
    if code == "patch_limit_exceeded":
        assert "保留原稿" in result["next_action"]
    else:
        repairs = {
            "invalid_patch": "改好這一處",
            "patch_context_not_found": "拿掉 *** End of File",
            "ambiguous_patch_context": "只對得到一處",
        }
        assert repairs[code] in result["next_action"]
    for line in body.splitlines():
        assert line not in output
    assert "新正文甲" not in output
    assert "新正文乙" not in output


def test_empty_trailing_hunk_explains_how_to_complete_the_edit() -> None:
    with pytest.raises(TextEditError) as rejected:
        apply_body_diff(
            "原文", "@@\n-原文\n+修訂\n@@", limits=EditLimits(1000, 1000, 10, 100000)
        )

    result = json.loads(str(model_rejection(rejected.value)))

    assert result == {
        "status": "rejected",
        "code": "invalid_patch",
        "message": "正文修改未採用。@@ 後面沒有任何要改的行。",
        "next_action": (
            "最後多了一行 @@，就拿掉再送出；"
            "還要改另一處，就在 @@ 後面寫出原文和要增刪的行。"
        ),
    }


@pytest.mark.parametrize(
    ("reason", "action"),
    [
        ("body_too_long", "保留原稿，不要重試"),
        ("patch_too_long", "分成幾次改"),
        ("too_many_hunks", "分成幾次改"),
        ("scan_too_large", "只留下分辨得出位置的那幾行"),
        ("revised_body_too_long", "合併重複的說法"),
    ],
)
def test_limit_feedback_targets_the_specific_size_constraint(
    reason: TextEditReason, action: str
) -> None:
    result = json.loads(
        str(model_rejection(TextEditError("patch_limit_exceeded", reason)))
    )

    assert result["code"] == "patch_limit_exceeded"
    assert action in result["next_action"]


def test_single_write_result_over_limit_leaves_capacity_to_the_app() -> None:
    with pytest.raises(ToolRejection) as rejected:
        bounded_output({"status": "created"}, limit=1, writing=True)

    result = json.loads(str(model_rejection(rejected.value)))
    assert result["code"] == "write_result_limit_exceeded"
    assert "只改一處還是不行，就保留原稿，不再重試" in result["next_action"]
