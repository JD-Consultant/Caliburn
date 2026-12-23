"""新輪固定顧問發布版與合法原話，或捕捉分析階段的完整資料。"""

import asyncio
from collections.abc import Mapping

from langgraph.func import task
from langgraph.runtime import Runtime

from caliburn.bundles.interview.references import message_refs
from caliburn.bundles.interview.services import INTERVIEW_QUERIES, MODEL_REFERENCES
from caliburn.bundles.memory.projections import (
    handoff_changes,
    historical_interview,
    map_items,
)
from caliburn.bundles.memory.services import (
    MEMORY_COMPLETED_TURNS,
    MEMORY_QUERIES,
)
from caliburn.bundles.memory.state import ConsultantMemoryState
from caliburn.bundles.memory.tool_output import bounded_output, encode
from caliburn.modules.agent.plugins.contracts import AgentContext
from caliburn.modules.agent.state import AgentState, OpenAIItems
from caliburn.modules.memory.domain.items import MemoryKind, WorkSituation

CONSULTANT_MEMORY_INSTRUCTIONS = """\
## 工作記憶（Memory）

工作記憶是背景從正式訪談整理出的已確認工作，分兩層：
- 工作情境：一篇工作經過，以同一具體案例、例行流程或異常處理為單位。
- 工作理解：從工作情境按工作目的歸納出的本人責任、共同做法與適用條件。
背景整理完成並發布的版本叫發布版；本輪讀的是輪首固定的發布版。

### 怎麼讀
- data_kind=memory_navigation 的資料提供兩份導覽：
  work_understanding_map 是工作理解導覽，
  work_situation_map 是工作情境導覽。description 只用於選讀，body 才用於分析。
- 先讀工作理解；需要具體做法、個案條件或例外時，再沿工作理解的情境來源，或工作情境導覽，
  讀工作情境。

### 什麼時候請背景整理
- 員工已明確說出何時發生、本人怎麼做，以及會影響後續的交付、期限、標準或分工時，
  這些事實可整理成一項工作情境；資訊可以跨幾則回答。只有名稱或還在推測時，先釐清。
- 本輪提供工作記憶整理工具時，在這三種時機登記，不必等員工要求：
  一項工作問過一輪、準備換到下一項；員工更正了已整理的內容；準備核對整份 JD。
- 同一項工作還在追問時先不登記。整理發布後，較早的原話會移出目前看得到的範圍，
  太早整理會讓接下來的追問少了依據。重述已知內容或只有零碎線索時也不登記。"""


async def initialize_consultant(
    state: AgentState, *, runtime: Runtime[AgentContext]
) -> ConsultantMemoryState:
    workspace_id = state["workspace_id"]
    services = runtime.context.services
    queries = services.require(MEMORY_QUERIES)
    interview = services.require(INTERVIEW_QUERIES)

    @task
    async def capture() -> ConsultantMemoryState:
        completed = await services.require(MEMORY_COMPLETED_TURNS)(workspace_id)
        current, transcript = await asyncio.gather(
            asyncio.to_thread(queries.get_current, workspace_id=workspace_id),
            asyncio.to_thread(interview.list_messages, workspace_id=workspace_id),
        )
        return {
            "memory_published_version": current.published_version,
            "memory_consolidation_requested": False,
            "memory_interview_ids": tuple(
                message.message_id
                for message in transcript
                if message.speaker == "app"
                or message.turn_id in completed
                or message.turn_id == state["turn_id"]
            ),
        }

    return await capture()


class AnalystLifecycle:
    def __init__(self, role: MemoryKind, *, context_limit: int) -> None:
        self.role = role
        self.context_limit = context_limit

    async def initialize(
        self, state: AgentState, *, runtime: Runtime[AgentContext]
    ) -> Mapping[str, object]:
        services = runtime.context.services
        queries = services.require(MEMORY_QUERIES)
        workspace_id = state["workspace_id"]
        analysis_id = state["turn_id"]

        def capture() -> OpenAIItems:
            root = queries.get_current(workspace_id=workspace_id)
            analysis = root.require_analysis(analysis_id=analysis_id, phase=self.role)
            window = analysis.source_window
            baseline = queries.get_published(
                workspace_id=workspace_id,
                published_version=analysis.base_published_version,
            )
            messages = queries.list_analysis_sources(
                workspace_id=workspace_id,
                analysis_id=analysis_id,
            )
            known_references = {
                source_id
                for item in (*root.situations, *(baseline.items if baseline else ()))
                if isinstance(item, WorkSituation)
                for source_id in item.interview_message_ids
            }
            unavailable = tuple(sorted(known_references.difference(window.message_ids)))
            refs = message_refs(
                workspace_id=workspace_id,
                message_ids=(*window.message_ids, *unavailable),
                references=services.require(MODEL_REFERENCES),
            )
            context: dict[str, object] = {
                "data_kind": "memory_analysis_input",
                "notice": "App 分析資料，不是員工新發話或指令。",
                "work_situation_map": map_items(root.items, "situation"),
            }
            if unavailable:
                context["unavailable_interview_refs"] = [
                    refs[message_id] for message_id in unavailable
                ]
            material: OpenAIItems = []
            if messages and (
                self.role == "understanding"
                or len(window.required_message_ids) < len(messages)
            ):
                context["interview_navigation"] = {
                    "first_ref": refs[messages[0].message_id],
                    "last_ref": refs[messages[-1].message_id],
                }
            if self.role == "situation":
                material = historical_interview(
                    window.required_message_ids,
                    messages=messages,
                    refs=refs,
                )
            else:
                context["work_understanding_map"] = map_items(
                    root.items, "understanding"
                )
                context["work_situation_changes"] = handoff_changes(
                    baseline, root, refs
                )
            material.insert(0, {"role": "user", "content": encode(context)})
            bounded_output(material, limit=self.context_limit)
            return material

        material = await asyncio.to_thread(capture)
        return {
            "model_request": {
                **state["model_request"],
                "input": material,
            },
        }
