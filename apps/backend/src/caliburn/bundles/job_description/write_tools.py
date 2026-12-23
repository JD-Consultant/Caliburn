"""六個內容寫工具；LangGraph 保存業務結果後，才配置並呈現模型定位。"""

import asyncio
import json
from collections.abc import Callable, Mapping, Sequence
from typing import Annotated, Literal, TypedDict
from uuid import UUID

from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool, ToolException
from langgraph.func import task
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model
from pydantic.v1 import ValidationError as ValidationErrorV1

from caliburn.bundles.job_description import write_inputs as wire
from caliburn.bundles.job_description import writing
from caliburn.bundles.job_description.projection import reference_targets
from caliburn.bundles.job_description.services import (
    JD_MEMORY_QUERIES,
    JD_QUERIES,
    JD_REFERENCES,
    JD_UOW_FACTORY,
)
from caliburn.bundles.job_description.state import JobDescriptionToolState
from caliburn.modules.agent.plugins.contracts import AgentContext
from caliburn.modules.job_description.application import errors as application
from caliburn.modules.job_description.application.job_description_results import (
    JobDescriptionResult,
)
from caliburn.modules.job_description.domain import errors as domain
from caliburn.modules.model_references.contracts import (
    ModelReferenceError,
    ReferenceTarget,
    ResourceKind,
)


class _CreatedReference(TypedDict):
    kind: ResourceKind
    id: str


class _SavedWrite(TypedDict):
    version: int
    status: str
    created: list[_CreatedReference]
    detached_task_count: int
    unlinked_task_count: int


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


_INVALID_INPUT = (
    domain.InvalidCitationError,
    application.InvalidJobDescriptionInputError,
    domain.InvalidTextError,
    domain.InvalidCompetencyLevelError,
    domain.InvalidCollaborationNameError,
    domain.InvalidTaskOrderError,
    domain.InvalidDefinitionOrderError,
    domain.InvalidJobDescriptionRecordOrderError,
)
_INVALID_TARGET = (
    application.InvalidTaskReferenceError,
    application.JobDescriptionNotFoundError,
    application.TaskNotFoundError,
    application.DutyNotFoundError,
    application.KnowledgeNotFoundError,
    application.SkillNotFoundError,
    domain.InvalidTaskReferenceError,
    domain.TaskOutcomeNotFoundError,
    domain.TaskRequirementNotFoundError,
    domain.CollaborationNotFoundError,
    domain.JobConditionNotFoundError,
)


