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
        Field(
            description="map：JD 導覽（短碼、名稱、所屬職責、任務與知識技能的連結），"
            "找項目位置時用；"
            "item：一個項目的全文（任務含工作產出與行為指標），或一筆引用的來源原件；"
            "full：整份 JD，整份核對時用。"
        ),
    ],
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
    read_ref: Annotated[
        str | None,
        Field(
            description="view=item 時必填：填已提供的 JD 短碼，"
            "或填 supporting_sources 的 citation_ref 以讀來源原件；"
            "view=map 或 full 時填 null。"
        ),
    ] = None,
) -> Command[object]:
    """讀取目前的 JD；目前看得到的導覽不夠時才用，只讀會影響本次修改或核對的部分。

    回傳這次查詢的 JD 版本與內容；
    工作記憶引用的來源原件可往下看到固定發布版的情境與訪談原話。
    「找不到項目」和「JD 是空的」會分開說明。正文裡的短碼和代號，照原樣使用。
    """
    if (view == "item") != (read_ref is not None):
        raise ToolException(
            rejection(
                "invalid_arguments",
                "view 與 read_ref 不匹配。",
                "item 必須提供短碼 read_ref；map/full 的 read_ref 填 null。",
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
                "此職務檔案尚無 JD。",
                "請先在職務檔案中建立 JD，再讀取。",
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
                        "指定項目不存在於目前 JD。",
                        "以 read_jd map 取得目前可用項目。",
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
                "指定短碼在此職務檔案不可用。",
                "以 read_jd map 取得短碼，不要填 UUID 或猜名稱。",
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
        "讀取參數不符合格式。",
        "view 使用 map/item/full；item 的 read_ref 填短碼，map/full 填 null。",
    )


def create_read_tool() -> StructuredTool:
    tool = StructuredTool.from_function(
        coroutine=read_jd,
        handle_tool_error=True,
        handle_validation_error=_validation_error,
    )
    schema = tool.get_input_schema()
    assert issubclass(schema, BaseModel)
    tool.args_schema = create_model(
        schema.__name__, __base__=schema, __config__=ConfigDict(extra="forbid")
    )
    return tool
