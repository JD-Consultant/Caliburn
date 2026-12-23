"""說明與補充事項的 HTTP 入口。"""

from fastapi import APIRouter, Request, Response, status

from caliburn.modules.job_description.application import supplementary_notes
from caliburn.modules.job_description.presentation.api.dependencies import (
    JobDescriptionUoWFactory,
)
from caliburn.modules.job_description.presentation.api.errors import (
    ERROR_RESPONSES,
    JobDescriptionRoute,
)
from caliburn.modules.job_description.presentation.api.responses import (
    CREATED_RESPONSES,
    created_response,
    write_response,
)
from caliburn.modules.job_description.presentation.api.schemas.common import (
    CorrelationIdInput,
    ExpectedVersionQuery,
)
from caliburn.modules.job_description.presentation.api.schemas.content import (
    AddSupplementaryNoteRequest,
    JobDescriptionResponse,
    UpdateSupplementaryNoteRequest,
)
from caliburn.shared.presentation.api.values import HttpId


def build_supplementary_notes_router(
    uow_factory: JobDescriptionUoWFactory,
) -> APIRouter:
    """只映射 HTTP 與用例；交易與版本前置由 Application 完成。"""
    router = APIRouter(
        prefix="/workspaces/{workspace_id}/job-descriptions",
        tags=["jd-supplementary-notes"],
        route_class=JobDescriptionRoute,
        responses=ERROR_RESPONSES,
    )

    @router.post(
        "/{job_description_id}/supplementary-notes",
        response_model=JobDescriptionResponse,
        operation_id="jd_add_supplementary_note",
        summary="新增說明與補充事項",
        name="jd_add_supplementary_note",
        status_code=status.HTTP_201_CREATED,
        responses=CREATED_RESPONSES,
    )
    def add_supplementary_note(
        workspace_id: HttpId,
        job_description_id: HttpId,
        body: AddSupplementaryNoteRequest,
        request: Request,
        response: Response,
    ) -> JobDescriptionResponse:
        result = supplementary_notes.add_supplementary_note(
            workspace_id=workspace_id,
            job_description_id=job_description_id,
            expected_version=body.expected_version,
            text=body.text,
            correlation_id=body.correlation_id,
            citations=tuple(change.to_application() for change in body.citations),
            uow_factory=uow_factory,
        )
        return created_response(request, response, result)

    @router.patch(
        "/{job_description_id}/supplementary-notes/{supplementary_note_id}",
        response_model=JobDescriptionResponse,
        operation_id="jd_update_supplementary_note",
        summary="修改說明與補充事項",
        name="jd_update_supplementary_note",
    )
    def update_supplementary_note(
        workspace_id: HttpId,
        request: Request,
        job_description_id: HttpId,
        supplementary_note_id: HttpId,
        body: UpdateSupplementaryNoteRequest,
    ) -> JobDescriptionResponse:
        result = supplementary_notes.update_supplementary_note(
            workspace_id=workspace_id,
            input=supplementary_notes.UpdateSupplementaryNoteInput.model_validate(
                {
                    "job_description_id": job_description_id,
                    "supplementary_note_id": supplementary_note_id,
                    **body.model_dump(exclude_unset=True),
                }
            ),
            uow_factory=uow_factory,
        )
        return write_response(request, result)

    @router.delete(
        "/{job_description_id}/supplementary-notes/{supplementary_note_id}",
        response_model=JobDescriptionResponse,
        operation_id="jd_delete_supplementary_note",
        summary="刪除說明與補充事項",
        name="jd_delete_supplementary_note",
    )
    def delete_supplementary_note(
        workspace_id: HttpId,
        request: Request,
        job_description_id: HttpId,
        supplementary_note_id: HttpId,
        expected_version: ExpectedVersionQuery,
        correlation_id: CorrelationIdInput | None = None,
    ) -> JobDescriptionResponse:
        result = supplementary_notes.delete_supplementary_note(
            workspace_id=workspace_id,
            job_description_id=job_description_id,
            supplementary_note_id=supplementary_note_id,
            expected_version=expected_version,
            correlation_id=correlation_id,
            uow_factory=uow_factory,
        )
        return write_response(request, result)

    return router
