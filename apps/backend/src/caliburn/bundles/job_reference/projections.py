"""把公版整理成模型看的結果：正文沿模組規則清洗，只留下一步用得到的內容。"""

from collections.abc import Iterable

from ocs_contract.models import CodeName, CodeText, Notes, TaskGroup
from pydantic import JsonValue

from caliburn.modules.occupation_reference.domain.cleaning import clean_source_fields
from caliburn.modules.occupation_reference.domain.source import (
    DutyEntry,
    ReferenceDocument,
)


def project_candidate(
    document: ReferenceDocument, *, reference_id: str
) -> dict[str, object]:
    """辨認一份公版所需的內容：名稱、概述，以及全部職責和任務的名稱。"""
    overview = document.source.ocs_profile.job_description or ""
    return {
        "reference_id": reference_id,
        **clean_source_fields({"title": document.title, "overview": overview}),
        "duties": [
            {
                "duty_id": duty.duty_id,
                "name": _duty_name(duty),
                "tasks": [
                    name
                    for group in duty.unit.tasks or []
                    for name in _texts(group.task_codes)
                ],
            }
            for duty in document.duties
        ],
    }


def project_reference(
    document: ReferenceDocument, *, reference_id: str
) -> dict[str, object]:
    """整份概要：候選內容，加上不屬於任何一項職責的部分。"""
    source = document.source
    category = source.ocs_profile.category
    attitude = source.ocs_attitude
    return {
        **project_candidate(document, reference_id=reference_id),
        "ocs_level": source.ocs_profile.ocs_level,
        "category": {
            "job_categories": _texts(category.job_categories),
            "occupations": _texts(category.occupations),
            "industries": _texts(category.industries),
        }
        if category
        else {},
        "attitudes": _texts(attitude.attitudes) if attitude else [],
        "notes": _notes(source.notes),
    }


def project_duty(duty: DutyEntry, *, reference_id: str) -> dict[str, object]:
    """一項職責的全部任務與細節；註解供對照正文裡的註號。"""
    return {
        "reference_id": reference_id,
        "duty_id": duty.duty_id,
        "name": _duty_name(duty),
        "tasks": [_task(group) for group in duty.unit.tasks or []],
        "notes": _notes(duty.notes),
    }


def _task(group: TaskGroup) -> dict[str, object]:
    return {
        "names": _texts(group.task_codes),
        "competency_blocks": [
            {
                "competency_level": block.competency_level,
                "outputs": _texts(block.outputs),
                "indicators": _texts(block.indicators),
                "knowledge": _texts(block.knowledge),
                "skills": _texts(block.skills),
            }
            for block in group.competency_blocks or []
        ],
    }


def _duty_name(duty: DutyEntry) -> JsonValue:
    code, name = duty.unit.ocu_code, duty.unit.ocu_name
    return clean_source_fields({"ocu_code": code, "ocu_name": name}).get("ocu_name")


def _texts(items: Iterable[CodeName | CodeText] | None) -> list[JsonValue]:
    """各條目清洗後的文字；公版編號只供內部定位，不回給模型。"""
    fields = [clean_source_fields(item.model_dump(mode="json")) for item in items or []]
    return [text for item in fields if (text := item.get("name") or item.get("text"))]


def _notes(notes: Notes | None) -> dict[str, JsonValue]:
    return clean_source_fields(notes.model_dump(mode="json")) if notes else {}