async def _execute(
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
    *,
    operation: Callable[[writing.WriteContext], JobDescriptionResult],
    reference_paths: Mapping[str, tuple[str, ...]] | None = None,
    effect: Literal["created", "updated", "moved", "deleted"],
    created_kinds: Sequence[ResourceKind] = (),
    memory_sources: bool = False,
) -> Command[object]:
    job_description_id = runtime.state["jd_id"]
    expected_version = runtime.state["jd_version"]
    if job_description_id is None or expected_version is None:
        raise ToolException(
            _rejection(
                "source_not_available",
                "尚未提供可供修改的 JD。",
                "先呼叫 read_jd 讀取目前 JD。",
            )
        )
    workspace_id = runtime.state["workspace_id"]
    references = runtime.context.services.require(JD_REFERENCES)
    reference_paths = reference_paths or {}

    @task
    def save_content() -> _SavedWrite:
        context = writing.load_write_context(
            workspace_id=workspace_id,
            job_description_id=job_description_id,
            expected_version=expected_version,
            turn_id=runtime.state["turn_id"],
            queries=runtime.context.services.require(JD_QUERIES),
            references=references,
            uow_factory=runtime.context.services.require(JD_UOW_FACTORY),
            refs=tuple(reference_paths),
            memory_published_version=runtime.state.get("memory_published_version"),
            memory_queries=runtime.context.services.require(JD_MEMORY_QUERIES)
            if memory_sources
            and runtime.state.get("memory_published_version") is not None
            else None,
        )
        result = operation(context)
        previous = set(reference_targets(context.snapshot))
        added = [
            target
            for target in reference_targets(result)
            if target not in previous
            and target.resource_kind not in ("message", "occupation")
        ]
        ordered: list[ReferenceTarget] = []
        for kind in created_kinds:
            target = next(
                (target for target in added if target.resource_kind == kind), None
            )
            if target is not None:
                ordered.append(target)
                added.remove(target)
        ordered.extend(added)
        old_tasks = {task.id: task for task in context.snapshot.tasks}
        return {
            "version": result.version,
            "status": effect if result.version != expected_version else "unchanged",
            "created": [
                {"kind": target.resource_kind, "id": str(target.resource_id)}
                for target in ordered
            ],
            "detached_task_count": sum(
                1
                for task in result.tasks
                if task.id in old_tasks
                and old_tasks[task.id].duty_id is not None
                and task.duty_id is None
            ),
            "unlinked_task_count": sum(
                1
                for task in result.tasks
                if task.id in old_tasks
                and (
                    set(old_tasks[task.id].knowledge_ids) - set(task.knowledge_ids)
                    or set(old_tasks[task.id].skill_ids) - set(task.skill_ids)
                )
            ),
        }

    try:
        saved = await save_content()
    except application.JobDescriptionConcurrencyError as error:
        raise ToolException(
            _rejection(
                "target_stale",
                "JD 已變動或本次並行修改遭拒絕。",
                "呼叫 read_jd 重新讀取，再依目前內容決定修改。",
            )
        ) from error
    except (
        application.JobDescriptionNameConflictError,
        domain.DuplicateNameError,
    ) as error:
        raise ToolException(
            _rejection(
                "name_conflict",
                "同種類已有相同名稱。",
                "讀取 JD 核對既有項目；修改既有項目或選擇正確名稱。",
            )
        ) from error
    except application.InvalidCitationSourceError as error:
        raise ToolException(
            _rejection(
                "source_not_available",
                "來源不在本輪可引用的有效範圍。",
                "核對已讀訪談短碼或本輪固定 Memory 的完整標題；"
                "不要改用未讀或無關來源。",
            )
        ) from error
    except application.CitationNotFoundError as error:
        raise ToolException(
            _rejection(
                "target_not_found",
                "引用不屬於此目標。",
                "讀取此目標的引用並使用提供的 citation_ref。",
            )
        ) from error
    except ModelReferenceError as error:
        locations = reference_paths.get(error.reference)
        if locations is None:
            raise
        next_action = (
            "核對已讀訪談或本輪原話提供的 ref，原樣填入 message_ref；"
            "沒有可用來源時先釐清，不猜碼或引用無關材料。"
            if any(location.endswith(".message_ref") for location in locations)
            else "呼叫 read_jd map 取得目前 JD 短碼，再核對目標與所屬範圍。"
        )
        raise ToolException(
            _rejection(
                "target_not_found",
                f"{'、'.join(locations)} 的短碼 {error.reference} 在此職務檔案不可用。",
                next_action,
            )
        ) from error
    except writing.ReferenceKindError as error:
        locations = reference_paths.get(error.reference)
        if locations is None:
            raise
        raise ToolException(
            _rejection(
                "target_not_found",
                f"短碼 {error.reference} 種類不適用此操作；"
                f"此碼出現於 {'、'.join(locations)}。",
                "呼叫 read_jd map，使用其中種類為 "
                f"{'、'.join(error.allowed_kinds)} 的短碼。",
            )
        ) from error
    except _INVALID_TARGET as error:
        raise ToolException(
            _rejection(
                "target_not_found",
                "指定短碼、種類或所屬範圍不適用此操作。",
                "讀取 JD 並使用其中的目標及同集合定位；不要猜碼或使用 UUID。",
            )
        ) from error
    except writing.RevisionFieldError as error:
        if error.reason == "unsupported_field":
            message = f"{error.location}：欄位 {error.field} 不適用此目標。"
            next_action = (
                f"此目標的欄位為 {'、'.join(error.allowed_fields)}；"
                "set_field 設定文字，clear_field 只清空工具允許的可空欄位。"
            )
        else:
            message = f"{error.location}：欄位 {error.field} 重複修改。"
            next_action = "同一欄位只能修改一次；保留一個設定或清空動作後再送出。"
        raise ToolException(
            _rejection("invalid_arguments", message, next_action)
        ) from error
    except domain.InvalidNameError as error:
        raise ToolException(
            _rejection(
                "invalid_arguments",
                "條目名稱不符合長度規則。",
                "名稱去除頭尾空白後須有內容，且不可超過 255 字元；縮短名稱後再送出。",
            )
        ) from error
    except _INVALID_INPUT as error:
        raise ToolException(
            _rejection(
                "invalid_arguments",
                "本次修改不符合欄位、排序或組合規則。",
                "核對適用欄位、必要文字及同集合錨點；同欄或同一目標不可重複或矛盾修改。",
            )
        ) from error

    # 映射與業務是不同交易。此處失敗必須向外傳遞；重入可重用已保存 Task 結果。
    targets = tuple(
        ReferenceTarget(item["kind"], UUID(item["id"])) for item in saved["created"]
    )
    assigned = await asyncio.to_thread(
        references.get_or_create_refs, workspace_id, targets
    )
    output: dict[str, object] = {"status": saved["status"]}
    if targets:
        created_refs = [assigned[target] for target in targets]
        if effect == "created":
            output["read_ref"] = created_refs[0]
            if len(created_refs) > 1:
                output["created_refs"] = created_refs[1:]
        else:
            output["created_refs"] = created_refs
    if saved["detached_task_count"]:
        output["detached_task_count"] = saved["detached_task_count"]
    if saved["unlinked_task_count"]:
        output["unlinked_task_count"] = saved["unlinked_task_count"]
    assert runtime.tool_call_id is not None
    return Command(
        update={
            "jd_version": saved["version"],
            "messages": [
                ToolMessage(
                    content=json.dumps(output, ensure_ascii=False),
                    tool_call_id=runtime.tool_call_id,
                )
            ],
        }
    )


