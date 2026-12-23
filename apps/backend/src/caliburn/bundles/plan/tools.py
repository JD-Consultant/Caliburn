"""模型參數與可修正拒絕；版本及 Workspace 只從可信 Runtime 取得。"""

import asyncio
import json
from typing import Annotated, TypedDict

from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool, ToolException
from langgraph.func import task
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model
from pydantic.v1 import ValidationError as ValidationErrorV1

from caliburn.bundles.plan.descriptions import (
    EDIT_PLAN_DESCRIPTION,
    PLAN_DIFF_DESCRIPTION,
    READ_PLAN_DESCRIPTION,
)
from caliburn.bundles.plan.edit_rejections import describe_edit_rejection
from caliburn.bundles.plan.services import PLAN_QUERIES, PLAN_UOW_FACTORY
from caliburn.bundles.plan.state import PlanToolState
from caliburn.modules.agent.plugins.contracts import AgentContext
from caliburn.modules.plan.application.errors import PlanConcurrencyError
from caliburn.modules.plan.application.plans import patch_plan
from caliburn.modules.plan.domain.errors import BodyEditError, InvalidPlanTextError


class _SavedEdit(TypedDict):
    version: int
    content: str


def _rejection(code: str, message: str, next_action: str) -> str:
    return json.dumps(
        {
            "status": "rejected",
            "code": code,
            "message": message,
            "next_action": next_action,
        },
        ensure_ascii=False,
    )


def _result(content: str, *, version: int, call_id: str | None) -> Command[object]:
    assert call_id is not None
    return Command(
        update={
            "plan_version": version,
            "messages": [ToolMessage(content=content, tool_call_id=call_id)],
        }
    )


async def read_interview_plan(
    runtime: ToolRuntime[AgentContext, PlanToolState],
) -> Command[object]:
    """讀目前正文並記下版本，供後續修改核對。"""
    queries = runtime.context.services.require(PLAN_QUERIES)
    plan = await asyncio.to_thread(
        queries.get_current, workspace_id=runtime.state["workspace_id"]
    )
    assert plan.version is not None
    return _result(
        json.dumps({"plan": plan.body}, ensure_ascii=False),
        version=plan.version,
        call_id=runtime.tool_call_id,
    )


async def edit_interview_plan(
    diff: Annotated[
        str,
        Field(
            strict=True,
            min_length=1,
            max_length=16_000,
            description=PLAN_DIFF_DESCRIPTION,
        ),
    ],
    runtime: ToolRuntime[AgentContext, PlanToolState],
) -> Command[object]:
    """以已讀版本為底稿套用 V4A；版本已變或任一段不合就整次不寫。"""
    expected_version = runtime.state["plan_version"]
    if expected_version is None:
        raise ToolException(
            _rejection(
                "source_not_available",
                "這一輪還沒讀到工作計畫，不能修改。",
                "先用 read_interview_plan 讀取，再修改。",
            )
        )
    uow_factory = runtime.context.services.require(PLAN_UOW_FACTORY)

    @task
    def save_plan() -> _SavedEdit:
        result = patch_plan(
            workspace_id=runtime.state["workspace_id"],
            expected_version=expected_version,
            diff=diff,
            uow_factory=uow_factory,
        )
        assert result.plan.version is not None
        output = (
            {"status": "updated", "diff": result.diff}
            if result.changed
            else {"status": "unchanged"}
        )
        return {
            "version": result.plan.version,
            "content": json.dumps(output, ensure_ascii=False),
        }

    try:
        saved = await save_plan()
    except PlanConcurrencyError as error:
        raise ToolException(
            _rejection(
                "target_stale",
                "工作計畫在你讀過之後變了，這次沒有寫入。",
                ("用 read_interview_plan 重讀，再照現在的內容修改；一次送一個修改。"),
            )
        ) from error
    except BodyEditError as error:
        message, repair = describe_edit_rejection(error.reason)
        if error.hunk_number is not None:
            place = f"第 {error.hunk_number} 段"
            if error.source_line_number is not None:
                place += f"第 {error.source_line_number} 行（+ 開頭的不算）"
            message = f"{place}：{message}"
        if error.candidates:
            locations = "、".join(
                f"{match.start_line}–{match.end_line}" for match in error.candidates[:3]
            )
            message += f"位置在第 {locations} 行。"
        raise ToolException(_rejection(error.code, message, repair)) from error
    except InvalidPlanTextError as error:
        raise ToolException(
            _rejection(
                "invalid_patch",
                "diff 裡有無法保存的特殊字元。",
                "拿掉特殊控制字元，其他文字不變，再送出。",
            )
        ) from error
    return _result(
        saved["content"], version=saved["version"], call_id=runtime.tool_call_id
    )


def _validation_error(error: ValidationError | ValidationErrorV1) -> str:
    return _rejection(
        "invalid_arguments",
        "參數格式不對。",
        ("read_interview_plan 傳 {}；edit_interview_plan 只填 diff，1–16,000 字元。"),
    )


def create_plan_tools() -> tuple[StructuredTool, ...]:
    tools = []
    for handler, description in (
        (read_interview_plan, READ_PLAN_DESCRIPTION),
        (edit_interview_plan, EDIT_PLAN_DESCRIPTION),
    ):
        tool = StructuredTool.from_function(
            coroutine=handler,
            description=description,
            handle_tool_error=True,
            handle_validation_error=_validation_error,
        )
        schema = tool.get_input_schema()
        assert issubclass(schema, BaseModel)
        tool.args_schema = create_model(
            schema.__name__,
            __base__=schema,
            __config__=ConfigDict(extra="forbid"),
        )
        tools.append(tool)
    return tuple(tools)
