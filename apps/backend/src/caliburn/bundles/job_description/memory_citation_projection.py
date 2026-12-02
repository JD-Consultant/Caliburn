"""以工作區短碼投影同一發布版的 Memory 引用與來源鏈。"""

from collections.abc import Mapping

from caliburn.modules.job_description.application.citation_changes import (
    MemoryCitationContent,
)
from caliburn.modules.memory.domain.items import MemoryItem, WorkSituation
from caliburn.modules.model_references.contracts import ReferenceTarget


def interview_targets(content: MemoryCitationContent) -> tuple[ReferenceTarget, ...]:
    situations = (
        (content.item,)
        if isinstance(content.item, WorkSituation)
        else content.situations
    )
    return tuple(
        ReferenceTarget("message", message_id)
        for situation in situations
        for message_id in situation.interview_message_ids
    )


def _item_fields(item: MemoryItem) -> dict[str, object]:
    return {
        "target_title": item.content.title,
        "description": item.content.description,
        "body": item.content.body,
        "changed_version": item.changed_version,
    }


def project_memory_links(
    content: MemoryCitationContent, references: Mapping[ReferenceTarget, str]
) -> dict[str, object]:
    def interview_refs(situation: WorkSituation) -> list[str]:
        return [
            references[ReferenceTarget("message", message_id)]
            for message_id in situation.interview_message_ids
        ]

    if isinstance(content.item, WorkSituation):
        return {"interview_refs": interview_refs(content.item)}
    return {
        "situations": [
            {**_item_fields(situation), "interview_refs": interview_refs(situation)}
            for situation in content.situations
        ]
    }


def project_memory_content(
    content: MemoryCitationContent, references: Mapping[ReferenceTarget, str]
) -> dict[str, object]:
    return {
        "kind": content.item.kind,
        **_item_fields(content.item),
        **project_memory_links(content, references),
    }