async def create_jd_task(
    name: Annotated[wire.Text, Field(description="可辨認此項工作的簡明名稱。")],
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
    parent_read_ref: Annotated[
        wire.ReadRef | None, Field(description="所屬職責的已讀短碼；null 表示未分類。")
    ] = None,
    description: Annotated[
        wire.Text | None,
        Field(description="任務說明（寫法見 JD 指引的「任務」）；不需補述時填 null。"),
    ] = None,
    competency_level: Annotated[
        wire.Level | None,
        Field(description="這項任務的職能級別 1 到 6；依據不足填 null。"),
    ] = None,
    outcomes: Annotated[
        tuple[wire.OutcomeDetail, ...],
        Field(
            max_length=64,
            description="這項任務的工作產出，一筆一項（定義見 JD 指引）；"
            "沒有可交付物時填 []。",
        ),
    ] = (),
    requirements: Annotated[
        tuple[wire.RequirementDetail, ...],
        Field(
            max_length=64,
            description="這項任務的行為指標，一筆一條（定義見 JD 指引）；"
            "不把單次做法升為固定標準。與工作產出分列、不逐項配對；無已知標準填 []。",
        ),
    ] = (),
    required_knowledge: Annotated[
        tuple[wire.Capability, ...],
        Field(
            max_length=64,
            description="這項任務需要的知識：kind=existing 沿用已讀定義，"
            "kind=new 新建；無已知項目填 []。",
        ),
    ] = (),
    required_skills: Annotated[
        tuple[wire.Capability, ...],
        Field(
            max_length=64,
            description="這項任務需要的技能：kind=existing 沿用已讀定義，"
            "kind=new 新建；無已知項目填 []。",
        ),
    ] = (),
    supporting_sources: Annotated[
        tuple[wire.Source, ...],
        Field(
            max_length=64,
            description="支持本任務內容的來源（範圍見 JD 指引的「引用」）；"
            "無來源填 []。",
        ),
    ] = (),
) -> Command[object]:
    """建立一個任務，並可同時帶入它的工作產出、行為指標，以及連結既有或新建的知識、技能。
    任一項失敗，整次都不寫入。

    何時用：已確認由本人負責的工作，JD 還沒有對應任務時。已知的欄位一次帶入，
    不分次補；只知道工作名稱時，先用員工的說法建立，其他欄位填 null 或 []。
    何時不用：已有對應任務時，改用 revise_jd_item 補寫。
    成功回傳 created、任務的 read_ref，以及新建的工作產出、行為指標、知識、
    技能的 created_refs。
    """
    kinds: list[ResourceKind] = ["task"]
    kinds.extend("outcome" for _ in outcomes)
    kinds.extend("requirement" for _ in requirements)
    kinds.extend(
        "knowledge"
        for item in required_knowledge
        if isinstance(item, wire.NewCapability)
    )
    kinds.extend(
        "skill" for item in required_skills if isinstance(item, wire.NewCapability)
    )
    return await _execute(
        runtime,
        effect="created",
        created_kinds=kinds,
        reference_paths=writing.collect_reference_paths(
            parent_read_ref=parent_read_ref,
            required_knowledge=required_knowledge,
            required_skills=required_skills,
            supporting_sources=supporting_sources,
        ),
        memory_sources=writing.needs_memory(supporting_sources),
        operation=lambda context: writing.create_task(
            context,
            name=name,
            description=description,
            parent_read_ref=parent_read_ref,
            competency_level=competency_level,
            outcomes=outcomes,
            requirements=requirements,
            required_knowledge=required_knowledge,
            required_skills=required_skills,
            supporting_sources=supporting_sources,
        ),
    )


