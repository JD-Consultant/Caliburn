"""態度名稱與內容的 HTTP 入口。"""

from fastapi import APIRouter, Request, Response, status

from caliburn.modules.job_description.application import attitudes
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
    AddAttitudeRequest,
    JobDescriptionResponse,
    UpdateAttitudeRequest,
)
from caliburn.shared.presentation.api.values import HttpId


def build_attitudes_router(uow_factory: JobDescriptionUoWFactory) -> APIRouter:
    """只映射 HTTP 與用例；交易與版本前置由 Application 完成。"""
    router = APIRouter(
        prefix="/workspaces/{workspace_id}/job-descriptions",
        tags=["jd-attitudes"],
        route_class=JobDescriptionRoute,
        responses=ERROR_RESPONSES,
    )

    @router.post(
        "/{job_description_id}/attitudes",
        response_model=JobDescriptionResponse,
        operation_id="jd_add_attitude",
        summary="新增態度",
        name="jd_add_attitude",
        status_code=status.HTTP_201_CREATED,
        responses=CREATED_RESPONSES,
    )
    def add_attitude(
        workspace_id: HttpId,
        job_description_id: HttpId,
        body: AddAttitudeRequest,
        request: Request,
        response: Response,
    ) -> JobDescriptionResponse:
        result = attitudes.add_attitude(
            workspace_id=workspace_id,
            job_description_id=job_description_id,
            expected_version=body.expected_version,
            name=body.name,
            description=body.description,
            correlation_id=body.correlation_id,
            citations=tuple(change.to_application() for change in body.citations),
            uow_factory=uow_factory,
        )
        return created_response(request, response, result)

    @router.patch(
        "/{job_description_id}/attitudes/{attitude_id}",
        response_model=JobDescriptionResponse,
        operation_id="jd_update_attitude",
        summary="修改態度內容",
        name="jd_update_attitude",
    )
    def update_attitude(
        workspace_id: HttpId,
        request: Request,
        job_description_id: HttpId,
        attitude_id: HttpId,
        body: UpdateAttitudeRequest,
    ) -> JobDescriptionResponse:
        result = attitudes.update_attitude(
            workspace_id=workspace_id,
            input=attitudes.UpdateAttitudeInput.model_validate(
                {
                    "job_description_id": job_description_id,
                    "attitude_id": attitude_id,
                    **body.model_dump(exclude_unset=True),
                }
            ),
            uow_factory=uow_factory,
        )
        return write_response(request, result)

    @router.delete(
        "/{job_description_id}/attitudes/{attitude_id}",
        response_model=JobDescriptionResponse,
        operation_id="jd_delete_attitude",
        summary="刪除態度",
        name="jd_delete_attitude",
    )
    def delete_attitude(
        workspace_id: HttpId,
        request: Request,
        job_description_id: HttpId,
        attitude_id: HttpId,
        expected_version: ExpectedVersionQuery,
        correlation_id: CorrelationIdInput | None = None,
    ) -> JobDescriptionResponse:
        result = attitudes.delete_attitude(
            workspace_id=workspace_id,
            job_description_id=job_description_id,
            attitude_id=attitude_id,
            expected_version=expected_version,
            correlation_id=correlation_id,
            uow_factory=uow_factory,
        )
        return write_response(request, result)

    return router
