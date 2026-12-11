"""只讀既存 JD 引用的 Memory 固定來源差異。"""

import asyncio
import json
from typing import Literal

from langchain_core.tools import StructuredTool, ToolException
from langgraph.prebuilt import ToolRuntime
from pydantic import BaseModel, ConfigDict, Field, create_model

from caliburn.bundles.job_description.memory_citation_projection import (
    interview_targets,
    project_memory_content,
)
from caliburn.bundles.job_description.reading import rejection
from caliburn.bundles.job_description.services import (
    JD_MEMORY_QUERIES,
    JD_QUERIES,
    JD_REFERENCES,
)
from caliburn.bundles.job_description.state import JobDescriptionToolState
from caliburn.modules.agent.plugins.contracts import AgentContext
from caliburn.modules.job_description.application.citations import (
    compare_citation_source,
)
from caliburn.modules.job_description.application.errors import (
    CitationNotFoundError,
    InvalidCitationSourceError,
)
from caliburn.modules.model_references.contracts import ModelReferenceError


class SourceChangesQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["source"]
    citation_ref: str = Field(
        pattern=r"^citation_[1-9][0-9]*$",
        description="目前 JD supporting_sources 中的 Memory citation_ref。",
    )


async def read_jd_changes(
    query: SourceChangesQuery,
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
) -> str:
    """比較 JD 上一筆「工作記憶引用」：固定的舊版，和本輪發布版，
    回傳兩邊的正文與來源鏈。

    何時用：引用顯示 source_changed=true，或需要重新核對引用時，用它看來源改了什麼，
    再決定要更正內容、調整引用，還是確認引用仍然成立。
    query 只傳 kind=source 與 citation_ref（取自 read_jd 讀到的 supporting_sources）。
    若發布版刪除了同一個物件，會明示並保留舊標題；不會用同名的新項目代替。
    本工具只讀來源的差異；人工修改 JD 的差異由本輪資料區塊提供。讀取本身不會核對引用。
    """
    jd_id = runtime.state["jd_id"]
    published_version = runtime.state.get("memory_published_version")
    if jd_id is None or published_version is None:
        raise ToolException(
            rejection(
                "source_not_available",
                "本輪沒有固定 Memory 比較版。",
                "使用目前可讀材料；不要自行指定版本。",
            )
        )
    workspace_id = runtime.state["workspace_id"]
    references = runtime.context.services.require(JD_REFERENCES)
    try:
        resolved = await asyncio.to_thread(
            references.resolve_refs, workspace_id, (query.citation_ref,)
        )
        target = resolved[query.citation_ref]
        if target.resource_kind != "citation":
            raise ToolException(
                rejection(
                    "target_not_found",
                    "此短碼不是 JD 引用。",
                    "先讀取 JD 的 supporting_sources。",
                )
            )
        comparison = await asyncio.to_thread(
            compare_citation_source,
            workspace_id=workspace_id,
            job_description_id=jd_id,
            citation_id=target.resource_id,
            published_version=published_version,
            queries=runtime.context.services.require(JD_QUERIES),
            memory_queries=runtime.context.services.require(JD_MEMORY_QUERIES),
        )
    except (
        ModelReferenceError,
        CitationNotFoundError,
        InvalidCitationSourceError,
    ) as error:
        raise ToolException(
            rejection(
                "source_not_available",
                "此引用不可作 Memory 來源比較。",
                "讀取目前 JD，選擇其中的 Memory citation_ref。",
            )
        ) from error
    targets = interview_targets(comparison.before)
    if comparison.after is not None:
        targets += interview_targets(comparison.after)
    mapped = await asyncio.to_thread(
        references.get_or_create_refs, workspace_id, targets
    )

    return json.dumps(
        {
            "kind": "source",
            "citation_ref": query.citation_ref,
            "source_changed": comparison.source_changed,
            "before": project_memory_content(comparison.before, mapped),
            "after": project_memory_content(comparison.after, mapped)
            if comparison.after is not None
            else None,
        },
        ensure_ascii=False,
    )


def create_source_changes_tool() -> StructuredTool:
    tool = StructuredTool.from_function(
        coroutine=read_jd_changes,
        handle_tool_error=True,
        handle_validation_error=lambda error: rejection(
            "invalid_arguments",
            "來源查詢格式不符。",
            "query 只傳 kind=source 與 citation_ref。",
        ),
    )
    schema = tool.get_input_schema()
    assert issubclass(schema, BaseModel)
    tool.args_schema = create_model(
        schema.__name__, __base__=schema, __config__=ConfigDict(extra="forbid")
    )
    return tool