async def create_jd_item(
    item: wire.NewItem, runtime: ToolRuntime[AgentContext, JobDescriptionToolState]
) -> Command[object]:
    """建立一個職責、知識、技能、協作或工作條件；成功回傳 created 與新項目的 read_ref。

    kind=duty 建立職責；kind=knowledge 或 skill 建立知識或技能；
    kind=collaboration 寫入「協作」；kind=condition 寫入「工作條件」。
    新建的知識或技能若有任務要用，
    之後再對該任務建立連結（revise_jd_item 的 set_capability）。
    要建立任務，請用 create_jd_task，不要用本工具。
    來源只能用已讀而且有效的訪談，或本輪固定的已發布工作記憶。
    """
    return await _execute(
        runtime,
        effect="created",
        reference_paths=writing.collect_reference_paths(item=item),
        memory_sources=writing.needs_memory([item]),
        operation=lambda context: writing.create_item(context, item),
    )


async def revise_jd_profile(
    changes: wire.ProfileChanges,
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
) -> Command[object]:
    """一次修改基本資料（職稱、單位、直屬主管、職務目的）和基準級別。沒列出的欄位保持不變。

    set_field 設定文字；clear_field 清空；基準級別填 1 到 6，或填 null 表示清空。
    同一個欄位在同一次只能改一次。全部成立才寫入，否則整次不寫；
    成功回傳 updated 或 unchanged。
    add_source、remove_source、confirm_reference_alignment 處理的是「整組基本資料」
    的引用。
    確認引用前，須先核對目前內容是否仍被來源支持；來源是工作記憶時，確認後會保留原來的引用物件，
    並改為對齊本輪固定的發布版。
    """
    return await _execute(
        runtime,
        effect="updated",
        reference_paths=writing.collect_reference_paths(changes=changes),
        memory_sources=writing.needs_memory(changes),
        operation=lambda context: writing.revise_profile(context, changes),
    )


async def revise_jd_item(
    read_ref: wire.ReadRef,
    changes: wire.ItemChanges,
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
) -> Command[object]:
    """一次修改同一個項目。changes 裡有任何一項不成立，整次都不寫入；
    沒列出的內容保持不變。

    任務：可同次修改名稱、說明、職能級別、工作產出與行為指標，或調整它連結的知識與技能。
    - create_capability 會新建一項知識或技能，並自動連結到這項任務，不必再連結。
    - 既有的知識或技能：set_capability 連結或解除連結；reorder_capability 調整順序
      （before_read_ref=null 表示排到最後；排序的參照項目須是同一任務、
      同類的知識或技能）。
    - 知識或技能本身的文字，要選該知識或技能的短碼來改。
    其他項目（職責、協作、工作條件、知識、技能）只接受自己有的欄位；工作條件可以改種類。
    同一個欄位或同一筆明細，在同一次不能重複修改，也不能互相矛盾；
    先 link 再 reorder 同一項是允許的。
    add_source、remove_source、confirm_reference_alignment 只處理這個項目自己的引用。
    改文字、排序或移動，都會保留既有引用；確認引用前，須先核對目前內容。
    成功回傳 updated 或 unchanged；新建項目的 created_refs，
    依 changes 中新增動作的順序排列。
    """
    kinds = [
        change.kind
        for change in changes
        if isinstance(change, (wire.AddDetail, wire.CreateCapability))
    ]
    return await _execute(
        runtime,
        effect="updated",
        reference_paths=writing.collect_reference_paths(
            read_ref=read_ref, changes=changes
        ),
        memory_sources=writing.needs_memory(changes),
        created_kinds=kinds,
        operation=lambda context: writing.revise_item(context, read_ref, changes),
    )


