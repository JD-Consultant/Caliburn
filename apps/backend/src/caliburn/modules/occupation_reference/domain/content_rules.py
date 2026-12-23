"""職能基準文件必須具備的內容；與來源檔案格式無關。"""

from ocs_contract.models import OCSDocument


def content_problems(document: OCSDocument) -> list[str]:
    """列出缺少的單元、任務、行為指標或名稱；空清單代表內容完整。"""
    errors: list[str] = []
    if document.ocs_content is None or document.ocs_attitude is None:
        return ["Missing OCS content or attitude section"]
    if not document.ocs_content.ocu_units:
        errors.append("Missing OCS content: no competency units")

    # Every competency block must have at least one indicator;
    # knowledge/skill items must have code and name.
    for unit in document.ocs_content.ocu_units or []:
        if not unit.tasks:
            errors.append(f"OCU {unit.ocu_code}: missing tasks")
        for task in unit.tasks or []:
            if not task.competency_blocks:
                errors.append(f"OCU {unit.ocu_code}: missing competency blocks")
            if not task.task_codes:
                errors.append(f"OCU {unit.ocu_code}: task with empty task_codes")
                continue
            primary_code = task.task_codes[0].code
            for block_idx, block in enumerate(task.competency_blocks or []):
                loc = f"OCU {unit.ocu_code}, Task {primary_code}, Block {block_idx}"
                if not block.indicators:
                    errors.append(f"{loc}: missing behavioral indicators")
                for i, item in enumerate(block.knowledge or []):
                    if not item.code or not item.name:
                        errors.append(f"{loc}: knowledge[{i}] missing code or name")
                for i, item in enumerate(block.skills or []):
                    if not item.code or not item.name:
                        errors.append(f"{loc}: skill[{i}] missing code or name")

    # Uncoded source attitude paragraphs legitimately have code=None.
    for i, att in enumerate(document.ocs_attitude.attitudes or []):
        if not att.name or not att.name.strip():
            errors.append(f"Attitude[{i}]: missing name")

    return errors
