"""完整匯出只投影 JD，不含員工資料、來源或控制定位。"""

import asyncio
import importlib
import importlib.util
from uuid import UUID

import pytest

from caliburn.modules.job_description.application.job_description_results import (
    JobDescriptionResult,
)
from caliburn.modules.job_description.domain.models.citation import InterviewReference
from caliburn.modules.job_description.domain.models.job_description import (
    JobDescription,
)


def document() -> JobDescriptionResult:
    root = JobDescription.create(workspace_id=UUID(int=41))
    root.update_details(
        job_title="<script>設備員</script>",
        purpose="保持設備穩定",
        baseline_competency_level=3,
    )
    duty = root.add_duty(name="設備維護", weight=40)
    knowledge = root.add_knowledge(name="機械原理", description="設備結構與運作")
    skill = root.add_skill(name="故障診斷", description="定位異常原因")
    root.add_task(
        name="檢查設備",
        duty_id=duty,
        competency_level=4,
        outcomes=("點檢紀錄",),
        requirements=("交班前完成\n登錄結果",),
        knowledge=(knowledge,),
        skills=(skill,),
    )
    root.add_task(name="突發支援")
    root.add_attitude(name="維修組", description="缺陷交接")
    root.add_supplementary_note(text="須具備堆高機操作證")
    root.add_supplementary_note(text="每月輪值夜班")
    root.add_citation(
        target_kind="duty",
        target_id=duty,
        source=InterviewReference(
            workspace_id=root.workspace_id, message_id=UUID(int=77)
        ),
    )
    return JobDescriptionResult.from_job_description(root, version=7)


def projection(snapshot: JobDescriptionResult) -> str:
    name = "caliburn.modules.job_description.application.export_projection"
    assert importlib.util.find_spec(name) is not None, "尚未提供完整 JD 匯出投影"
    result = importlib.import_module(name).project_jd_export_html(snapshot)
    assert isinstance(result, str)
    return result


def test_complete_export_preserves_content_level_order_and_escapes_html() -> None:
    snapshot = document()
    html = projection(snapshot)
    for text in (
        "&lt;script&gt;設備員&lt;/script&gt;",
        "保持設備穩定",
        "基準職能級別",
        "3",
        "設備維護",
        "權重：40%",
        "職責權重合計 40%，不是 100%",
        "檢查設備",
        "職能級別",
        "4",
        "點檢紀錄",
        "交班前完成\n登錄結果",
        "機械原理",
        "設備結構與運作",
        "故障診斷",
        "定位異常原因",
        "未分類任務",
        "突發支援",
        "維修組",
        "缺陷交接",
        "說明與補充事項",
        "須具備堆高機操作證",
        "每月輪值夜班",
    ):
        assert text in html
    assert html.index("設備維護") < html.index("檢查設備") < html.index("突發支援")
    for value in (
        "<script>",
        "citation",
        "message_",
        "read_ref",
        str(snapshot.job_description_id),
        str(UUID(int=77)),
    ):
        assert value not in html


def test_empty_jd_is_exportable_without_inventing_content() -> None:
    root = JobDescription.create(workspace_id=UUID(int=41))
    html = projection(JobDescriptionResult.from_job_description(root, version=1))
    assert "尚無已保存的職務內容" in html


def test_orphan_task_is_not_silently_omitted_from_export() -> None:
    snapshot = document()
    broken = snapshot.model_copy(update={"duties": ()})
    with pytest.raises(ValueError, match="不完整"):
        projection(broken)


def test_export_uses_scoped_snapshot_before_rendering() -> None:
    name = "caliburn.modules.job_description.application.exporting"
    assert importlib.util.find_spec(name) is not None, "尚未提供 scoped PDF 匯出用例"
    module = importlib.import_module(name)
    snapshot = document()

    class Queries:
        def get_job_description(
            self, *, workspace_id: UUID, job_description_id: UUID
        ) -> JobDescriptionResult | None:
            assert (workspace_id, job_description_id) == (
                snapshot.workspace_id,
                snapshot.job_description_id,
            )
            return snapshot

    class Renderer:
        async def render_html(self, body_html: str) -> bytes:
            assert "檢查設備" in body_html
            return b"%PDF-synthetic-renderer"

    output = asyncio.run(
        module.export_job_description(
            workspace_id=snapshot.workspace_id,
            job_description_id=snapshot.job_description_id,
            queries=Queries(),
            renderer=Renderer(),
        )
    )
    assert output == b"%PDF-synthetic-renderer"
