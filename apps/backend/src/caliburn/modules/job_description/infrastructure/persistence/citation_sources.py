"""來源 owner 的公開能力；Interview 查驗與 JD 保存共用交易。"""

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from caliburn.modules.interview.application.errors import InterviewDataError
from caliburn.modules.interview.infrastructure.persistence.public_queries import (
    interview_source_position,
    read_interview_sources,
)
from caliburn.modules.job_description.application.citation_changes import (
    read_fixed_memory_citation,
)
from caliburn.modules.job_description.application.citation_sources import (
    CitationInterviewContext,
    CitationSourceView,
)
from caliburn.modules.job_description.application.errors import (
    CitationSourceDataError,
    InvalidCitationSourceError,
    JobDescriptionPersistenceError,
    JobDescriptionQueryError,
)
from caliburn.modules.job_description.domain.models.citation import (
    InterviewReference,
    SourceReference,
)
from caliburn.modules.memory.application.errors import (
    MemoryDataError,
    MemoryQueryError,
)
from caliburn.modules.memory.infrastructure.persistence.queries import (
    SqlAlchemyMemoryQueries,
)

from .errors import translate_persistence_error


class SqlAlchemyCitationSources:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._memory = SqlAlchemyMemoryQueries(session.get_bind().engine)

    def require_available(self, *, source: SourceReference) -> None:
        try:
            self._require_available(source=source)
        except SQLAlchemyError as error:
            raise translate_persistence_error(
                error, commit_status="not_committed"
            ) from error
        except (MemoryQueryError, MemoryDataError, InterviewDataError) as error:
            raise JobDescriptionPersistenceError(
                commit_status="not_committed"
            ) from error

    def _require_available(self, *, source: SourceReference) -> None:
        if isinstance(source, InterviewReference):
            found = read_interview_sources(
                self._session,
                workspace_id=source.workspace_id,
                message_ids=frozenset((source.message_id,)),
                lock_turns=True,
            )
            if not found:
                raise InvalidCitationSourceError(
                    "訪談來源不存在、已撤回或不屬此 Workspace"
                )
        else:
            try:
                self.read(source=source)
            except CitationSourceDataError as error:
                raise InvalidCitationSourceError(
                    "Memory 來源不是此 Workspace 的已發布項目"
                ) from error

    def read(self, *, source: SourceReference) -> CitationSourceView:
        if isinstance(source, InterviewReference):
            found = read_interview_sources(
                self._session,
                workspace_id=source.workspace_id,
                message_ids=frozenset((source.message_id,)),
                lock_turns=False,
            )
            if found:
                message = found[0].message
                return CitationSourceView(
                    source=source,
                    availability="available",
                    text=message.text,
                    interview=CitationInterviewContext(
                        speaker=message.speaker,
                        message_kind=message.kind,
                        reply_to_message_id=message.reply_to_message_id,
                    ),
                )
            if (
                interview_source_position(
                    self._session,
                    workspace_id=source.workspace_id,
                    message_id=source.message_id,
                )
                is None
            ):
                raise CitationSourceDataError("固定訪談來源已遺失")
            return CitationSourceView(source=source, availability="unavailable")
        memory = read_fixed_memory_citation(source=source, queries=self._memory)
        item = memory.item
        return CitationSourceView(
            source=source,
            availability="available",
            title=item.content.title,
            text=item.content.body,
            changed_version=item.changed_version,
            item_kind=item.kind,
            memory=memory,
        )


class SqlAlchemyCitationSourceQueries:
    """人工/工具獨立展開來源，不要求 Agent 或寫入 UoW。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def read(self, *, source: SourceReference) -> CitationSourceView:
        try:
            with Session(self._engine) as session, session.begin():
                session.connection(
                    execution_options={"isolation_level": "REPEATABLE READ"}
                )
                return SqlAlchemyCitationSources(session).read(source=source)
        except SQLAlchemyError as error:
            raise JobDescriptionQueryError("JD 引用來源查讀失敗") from error