async def move_jd_item(
    read_ref: wire.ReadRef,
    destination: wire.Destination,
    before_read_ref: wire.ReadRef | None,
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
    content_changes: Annotated[
        tuple[wire.MovementChange, ...], Field(max_length=64)
    ] = (),
) -> Command[object]:
    """調整項目的順序，或把任務移到另一個職責（或「未分類」）；項目的短碼與內容保持不變。

    - before_read_ref：要排在它前面的項目短碼，必須是目的地同一組裡的項目；
      null 表示排到最後。
      要排成第一項時，填目的地目前第一項的短碼。
    - destination：current_container 表示留在原來的所屬；task_parent 只用於任務，
      parent_read_ref 填新職責的短碼，null 表示移到「未分類」。
    - 任務換職責時，可同次修改任務的文字或職能級別，
      並新增或修改它的工作產出與行為指標（content_changes）。
    - set_duty_scope 可同次設定原職責或目的職責的範圍，scope=null 表示清空；只排序時，
      content_changes 填 []。
    全部成立才寫入。成功回傳 moved 或 unchanged；移到未分類時，附 detached_task_count。
    """
    kinds = [
        change.kind for change in content_changes if isinstance(change, wire.AddDetail)
    ]
    return await _execute(
        runtime,
        effect="moved",
        reference_paths=writing.collect_reference_paths(
            read_ref=read_ref,
            before_read_ref=before_read_ref,
            destination=destination,
            content_changes=content_changes,
        ),
        created_kinds=kinds,
        operation=lambda context: writing.move_item(
            context, read_ref, destination, before_read_ref, content_changes
        ),
    )


async def delete_jd_item(
    read_ref: wire.ReadRef, runtime: ToolRuntime[AgentContext, JobDescriptionToolState]
) -> Command[object]:
    """刪除一個職責、任務、知識、技能、協作或工作條件。

    - 刪除職責：它的任務會移到「未分類」。
    - 刪除任務：連同它的工作產出、行為指標和來源引用一併刪除；知識與技能仍保留。
    - 刪除知識或技能：會解除它與所有任務的連結。只想解除某一任務的連結，
      用 revise_jd_item 的 set_capability（relationship=unlink）。
    - 工作產出和行為指標不能直接刪除：改用所屬任務的 revise_jd_item，
      action=remove_detail。
    成功回傳 deleted；有任務被移出或有連結被解除時，另回傳筆數。
    """
    return await _execute(
        runtime,
        effect="deleted",
        reference_paths=writing.collect_reference_paths(read_ref=read_ref),
        operation=lambda context: writing.delete_item(context, read_ref),
    )


def _validation_error(error: ValidationError | ValidationErrorV1) -> str:
    details = (
        error.errors(include_input=False, include_context=False, include_url=False)
        if isinstance(error, ValidationError)
        else error.errors()
    )
    # 普通 union 也回報不適用分支；只呈現 action/kind 相符分支的本機值驗證。
    mismatched = {
        tuple(detail["loc"][:-1])
        for detail in details
        if detail["type"] == "literal_error"
        and detail["loc"]
        and detail["loc"][-1] in ("action", "kind")
    }
    for detail in details:
        location = tuple(detail["loc"])
        if detail["type"] != "value_error" or any(
            location[: len(prefix)] == prefix for prefix in mismatched
        ):
            continue
        path = ""
        for part in location:
            if isinstance(part, int):
                path += f"[{part}]"
            elif part.isidentifier() and part[:1].islower():
                path += ("." if path else "") + part
        if path:
            return _rejection(
                "invalid_arguments",
                f"{path}：{detail['msg'].removeprefix('Value error, ')}",
                "修正指出的欄位後再送出；其餘內容保持原意。",
            )
    message = "工具參數不符合格式。"
    if details and details[0]["type"] not in ("extra_forbidden", "value_error.extra"):
        location = details[0]["loc"]
        if location and isinstance(location[0], str):
            path = location[0]
            for part in location[1:]:
                if not isinstance(part, int):
                    break
                path += f"[{part}]"
            message = f"{path} 不符合工具參數格式。"
    return _rejection(
        "invalid_arguments",
        message,
        "依工具欄位傳入明確種類與內容；"
        "定位使用 JD 短碼，不填 UUID、職務檔案代號或版本。",
    )


def create_write_tools() -> tuple[StructuredTool, ...]:
    result = []
    for handler in (
        create_jd_task,
        create_jd_item,
        revise_jd_profile,
        revise_jd_item,
        move_jd_item,
        delete_jd_item,
    ):
        tool = StructuredTool.from_function(
            coroutine=handler,
            handle_tool_error=True,
            handle_validation_error=_validation_error,
        )
        schema = tool.get_input_schema()
        assert issubclass(schema, BaseModel)
        tool.args_schema = create_model(
            schema.__name__, __base__=schema, __config__=ConfigDict(extra="forbid")
        )
        result.append(tool)
    return tuple(result)
