"""公開 JD 讀工具與模型可修正的定位拒絕。"""

import asyncio
import json
from typing import Annotated

from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool, ToolException
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model
from pydantic.v1 import ValidationError as ValidationErrorV1

from caliburn.bundles.job_description.citation_reading import read_citation_results
from caliburn.bundles.job_description.descriptions import (
    READ_JD_DESCRIPTION,
    READ_TARGET_FIELD,
    READ_VIEW_FIELD,
)
from caliburn.bundles.job_description.memory_citation_projection import (
    interview_targets,
)
from caliburn.bundles.job_description.projection import (
    ReadView,
    project_jd,
    reference_targets,
)
from caliburn.bundles.job_description.services import JD_QUERIES, JD_REFERENCES
from caliburn.bundles.job_description.state import JobDescriptionToolState
from caliburn.modules.agent.plugins.contracts import AgentContext
from caliburn.modules.model_references.contracts import (
    ModelReferenceError,
    ReferenceTarget,
)


def rejection(code: str, message: str, next_action: str) -> str:
    return json.dumps(
        {
            "status": "rejected",
            "code": code,
            "message": message,
            "next_action": next_action,
        },
        ensure_ascii=False,
    )


async def read_jd(
    view: Annotated[
        ReadView,
        Field(description=READ_VIEW_FIELD),
    ],
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
    read_ref: Annotated[
        str | None,
        Field(description=READ_TARGET_FIELD),
    ] = None,
) -> Command[object]:
    """依 view 讀取導覽、單項全文或整份 JD，並記下本次讀到的版本。"""
    if (view == "item") != (read_ref is not None):
        raise ToolException(
            rejection(
                "invalid_arguments",
                "view 和 read_ref 對不起來。",
                ("view 是 item 時，read_ref 填短碼；view 是 map 或 full 時，填 null。"),
            )
        )
    queries = runtime.context.services.require(JD_QUERIES)
    references = runtime.context.services.require(JD_REFERENCES)
    workspace_id = runtime.state["workspace_id"]
    snapshot = await asyncio.to_thread(
        queries.find_job_description_by_workspace, workspace_id=workspace_id
    )
    if snapshot is None:
        raise ToolException(
            rejection(
                "jd_not_found",
                "目前還沒有 JD 可以讀。",
                "先繼續訪談，並告訴員工 JD 目前還不能寫入。",
            )
        )
    target = None
    targets = reference_targets(snapshot)
    try:
        if read_ref is not None:
            resolved = await asyncio.to_thread(
                references.resolve_refs, workspace_id, (read_ref,)
            )
            target = resolved[read_ref]
            if target.resource_kind == "message" or target not in targets:
                raise ToolException(
                    rejection(
                        "target_not_found",
                        "目前的 JD 沒有這個項目。",
                        "用 read_jd（view 填 map）看現有的項目，再選短碼。",
                    )
                )
        citation_results = await asyncio.to_thread(
            read_citation_results,
            snapshot,
            services=runtime.context.services,
            published_version=runtime.state.get("memory_published_version"),
        )
        if target is not None and target.resource_kind == "citation":
            source = citation_results[target.resource_id].source
            if (
                source.interview is not None
                and source.interview.reply_to_message_id is not None
            ):
                targets += (
                    ReferenceTarget("message", source.interview.reply_to_message_id),
                )
            if source.memory is not None:
                targets += interview_targets(source.memory)
        mapped = await asyncio.to_thread(
            references.get_or_create_refs, workspace_id, targets
        )
    except ModelReferenceError as error:
        raise ToolException(
            rejection(
                "target_not_found",
                "找不到這個短碼。",
                "用 read_jd（view 填 map）取得短碼，照原樣填。",
            )
        ) from error
    projected = project_jd(
        snapshot,
        mapped,
        view=view,
        target=target,
        citation_results=citation_results,
        include_source_context=True,
    )
    assert runtime.tool_call_id is not None
    return Command(
        update={
            "jd_version": snapshot.version,
            "messages": [
                ToolMessage(
                    content=json.dumps(projected, ensure_ascii=False),
                    tool_call_id=runtime.tool_call_id,
                )
            ],
        }
    )


def _validation_error(error: ValidationError | ValidationErrorV1) -> str:
    return rejection(
        "invalid_arguments",
        "參數格式不對。",
        ("view 填 map、item 或 full；是 item 時，read_ref 填短碼，其他時候填 null。"),
    )


def create_read_tool() -> StructuredTool:
    tool = StructuredTool.from_function(
        coroutine=read_jd,
        description=READ_JD_DESCRIPTION,
        handle_tool_error=True,
        handle_validation_error=_validation_error,
    )
    schema = tool.get_input_schema()
    assert issubclass(schema, BaseModel)
    tool.args_schema = create_model(
        schema.__name__, __base__=schema, __config__=ConfigDict(extra="forbid")
    )
    return tool
