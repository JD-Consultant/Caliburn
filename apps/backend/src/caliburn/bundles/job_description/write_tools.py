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
from caliburn.bundles.job_description.content_rejections import (
    CONTENT_REJECTIONS,
    describe_content_rejection,
)
from caliburn.bundles.job_description.descriptions import (
    COMPETENCY_LEVEL_FIELD,
    CREATE_JD_ITEM_DESCRIPTION,
    CREATE_JD_TASK_DESCRIPTION,
    DELETE_JD_ITEM_DESCRIPTION,
    DESTINATION_FIELD,
    MOVE_BEFORE_FIELD,
    MOVE_CONTENT_FIELD,
    MOVE_JD_ITEM_DESCRIPTION,
    NEW_ITEM_FIELD,
    OUTCOMES_FIELD,
    PARENT_DUTY_FIELD,
    REQUIREMENTS_FIELD,
    REVISE_JD_ITEM_DESCRIPTION,
    REVISE_JD_PROFILE_DESCRIPTION,
    SOURCES_FIELD,
    TASK_KNOWLEDGE_FIELD,
    TASK_NAME_FIELD,
    TASK_SKILLS_FIELD,
)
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
                "這一輪還沒讀到 JD，不能修改。",
                "先用 read_jd 讀取，再修改。",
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
                "JD 在你讀過之後變了，這次沒有寫入。",
                "用 read_jd 重讀，再照現在的內容決定怎麼改。",
            )
        ) from error
    except (
        application.JobDescriptionNameConflictError,
        domain.DuplicateNameError,
    ) as error:
        raise ToolException(
            _rejection(
                "name_conflict",
                "同一種項目已經有這個名稱。",
                (
                    "看 JD 導覽找出那一項：是同一件事，就修改或連結它；是不同"
                    "的事，換一個分得出來的名稱。"
                ),
            )
        ) from error
    except application.InvalidCitationSourceError as error:
        raise ToolException(
            _rejection(
                "source_not_available",
                "這個來源現在不能引用。",
                (
                    "核對訊息編號，或工作記憶的完整標題；還是不行，就換另一個"
                    "直接支持這筆內容、而且讀過的來源。"
                ),
            )
        ) from error
    except application.CitationNotFoundError as error:
        raise ToolException(
            _rejection(
                "target_not_found",
                "這筆引用不是這個項目的。",
                ("用 read_jd 讀這個項目，從它的 supporting_sources 選引用編號。"),
            )
        ) from error
    except ModelReferenceError as error:
        locations = reference_paths.get(error.reference)
        if locations is None:
            raise
        next_action = (
            (
                "從看得到的訪談訊息找編號，照原樣填入 message_ref；找不到"
                "支持的原話，就先問員工。"
            )
            if any(location.endswith(".message_ref") for location in locations)
            else "用 read_jd（view 填 map）取得現在的短碼，再照原樣填。"
        )
        raise ToolException(
            _rejection(
                "target_not_found",
                f"{'、'.join(locations)}：找不到短碼 {error.reference}。",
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
                f"{'、'.join(locations)}：短碼 {error.reference} 的種類不對。",
                f"這裡要填 {'、'.join(error.allowed_kinds)} 的短碼；"
                "用 read_jd（view 填 map）找出來，照原樣填。",
            )
        ) from error
    except writing.RevisionFieldError as error:
        if error.reason == "unsupported_field":
            message = f"{error.location}：這個項目沒有 {error.field} 欄位。"
            next_action = (
                f"這個項目能改的欄位是 {'、'.join(error.allowed_fields)}；"
                "改文字用 set_field；clear_field 只能清空態度的說明。"
            )
        else:
            message = f"{error.location}：{error.field} 在同一次改了兩遍。"
            next_action = "同一次只能改這個欄位一次；留下要的那個修改，再送出。"
        raise ToolException(
            _rejection("invalid_arguments", message, next_action)
        ) from error
    except CONTENT_REJECTIONS as error:
        code, message, next_action = describe_content_rejection(error)
        raise ToolException(_rejection(code, message, next_action)) from error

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
    name: Annotated[wire.Text, Field(description=TASK_NAME_FIELD)],
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
    parent_read_ref: Annotated[
        wire.ReadRef | None, Field(description=PARENT_DUTY_FIELD)
    ] = None,
    competency_level: Annotated[
        wire.Level | None,
        Field(description=COMPETENCY_LEVEL_FIELD),
    ] = None,
    outcomes: Annotated[
        tuple[wire.OutcomeDetail, ...],
        Field(
            max_length=64,
            description=OUTCOMES_FIELD,
        ),
    ] = (),
    requirements: Annotated[
        tuple[wire.RequirementDetail, ...],
        Field(
            max_length=64,
            description=REQUIREMENTS_FIELD,
        ),
    ] = (),
    required_knowledge: Annotated[
        tuple[wire.Capability, ...],
        Field(
            max_length=64,
            description=TASK_KNOWLEDGE_FIELD,
        ),
    ] = (),
    required_skills: Annotated[
        tuple[wire.Capability, ...],
        Field(
            max_length=64,
            description=TASK_SKILLS_FIELD,
        ),
    ] = (),
    supporting_sources: Annotated[
        tuple[wire.Source, ...],
        Field(
            max_length=64,
            description=SOURCES_FIELD,
        ),
    ] = (),
) -> Command[object]:
    """一次寫入任務與同次提供的明細、能力和來源；任一項失敗整次不寫。"""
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
    item: Annotated[wire.NewItem, Field(description=NEW_ITEM_FIELD)],
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
) -> Command[object]:
    """依 kind 建立職責、能力、態度或說明與補充事項。"""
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
    """修改基本資料與基準級別；全部成立才寫入。"""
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
    """修改同一項目；created_refs 依新增動作的順序回傳。"""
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
    destination: Annotated[wire.Destination, Field(description=DESTINATION_FIELD)],
    before_read_ref: Annotated[
        wire.ReadRef | None, Field(description=MOVE_BEFORE_FIELD)
    ],
    runtime: ToolRuntime[AgentContext, JobDescriptionToolState],
    content_changes: Annotated[
        tuple[wire.MovementChange, ...],
        Field(max_length=64, description=MOVE_CONTENT_FIELD),
    ] = (),
) -> Command[object]:
    """調整順序或所屬職責，保留短碼、內容與引用。"""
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
    """刪除一個項目，並回報受影響的任務或連結數。"""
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
    problems: list[str] = []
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
        problem = f"{path}：{detail['msg'].removeprefix('Value error, ')}"
        if path and problem not in problems:
            problems.append(problem)
    if problems:
        return _rejection(
            "invalid_arguments",
            "；".join(problems) + "。",
            "只改列出的欄位再送出，其他內容不變。",
        )
    message = "參數格式不對。"
    if details and details[0]["type"] not in ("extra_forbidden", "value_error.extra"):
        location = details[0]["loc"]
        if location and isinstance(location[0], str):
            path = location[0]
            for part in location[1:]:
                if not isinstance(part, int):
                    break
                path += f"[{part}]"
            message = f"{path} 的格式不對。"
    return _rejection(
        "invalid_arguments",
        message,
        ("照欄位說明填：先選 kind 或 action，再填它需要的欄位；項目用 JD 的短碼。"),
    )


def create_write_tools() -> tuple[StructuredTool, ...]:
    result = []
    for handler, description in (
        (create_jd_task, CREATE_JD_TASK_DESCRIPTION),
        (create_jd_item, CREATE_JD_ITEM_DESCRIPTION),
        (revise_jd_profile, REVISE_JD_PROFILE_DESCRIPTION),
        (revise_jd_item, REVISE_JD_ITEM_DESCRIPTION),
        (move_jd_item, MOVE_JD_ITEM_DESCRIPTION),
        (delete_jd_item, DELETE_JD_ITEM_DESCRIPTION),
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
            schema.__name__, __base__=schema, __config__=ConfigDict(extra="forbid")
        )
        result.append(tool)
    return tuple(result)
