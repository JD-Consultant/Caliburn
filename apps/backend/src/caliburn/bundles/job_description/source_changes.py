"""只讀既存 JD 引用的 Memory 固定來源差異。"""

import asyncio
import json
from typing import Annotated, Literal

from langchain_core.tools import StructuredTool, ToolException
from langgraph.prebuilt import ToolRuntime
from pydantic import BaseModel, ConfigDict, Field, create_model

from caliburn.bundles.job_description.descriptions import (
    CHANGED_CITATION_FIELD,
    READ_JD_CHANGES_DESCRIPTION,
    SOURCE_QUERY_FIELD,
)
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
        description=CHANGED_CITATION_FIELD,
    )


async def read_jd_changes(
    query: Annotated[SourceChangesQuery, Field(description=SOURCE_QUERY_FIELD)],
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
) -> str:
    """比較引用固定的舊版與本輪發布版；只讀來源，不核對引用。"""
    jd_id = runtime.state["jd_id"]
    published_version = runtime.state.get("memory_published_version")
    if jd_id is None or published_version is None:
        raise ToolException(
            rejection(
                "source_not_available",
                "這一輪沒有工作記憶可以比較。",
                ("改讀這筆引用現在的來源和訪談原話，再判斷它支不支持 JD 的文字。"),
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
                    "這個編號不是引用。",
                    ("用 read_jd 讀那個項目，從它的 supporting_sources 選引用編號。"),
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
                "這筆引用不能比較：找不到，或它引用的不是工作記憶。",
                (
                    "用 read_jd 讀那個項目，選來源是工作記憶的引用編號；來源"
                    "是訪談原話的，用 read_interview 讀。"
                ),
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
        description=READ_JD_CHANGES_DESCRIPTION,
        handle_tool_error=True,
        handle_validation_error=lambda error: rejection(
            "invalid_arguments",
            "參數格式不對。",
            "query 只填 kind（固定是 source）和 citation_ref。",
        ),
    )
    schema = tool.get_input_schema()
    assert issubclass(schema, BaseModel)
    tool.args_schema = create_model(
        schema.__name__, __base__=schema, __config__=ConfigDict(extra="forbid")
    )
    return tool
