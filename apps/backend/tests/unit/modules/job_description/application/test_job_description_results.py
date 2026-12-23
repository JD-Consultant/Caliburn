"""JD 結果保留明示內容，不推造未載入的集合。"""

from uuid import UUID

from caliburn.modules.job_description.application.content import (
    AttitudeResult,
    SupplementaryNoteResult,
)
from caliburn.modules.job_description.application.job_description_results import (
    JobDescriptionResult,
)
from caliburn.modules.job_description.domain.models.attitude import (
    Attitude,
)
from caliburn.modules.job_description.domain.models.competency_level import (
    CompetencyLevel,
)
from caliburn.modules.job_description.domain.models.job_description import (
    JobDescription,
)
from caliburn.modules.job_description.domain.models.supplementary_note import (
    SupplementaryNote,
)


def test_result_preserves_supplied_details_and_original_state() -> None:
    """明示非空集合、原文、級別與版本完整保留，結果不隨原聚合改變。"""
    attitudes = (
        AttitudeResult(id=UUID(int=3), name="顧問", description=None),
        AttitudeResult(id=UUID(int=4), name="主管", description="覆核"),
    )
    supplementary_notes = (
        SupplementaryNoteResult(id=UUID(int=5), text=" 室內 "),
        SupplementaryNoteResult(id=UUID(int=6), text="相關經驗"),
    )

    job_description = JobDescription(
        id=UUID(int=1),
        workspace_id=UUID(int=2),
        purpose=" 原文\n ",
        baseline_competency_level=CompetencyLevel(value=4),
        attitudes=tuple(
            Attitude.create(
                id=item.id,
                job_description_id=UUID(int=1),
                name=item.name,
                description=item.description,
            )
            for item in attitudes
        ),
        supplementary_notes=tuple(
            SupplementaryNote(id=item.id, text=item.text)
            for item in supplementary_notes
        ),
    )
    result = JobDescriptionResult.from_job_description(
        job_description,
        version=7,
    )
    job_description.update_details(
        job_title=None, purpose="之後的修改", baseline_competency_level=None
    )
    job_description.update_attitude(
        attitude_id=attitudes[0].id,
        name="後改名稱",
        description="後改範圍",
    )
    job_description.update_supplementary_note(
        supplementary_note_id=supplementary_notes[0].id, text="後改條件"
    )

    assert result.attitudes == attitudes
    assert result.supplementary_notes == supplementary_notes
    assert result.purpose == " 原文\n "
    assert result.baseline_competency_level == 4
    assert result.version == 7
